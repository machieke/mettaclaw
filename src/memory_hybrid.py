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
)

CLIENT = None
COLLECTION = None

HYBRID_CANDIDATE_POOL = 100
HYBRID_FINAL_TOP_N = 24


def _get_collection():
    global CLIENT, COLLECTION

    if COLLECTION is not None:
        return COLLECTION

    if chromadb is None:
        raise ModuleNotFoundError(
            "chromadb is required for memory_hybrid operations"
        ) from _CHROMADB_IMPORT_ERROR

    CLIENT = chromadb.PersistentClient(path="./chroma_db")
    COLLECTION = CLIENT.get_or_create_collection(name="memories", embedding_function=None)
    return COLLECTION


def _validate_embedding(embedding, arg_name="embedding"):
    if not isinstance(embedding, list) or not all(isinstance(x, (int, float)) for x in embedding):
        raise TypeError(
            "%s must be a list of floats (got %s)" % (arg_name, type(embedding).__name__)
        )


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
        sanitized.append(out)

    return sanitized


def _query_embedding_candidates(query_embedding, top_k):
    collection = _get_collection()
    try:
        res = collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
            include=["documents", "metadatas", "distances", "embeddings"],
        )
    except Exception as exc:
        raise RuntimeError(
            "memory_hybrid: collection.query failed while requesting embeddings for hybrid rerank"
        ) from exc

    ids = (res.get("ids") or [[]])[0]
    docs = (res.get("documents") or [[]])[0]
    metas = (res.get("metadatas") or [[]])[0]
    embs = (res.get("embeddings") or [[]])[0]

    out = []
    for i, item_id in enumerate(ids):
        doc = docs[i] if i < len(docs) else ""
        meta = metas[i] if i < len(metas) and isinstance(metas[i], dict) else {}
        emb = embs[i] if i < len(embs) and isinstance(embs[i], list) else None

        if emb is None:
            continue

        out.append(
            {
                "id": item_id,
                "text": doc or "",
                "metadata": meta,
                "embedding": [float(x) for x in emb],
            }
        )

    if ids and not out:
        raise RuntimeError(
            "memory_hybrid: candidate embeddings unavailable from Chroma query result; "
            "cannot run hybrid rerank"
        )

    return out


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
    landmarks = default_landmarks(len(embedding))
    memory_item = build_memory_item(item_id, content, atoms, embedding, landmarks)

    metadata = {
        "time": time,
        "atoms_json": json.dumps(memory_item["atoms"], separators=(",", ":")),
        "dominant_landmarks": ",".join(memory_item["dominant_landmarks"]),
        "entropy": float(memory_item["entropy"]),
        "retrieval_version": "vsa_hslr_mvp_v1",
    }

    collection = _get_collection()
    collection.add(
        ids=[item_id],
        documents=[content],
        embeddings=[embedding],
        metadatas=[metadata],
    )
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
    collection = _get_collection()
    collection.delete(ids=item_ids)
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
        landmarks = default_landmarks(len(query_embedding))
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
