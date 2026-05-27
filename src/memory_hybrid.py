import json
import os
import sys
import uuid

try:
    import chromadb
except ModuleNotFoundError as exc:  # pragma: no cover
    chromadb = None
    _CHROMADB_IMPORT_ERROR = exc
else:
    _CHROMADB_IMPORT_ERROR = None

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.append(_THIS_DIR)

from vsa_hslr import (
    DEFAULT_RERANK_WEIGHTS,
    build_certification_retrieval_context,
    build_memory_item,
    build_query_item,
    default_landmarks,
    extract_atoms,
    rerank_hybrid,
    semantic_landmarks,
)

CLIENT = None
COLLECTIONS = {}
LANDMARKS_CACHE = {}
SEMANTIC_LANDMARKS_FAILED_DIMS = set()

BASE_COLLECTION_NAME = "memories"

HYBRID_CANDIDATE_POOL = 100
HYBRID_FINAL_TOP_N = 24

try:
    import lib_llm_ext
except Exception:  # pragma: no cover
    lib_llm_ext = None


def _get_client():
    global CLIENT

    if CLIENT is not None:
        return CLIENT

    if chromadb is None:
        raise ModuleNotFoundError(
            "chromadb is required for memory_hybrid operations"
        ) from _CHROMADB_IMPORT_ERROR

    CLIENT = chromadb.PersistentClient(path="./chroma_db")
    return CLIENT


def _collection_name_for_dim(embedding_dim):
    return "%s_%d" % (BASE_COLLECTION_NAME, int(embedding_dim))


def _get_collection_by_name(name):
    if name in COLLECTIONS:
        return COLLECTIONS[name]

    client = _get_client()
    collection = client.get_or_create_collection(name=name, embedding_function=None)
    COLLECTIONS[name] = collection
    return collection


def _get_collection_for_dim(embedding_dim):
    return _get_collection_by_name(_collection_name_for_dim(embedding_dim))


def _query_collection_candidates(collection, query_embedding, top_k):
    return collection.query(
        query_embeddings=[query_embedding],
        n_results=top_k,
        include=["documents", "metadatas", "distances", "embeddings"],
    )


def _validate_embedding(embedding, arg_name="embedding"):
    if not isinstance(embedding, list) or not all(isinstance(x, (int, float)) for x in embedding):
        raise TypeError(
            "%s must be a list of floats (got %s)" % (arg_name, type(embedding).__name__)
        )


def _coerce_embedding_vector(raw):
    if raw is None:
        return None

    if hasattr(raw, "tolist"):
        raw = raw.tolist()

    if isinstance(raw, tuple):
        raw = list(raw)

    if not isinstance(raw, list):
        return None

    try:
        return [float(x) for x in raw]
    except Exception:
        return None


def _parse_atoms_from_meta(meta):
    if not isinstance(meta, dict):
        return []

    raw = meta.get("atoms_json")
    if not isinstance(raw, str) or not raw:
        return []

    try:
        atoms = json.loads(raw)
    except Exception:
        return []

    if not isinstance(atoms, list):
        return []

    sanitized = []
    for atom in atoms:
        if not isinstance(atom, dict):
            continue
        out = {}
        if "subject" in atom and atom["subject"] is not None:
            out["subject"] = str(atom["subject"])
        if "relation" in atom and atom["relation"] is not None:
            out["relation"] = str(atom["relation"])
        if "object" in atom and atom["object"] is not None:
            out["object"] = str(atom["object"])
        if "qualifiers" in atom and isinstance(atom["qualifiers"], list):
            out["qualifiers"] = [str(x) for x in atom["qualifiers"]]
        if "meta" in atom:
            if isinstance(atom["meta"], list):
                out["meta"] = [str(x) for x in atom["meta"]]
            elif atom["meta"] is not None:
                out["meta"] = [str(atom["meta"])]
        if "meta_categories" in atom:
            if isinstance(atom["meta_categories"], list):
                out["meta_categories"] = [str(x) for x in atom["meta_categories"]]
            elif atom["meta_categories"] is not None:
                out["meta_categories"] = [str(atom["meta_categories"])]

        # Keep both fields aligned for backward and forward compatibility.
        if "meta_categories" in out and "meta" not in out:
            out["meta"] = list(out["meta_categories"])
        elif "meta" in out and "meta_categories" not in out:
            out["meta_categories"] = list(out["meta"])
        sanitized.append(out)

    return sanitized


def _landmark_mode():
    mode = os.environ.get("OMEGACLAW_HSLR_LANDMARK_MODE", "auto").strip().lower()
    if mode not in {"auto", "semantic", "symbolic"}:
        return "auto"
    return mode


def _build_semantic_landmarks(dim):
    if lib_llm_ext is None:
        raise RuntimeError("lib_llm_ext unavailable")

    if not hasattr(lib_llm_ext, "useLocalEmbedding"):
        raise RuntimeError("lib_llm_ext.useLocalEmbedding unavailable")

    # If local embeddings are not initialized yet, try to initialize once.
    try:
        if hasattr(lib_llm_ext, "initLocalEmbedding"):
            lib_llm_ext.initLocalEmbedding()
    except Exception:
        pass

    def _embed(text):
        vec = lib_llm_ext.useLocalEmbedding(text)
        if hasattr(vec, "tolist"):
            vec = vec.tolist()
        if isinstance(vec, tuple):
            vec = list(vec)
        if not isinstance(vec, list):
            raise TypeError("useLocalEmbedding must return a list")
        return [float(x) for x in vec]

    return semantic_landmarks(
        embed_text_fn=_embed,
        dim=int(dim),
        prompt_template="landmark: {label}; type: {type}; semantic id: {id}",
    )


def _get_landmarks_for_embedding_dim(dim):
    dim = int(dim)
    mode = _landmark_mode()

    cache_key = (mode, dim)
    cached = LANDMARKS_CACHE.get(cache_key)
    if cached is not None:
        return cached

    if mode == "symbolic":
        landmarks = default_landmarks(dim)
        LANDMARKS_CACHE[cache_key] = landmarks
        return landmarks

    if mode in {"auto", "semantic"}:
        can_try_semantic = (mode == "semantic") or (dim not in SEMANTIC_LANDMARKS_FAILED_DIMS)
        if can_try_semantic:
            try:
                landmarks = _build_semantic_landmarks(dim)
                LANDMARKS_CACHE[cache_key] = landmarks
                return landmarks
            except Exception as exc:
                if mode == "semantic":
                    raise RuntimeError(
                        "memory_hybrid: semantic landmarks requested but unavailable"
                    ) from exc
                SEMANTIC_LANDMARKS_FAILED_DIMS.add(dim)

    landmarks = default_landmarks(dim)
    LANDMARKS_CACHE[cache_key] = landmarks
    return landmarks


def _query_embedding_candidates(query_embedding, top_k):
    dim = len(query_embedding)
    primary_name = _collection_name_for_dim(dim)
    legacy_name = BASE_COLLECTION_NAME

    query_errors = []

    for collection_name in [primary_name, legacy_name]:
        if collection_name == legacy_name and collection_name == primary_name:
            continue

        try:
            collection = _get_collection_by_name(collection_name)
            res = _query_collection_candidates(collection, query_embedding, top_k)
        except Exception as exc:
            msg = str(exc).lower()
            if "expecting embedding with dimension" in msg:
                query_errors.append((collection_name, str(exc)))
                continue
            raise RuntimeError(
                "memory_hybrid: query failed for collection '%s'" % collection_name
            ) from exc

        ids = (res.get("ids") or [[]])[0]
        docs = (res.get("documents") or [[]])[0]
        metas = (res.get("metadatas") or [[]])[0]
        embs_outer = res.get("embeddings") or [[]]
        embs = embs_outer[0] if embs_outer else []

        if hasattr(embs, "tolist"):
            embs = embs.tolist()
        if not isinstance(embs, list):
            embs = []

        if ids and len(embs) < len(ids):
            # Chroma may return embeddings as empty/unsupported shape on query;
            # fallback to an id-based fetch so hybrid rerank can proceed.
            try:
                get_res = collection.get(ids=ids, include=["embeddings"])
                get_embs = get_res.get("embeddings")
                if hasattr(get_embs, "tolist"):
                    get_embs = get_embs.tolist()
                if isinstance(get_embs, list):
                    embs = get_embs
            except Exception:
                pass

        out = []
        for i, item_id in enumerate(ids):
            doc = docs[i] if i < len(docs) else ""
            meta = metas[i] if i < len(metas) and isinstance(metas[i], dict) else {}
            raw_emb = embs[i] if i < len(embs) else None
            emb = _coerce_embedding_vector(raw_emb)

            if emb is None:
                continue

            out.append(
                {
                    "id": item_id,
                    "text": doc or "",
                    "metadata": meta,
                    "embedding": emb,
                }
            )

        if ids and not out:
            raise RuntimeError(
                "memory_hybrid: candidate embeddings unavailable from Chroma query result; "
                "cannot run hybrid rerank"
            )

        if out:
            return out

    if query_errors:
        # If every attempted collection failed with a dimension mismatch,
        # return empty recall instead of raising to keep skill behavior stable.
        return []

    return []


def remember(content, embedding, time):
    """
    content: str
    embedding: list[float]
    returns: id str
    """
    if not isinstance(content, str):
        raise TypeError("content must be a str")
    _validate_embedding(embedding, "embedding")

    item_id = str(uuid.uuid4())

    atoms = extract_atoms(content)
    landmarks = _get_landmarks_for_embedding_dim(len(embedding))
    memory_item = build_memory_item(item_id, content, atoms, embedding, landmarks)

    metadata = {
        "time": time,
        "atoms_json": json.dumps(memory_item["atoms"], separators=(",", ":")),
        "dominant_landmarks": ",".join(memory_item["dominant_landmarks"]),
        "entropy": float(memory_item["entropy"]),
        "retrieval_version": "vsa_hslr_mvp_v1",
    }

    collection = _get_collection_for_dim(len(embedding))
    try:
        collection.add(
            ids=[item_id],
            documents=[content],
            embeddings=[embedding],
            metadatas=[metadata],
        )
    except Exception as exc:
        raise RuntimeError(
            "memory_hybrid: failed writing to collection '%s'" % collection.name
        ) from exc
    return item_id


def forget_ids(item_ids):
    """
    item_ids: list[str]
    deletes items by ids
    returns: deleted ids
    """
    if not isinstance(item_ids, list) or not all(isinstance(x, str) for x in item_ids):
        raise TypeError("item_ids must be a list of str")
    if not item_ids:
        return []
    # IDs can live in different dimensional collections. Attempt delete across all.
    client = _get_client()
    collections = client.list_collections()
    for col in collections:
        name = col.name if hasattr(col, "name") else str(col)
        try:
            _get_collection_by_name(name).delete(ids=item_ids)
        except Exception:
            continue
    return item_ids


def forget_id(item_id):
    """
    item_id: str
    deletes one item by id
    returns: deleted id
    """
    if not isinstance(item_id, str):
        raise TypeError("item_id must be a str")
    forget_ids([item_id])
    return item_id


def query_hybrid(query_text, query_embedding, k, top_k=HYBRID_CANDIDATE_POOL, top_n=HYBRID_FINAL_TOP_N):
    """
    query_text: str
    query_embedding: list[float]
    returns: list of [time, content]
    """
    items, _ = query_with_ids_hybrid(
        query_text=query_text,
        query_embedding=query_embedding,
        k=k,
        top_k=top_k,
        top_n=top_n,
    )
    return [[t, c] for _, t, c in items]


def query_with_ids_hybrid(
    query_text,
    query_embedding,
    k,
    top_k=HYBRID_CANDIDATE_POOL,
    top_n=HYBRID_FINAL_TOP_N,
    weights=None,
):
    """
    query_text: str
    query_embedding: list[float]
    returns: (items, diagnostics)
      items: list of [id, time, content]
      diagnostics: list of retrieval diagnostics
    """
    if not isinstance(query_text, str):
        raise TypeError("query_text must be a str")
    _validate_embedding(query_embedding, "query_embedding")
    if not isinstance(k, int) or k <= 0:
        raise ValueError("k must be > 0")

    top_k = max(int(top_k), int(k), HYBRID_CANDIDATE_POOL)
    top_n = max(1, min(int(top_n), int(k)))

    raw_candidates = _query_embedding_candidates(query_embedding, top_k)
    if not raw_candidates:
        return [], []

    try:
        landmarks = _get_landmarks_for_embedding_dim(len(query_embedding))
        query_atoms = extract_atoms(query_text)
        query_item = build_query_item(query_text, query_atoms, query_embedding, landmarks)
    except Exception as exc:
        raise RuntimeError("memory_hybrid: failed building query item for rerank") from exc

    candidates = []
    try:
        for row in raw_candidates:
            doc = row["text"]
            meta = row.get("metadata") or {}
            atoms = _parse_atoms_from_meta(meta)
            if not atoms:
                atoms = extract_atoms(doc)

            memory_item = build_memory_item(
                item_id=row["id"],
                text=doc,
                atoms=atoms,
                embedding=row["embedding"],
                landmarks=landmarks,
                metadata=meta,
            )
            candidates.append(memory_item)
    except Exception as exc:
        raise RuntimeError("memory_hybrid: failed building candidate items for rerank") from exc

    try:
        reranked = rerank_hybrid(
            query=query_item,
            candidates=candidates,
            top_n=top_n,
            weights=weights or DEFAULT_RERANK_WEIGHTS,
        )
    except Exception as exc:
        raise RuntimeError("memory_hybrid: rerank_hybrid failed") from exc

    out = []
    for item in reranked["items"]:
        meta = item.get("metadata") or {}
        out.append([item["id"], meta.get("time"), item["text"]])

    return out, reranked["diagnostics"]


def query(query_embedding, k):
    """
    Backward-compatible entrypoint.
    query_embedding: list[float]
    returns: list of [time, content]
    """
    return query_hybrid("", query_embedding, k)


def query_with_ids(query_embedding, k):
    """
    Backward-compatible entrypoint.
    query_embedding: list[float]
    returns: list of [id, time, content]
    """
    items, _ = query_with_ids_hybrid("", query_embedding, k)
    return items


def query_with_diagnostics(query_text, query_embedding, k, top_k=HYBRID_CANDIDATE_POOL, top_n=HYBRID_FINAL_TOP_N):
    """
    query_text: str
    query_embedding: list[float]
    returns:
      {
        "results": [[id, time, content], ...],
        "diagnostics": [...],
        "certification_context": {...}
      }
    """
    items, diagnostics = query_with_ids_hybrid(
        query_text=query_text,
        query_embedding=query_embedding,
        k=k,
        top_k=top_k,
        top_n=top_n,
    )

    certification_context = build_certification_retrieval_context(
        claim_id="query",
        evidence_ids=[row[0] for row in items],
        diagnostics=diagnostics,
    )

    return {
        "results": items,
        "diagnostics": diagnostics,
        "certification_context": certification_context,
    }
