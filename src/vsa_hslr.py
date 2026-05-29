import itertools
import math
import re
from copy import deepcopy

DEFAULT_VSA_DIM = 4096
DEFAULT_HSLR_FREQUENCIES = (1, 2, 4, 8)

DEFAULT_RERANK_WEIGHTS = {
    "embedding": 0.45,
    "vsa": 0.20,
    "hslr": 0.20,
    "landmark_overlap": 0.05,
    "entropy_penalty": 0.05,
    "diversity": 0.05,
}

LANDMARK_SPECS = [
    {"id": "causality", "label": "Causality", "type": "relation", "weight": 1.0},
    {"id": "evidence", "label": "Evidence", "type": "epistemic", "weight": 1.0},
    {"id": "contradiction", "label": "Contradiction", "type": "epistemic", "weight": 1.0},
    {"id": "agency", "label": "Agency", "type": "causal_role", "weight": 1.0},
    {"id": "constraint", "label": "Constraint", "type": "causal_role", "weight": 1.0},
    {"id": "resource", "label": "Resource", "type": "causal_role", "weight": 1.0},
    {"id": "tool", "label": "Tool", "type": "causal_role", "weight": 1.0},
    {"id": "goal", "label": "Goal", "type": "causal_role", "weight": 1.0},
    {"id": "prediction", "label": "Prediction", "type": "epistemic", "weight": 1.0},
    {"id": "uncertainty", "label": "Uncertainty", "type": "epistemic", "weight": 1.0},
    {"id": "analogy", "label": "Analogy", "type": "relation", "weight": 1.0},
    {"id": "temporal_order", "label": "Temporal Order", "type": "temporal", "weight": 1.0},
    {"id": "feedback", "label": "Feedback", "type": "control", "weight": 1.0},
    {"id": "control", "label": "Control", "type": "control", "weight": 1.0},
    {"id": "memory", "label": "Memory", "type": "domain", "weight": 1.0},
    {"id": "obligation", "label": "Obligation", "type": "domain", "weight": 1.0},
    {"id": "attention", "label": "Attention", "type": "domain", "weight": 1.0},
    {"id": "commitment", "label": "Commitment", "type": "domain", "weight": 1.0},
    {"id": "diffusion", "label": "Diffusion", "type": "relation", "weight": 1.0},
    {"id": "compression", "label": "Compression", "type": "relation", "weight": 1.0},
    {"id": "abstraction", "label": "Abstraction", "type": "relation", "weight": 1.0},
    {"id": "classification", "label": "Classification", "type": "relation", "weight": 1.0},
    {"id": "identity", "label": "Identity", "type": "relation", "weight": 1.0},
    {"id": "trust", "label": "Trust", "type": "epistemic", "weight": 1.0},
    {"id": "risk", "label": "Risk", "type": "epistemic", "weight": 1.0},
    {"id": "reward", "label": "Reward", "type": "economic", "weight": 1.0},
    {"id": "cost", "label": "Cost", "type": "economic", "weight": 1.0},
    {"id": "liquidity", "label": "Liquidity", "type": "economic", "weight": 1.0},
    {"id": "flow", "label": "Flow", "type": "relation", "weight": 1.0},
    {"id": "equilibrium", "label": "Equilibrium", "type": "relation", "weight": 1.0},
    {"id": "failure", "label": "Failure", "type": "epistemic", "weight": 1.0},
    {"id": "repair", "label": "Repair", "type": "control", "weight": 1.0},
]

_LANDMARK_CACHE = {}

VERB_META_CATEGORY_MAP = {
    "owes": ("obligation", "causality"),
    "promises": ("obligation", "causality"),
    "commits": ("obligation", "causality"),
    "expects": ("obligation", "analogy"),
    "requires": ("obligation", "constraint"),
    "refuses": ("negation", "equilibrium"),
    "prevents": ("negation", "causality"),
    "inhibits": ("negation", "causality"),
    "suppresses": ("negation", "equilibrium"),
    "disrupts": ("negation", "causality"),
    "negates": ("negation", "contradiction"),
    "drives": ("causality", "flow"),
    "generates": ("causality", "diffusion"),
    "produces": ("causality", "diffusion"),
    "catalyzes": ("causality", "diffusion"),
    "enables": ("causality", "flow"),
    "creates": ("causality", "diffusion"),
    "evolves": ("causality", "diffusion"),
    "emerges": ("causality", "abstraction"),
    "transforms": ("causality", "flow"),
    "delivers": ("causality", "flow"),
    "optimizes": ("causality", "equilibrium"),
    "amplifies": ("flow", "causality"),
    "absorbs": ("diffusion", "flow"),
    "dissipates": ("diffusion", "flow"),
    "expands": ("diffusion", "flow"),
    "consumes": ("flow", "cost"),
    "constrains": ("equilibrium", "causality"),
    "stabilizes": ("equilibrium", "control"),
    "regulates": ("control", "equilibrium"),
    "maintains": ("equilibrium", "repair"),
    "balances": ("equilibrium", "flow"),
    "destabilizes": ("negation", "equilibrium"),
    "adapts": ("flow", "equilibrium"),
    "structures": ("abstraction", "classification"),
    "organizes": ("classification", "equilibrium"),
    "compresses": ("compression", "classification"),
    "separates": ("classification", "negation"),
    "links": ("analogy", "flow"),
    "coordinates": ("classification", "control"),
    "stores": ("memory", "classification"),
    "retrieves": ("memory", "flow"),
    "predicts": ("prediction", "analogy"),
    "trusts": ("abstraction", "analogy"),
    "validates": ("evidence", "trust"),
}


def _build_verb_meta_lookup():
    lookup = dict(VERB_META_CATEGORY_MAP)
    for verb, categories in VERB_META_CATEGORY_MAP.items():
        if verb.endswith("ies") and len(verb) > 4:
            lookup.setdefault(verb[:-3] + "y", categories)
        if verb.endswith("es") and len(verb) > 3:
            lookup.setdefault(verb[:-1], categories)
            lookup.setdefault(verb[:-2], categories)
        if verb.endswith("s") and len(verb) > 2:
            lookup.setdefault(verb[:-1], categories)
    return lookup


VERB_META_CATEGORY_LOOKUP = _build_verb_meta_lookup()


def _u32(value):
    return value & 0xFFFFFFFF


def _imul(a, b):
    return _u32((a & 0xFFFFFFFF) * (b & 0xFFFFFFFF))


def hash_string_to_uint32(text):
    h = 2166136261
    for ch in text:
        h ^= ord(ch)
        h = _imul(h, 16777619)
    return _u32(h)


def mulberry32(seed):
    seed = _u32(seed)

    def _rand():
        nonlocal seed
        seed = _u32(seed + 0x6D2B79F5)
        t = seed
        t = _imul(t ^ (t >> 15), t | 1)
        t ^= _u32(t + _imul(t ^ (t >> 7), t | 61))
        return _u32(t ^ (t >> 14)) / 4294967296.0

    return _rand


def seeded_random(seed_text):
    return mulberry32(hash_string_to_uint32(seed_text))


def cosine(a, b):
    if len(a) != len(b):
        raise ValueError("cosine dimension mismatch: %d != %d" % (len(a), len(b)))

    dot = 0.0
    na = 0.0
    nb = 0.0

    for i in range(len(a)):
        ai = float(a[i])
        bi = float(b[i])
        dot += ai * bi
        na += ai * ai
        nb += bi * bi

    if na <= 0.0 or nb <= 0.0:
        return 0.0

    return dot / (math.sqrt(na) * math.sqrt(nb))


def l2_normalize(vec):
    norm = 0.0
    for x in vec:
        fx = float(x)
        norm += fx * fx

    norm = math.sqrt(norm)
    if norm <= 0.0:
        return [float(x) for x in vec]

    return [float(x) / norm for x in vec]


def symbol_vector(symbol, dim=DEFAULT_VSA_DIM):
    rng = seeded_random(symbol)
    return [1.0 if rng() > 0.5 else -1.0 for _ in range(dim)]


def bind(a, b):
    if len(a) != len(b):
        raise ValueError("bind dimension mismatch")
    return [float(a[i]) * float(b[i]) for i in range(len(a))]


def bundle(vectors, dim=DEFAULT_VSA_DIM):
    if not vectors:
        return symbol_vector("EMPTY_BUNDLE", dim)

    out = [0.0] * len(vectors[0])
    for vec in vectors:
        if len(vec) != len(out):
            raise ValueError("bundle dimension mismatch")
        for i in range(len(vec)):
            out[i] += float(vec[i])

    return [1.0 if x >= 0.0 else -1.0 for x in out]


def encode_atom(atom, dim=DEFAULT_VSA_DIM):
    atom = atom or {}
    parts = []

    subject = atom.get("subject")
    relation = atom.get("relation")
    obj = atom.get("object")
    qualifiers = atom.get("qualifiers") or []
    meta = atom.get("meta") or []
    meta_categories = atom.get("meta_categories") or []
    if isinstance(meta, str):
        meta = [meta]
    if isinstance(meta_categories, str):
        meta_categories = [meta_categories]
    merged_meta = []
    seen_meta = set()
    for m in list(meta) + list(meta_categories):
        sm = str(m).strip()
        sm_key = sm.lower()
        if sm and sm_key not in seen_meta:
            seen_meta.add(sm_key)
            merged_meta.append(sm)

    if subject:
        parts.append(bind(symbol_vector("ROLE:SUBJECT", dim), symbol_vector(str(subject), dim)))

    if relation:
        parts.append(bind(symbol_vector("ROLE:RELATION", dim), symbol_vector(str(relation), dim)))

    if obj:
        parts.append(bind(symbol_vector("ROLE:OBJECT", dim), symbol_vector(str(obj), dim)))

    for q in qualifiers:
        parts.append(bind(symbol_vector("ROLE:QUALIFIER", dim), symbol_vector(str(q), dim)))

    for m in merged_meta:
        role_key = "ROLE:META_" + re.sub(r"[^a-z0-9]+", "_", str(m).lower()).strip("_").upper()
        if role_key == "ROLE:META_":
            role_key = "ROLE:META_UNKNOWN"
        parts.append(bind(symbol_vector(role_key, dim), symbol_vector(str(m), dim)))

    return bundle(parts, dim)


def encode_memory_vsa(atoms, dim=DEFAULT_VSA_DIM):
    atoms = atoms or []
    if not atoms:
        return symbol_vector("EMPTY_ATOMS", dim)

    return bundle([encode_atom(atom, dim) for atom in atoms], dim)


def _vec_add(a, b):
    if len(a) != len(b):
        raise ValueError("vector dimension mismatch in add")
    return [float(a[i]) + float(b[i]) for i in range(len(a))]


def _vec_sub(a, b):
    if len(a) != len(b):
        raise ValueError("vector dimension mismatch in sub")
    return [float(a[i]) - float(b[i]) for i in range(len(a))]


def _vec_sign(values):
    out = []
    for x in values:
        fx = float(x)
        if fx > 0.0:
            out.append(1.0)
        elif fx < 0.0:
            out.append(-1.0)
        else:
            out.append(0.0)
    return out


def _bundle_sign(vectors):
    if not vectors:
        return []

    out = [float(x) for x in vectors[0]]
    for vec in vectors[1:]:
        out = _vec_add(out, vec)
    return _vec_sign(out)


def _vec_xor_bipolar(a, b):
    if len(a) != len(b):
        raise ValueError("vector dimension mismatch in xor")
    return [-1.0 if float(a[i]) != float(b[i]) else 1.0 for i in range(len(a))]


def decode_atoms(vsa_bundle, known_symbols, roles=None, max_atoms=4, threshold=0.02, top_k=3):
    """
    Iterative peel-extract decoder for multi-atom VSA bundles.

    Returns a list of role->symbol dicts, e.g.:
      [{"ROLE:SUBJECT": "...", "ROLE:RELATION": "...", "ROLE:OBJECT": "..."}, ...]
    """
    if roles is None:
        roles = ["ROLE:SUBJECT", "ROLE:RELATION", "ROLE:OBJECT"]

    if not isinstance(vsa_bundle, (list, tuple)):
        raise TypeError("vsa_bundle must be a list/tuple")
    if not isinstance(known_symbols, (list, tuple, set)):
        raise TypeError("known_symbols must be a list/tuple/set")
    if not isinstance(roles, (list, tuple)) or not roles:
        raise TypeError("roles must be a non-empty list/tuple")

    roles = [str(r) for r in roles]
    max_atoms = max(1, int(max_atoms))
    top_k = max(1, int(top_k))
    threshold = float(threshold)

    dim = len(vsa_bundle)
    if dim == 0:
        return []

    symbols = []
    seen = set()
    for raw in known_symbols:
        s = str(raw).strip()
        if s and s not in seen:
            seen.add(s)
            symbols.append(s)
    if not symbols:
        return []

    b = [float(x) for x in vsa_bundle]
    if any(abs(x) > 1.0 for x in b):
        b = _vec_sign(b)

    sym_vecs = {s: symbol_vector(s, dim) for s in symbols}
    role_vecs = {r: symbol_vector(r, dim) for r in roles}

    extracted = []
    for _ in range(max_atoms):
        candidates = {}
        for role in roles:
            unbound = bind(b, role_vecs[role])
            scored = [(s, cosine(unbound, sv)) for s, sv in sym_vecs.items()]
            scored.sort(key=lambda x: -x[1])
            candidates[role] = scored[:top_k]

        if any(not candidates.get(role) for role in roles):
            break

        best_atom = None
        best_score = -2.0

        role_candidate_lists = [candidates[role] for role in roles]
        for combo in itertools.product(*role_candidate_lists):
            parts = []
            atom = {}
            for role, (symbol, _) in zip(roles, combo):
                atom[role] = symbol
                parts.append(bind(role_vecs[role], sym_vecs[symbol]))

            recon = _bundle_sign(parts)
            score = cosine(b, recon)
            if score > best_score:
                best_score = score
                best_atom = atom

        if best_atom is None or best_score < threshold:
            break

        recon = _bundle_sign([bind(role_vecs[r], sym_vecs[best_atom[r]]) for r in roles])
        b = _vec_sign(_vec_sub(b, recon))
        extracted.append(best_atom)

    return extracted


def peel_extract(bundle, id_vecs, level_vecs, max_iter=10, threshold=0.05):
    """
    Peel id->level bindings from a bundled XOR vector.

    Args:
      bundle: bundled vector (list/tuple)
      id_vecs: dict of {id_key: id_vector}
      level_vecs: list/tuple of level vectors
    Returns:
      list of tuples: (best_key, best_rank, best_cos)
    """
    if not isinstance(bundle, (list, tuple)):
        raise TypeError("bundle must be a list/tuple")
    if not isinstance(id_vecs, dict) or not id_vecs:
        raise TypeError("id_vecs must be a non-empty dict")
    if not isinstance(level_vecs, (list, tuple)) or not level_vecs:
        raise TypeError("level_vecs must be a non-empty list/tuple")

    dim = len(bundle)
    if dim == 0:
        return []

    for key, vec in id_vecs.items():
        if not isinstance(vec, (list, tuple)) or len(vec) != dim:
            raise ValueError("id_vecs[%s] must be a vector of dim %d" % (key, dim))
    for idx, vec in enumerate(level_vecs):
        if not isinstance(vec, (list, tuple)) or len(vec) != dim:
            raise ValueError("level_vecs[%d] must be a vector of dim %d" % (idx, dim))

    extracted = []
    remaining = list(id_vecs.keys())
    b = [float(x) for x in bundle]
    if any(abs(x) > 1.0 for x in b):
        b = _vec_sign(b)

    max_iter = max(1, int(max_iter))
    threshold = float(threshold)

    for _ in range(max_iter):
        if not remaining:
            break

        best_cos = -2.0
        best_rank = -1
        best_key = None

        for candidate in remaining:
            q = _vec_xor_bipolar(b, id_vecs[candidate])
            rank = max(range(len(level_vecs)), key=lambda j: cosine(q, level_vecs[j]))
            cs = cosine(q, level_vecs[rank])
            if cs > best_cos:
                best_cos = cs
                best_rank = rank
                best_key = candidate

        if best_key is None or best_cos < threshold:
            break

        extracted.append((best_key, best_rank, best_cos))
        remaining.remove(best_key)
        recon = _vec_xor_bipolar(id_vecs[best_key], level_vecs[best_rank])
        b = _vec_sign(_vec_sub(b, recon))

    return extracted


def entropy_from_scores(scores):
    positives = [max(0.0, float(x)) for x in scores]
    total = sum(positives)
    if total <= 0.0:
        return 1.0

    entropy = 0.0
    for x in positives:
        p = x / total
        if p > 0.0:
            entropy -= p * math.log2(p)

    max_entropy = math.log2(len(positives) if positives else 1)
    return entropy / max_entropy if max_entropy > 0.0 else 0.0


def default_landmarks(dim):
    key = int(dim)
    cached = _LANDMARK_CACHE.get(key)
    if cached is not None:
        return cached

    landmarks = []
    for spec in LANDMARK_SPECS:
        landmark = dict(spec)
        landmark["embedding"] = symbol_vector("LANDMARK:%s" % spec["id"], key)
        landmarks.append(landmark)

    _LANDMARK_CACHE[key] = landmarks
    return landmarks


def semantic_landmarks(embed_text_fn, dim, prompt_template="{label} {type}"):
    if not callable(embed_text_fn):
        raise TypeError("embed_text_fn must be callable")

    dim = int(dim)
    if dim <= 0:
        raise ValueError("dim must be > 0")

    landmarks = []
    for spec in LANDMARK_SPECS:
        landmark = dict(spec)
        prompt = prompt_template.format(**spec)
        embedding = embed_text_fn(prompt)
        if hasattr(embedding, "tolist"):
            embedding = embedding.tolist()
        if isinstance(embedding, tuple):
            embedding = list(embedding)
        if not isinstance(embedding, list):
            raise TypeError("semantic landmark embedding must be a list")
        if len(embedding) != dim:
            raise ValueError(
                "semantic landmark dimension mismatch: expected %d got %d"
                % (dim, len(embedding))
            )
        landmark["embedding"] = l2_normalize([float(x) for x in embedding])
        landmarks.append(landmark)

    return landmarks


def _is_bipolar_symbolic_vector(vec):
    if not vec:
        return False
    for x in vec:
        fx = float(x)
        if fx != 1.0 and fx != -1.0:
            return False
    return True


def _coerce_numeric_vector(raw, field_name):
    if raw is None:
        raise TypeError("%s is required" % field_name)

    if hasattr(raw, "tolist"):
        raw = raw.tolist()
    if isinstance(raw, tuple):
        raw = list(raw)

    if not isinstance(raw, list):
        raise TypeError("%s must be a list-like numeric vector" % field_name)

    try:
        return [float(x) for x in raw]
    except Exception as exc:
        raise TypeError("%s must contain only numeric values" % field_name) from exc


def _normalize_landmarks(landmarks, expected_dim):
    if isinstance(landmarks, dict):
        items = []
        for key, value in landmarks.items():
            if isinstance(value, dict):
                item = dict(value)
                item.setdefault("id", str(key))
            else:
                item = {"id": str(key), "embedding": value}
            items.append(item)
    elif isinstance(landmarks, (list, tuple)):
        items = list(landmarks)
    else:
        raise TypeError("landmarks must be a list/tuple or a dict of landmarks")

    normalized = []
    for idx, item in enumerate(items):
        if isinstance(item, dict):
            landmark_id = item.get("id") or item.get("label") or item.get("name") or ("landmark_%d" % idx)
            raw_embedding = item.get("embedding")
            if raw_embedding is None:
                raw_embedding = item.get("vector")
            if raw_embedding is None:
                raw_embedding = item.get("hslr_vector")
            weight = float(item.get("weight", 1.0))
        else:
            landmark_id = "landmark_%d" % idx
            raw_embedding = item
            weight = 1.0

        vec = _coerce_numeric_vector(raw_embedding, "landmark[%s].embedding" % landmark_id)
        if len(vec) != expected_dim:
            raise ValueError(
                "landmark '%s' dimension mismatch: expected %d got %d"
                % (landmark_id, expected_dim, len(vec))
            )

        normalized.append(
            {
                "id": str(landmark_id),
                "embedding": vec,
                "weight": weight,
            }
        )

    if not normalized:
        raise ValueError("landmarks must not be empty")

    return normalized


def project_hslr(embedding, landmarks, frequencies=DEFAULT_HSLR_FREQUENCIES):
    embedding = _coerce_numeric_vector(embedding, "embedding")
    if _is_bipolar_symbolic_vector(embedding):
        raise ValueError(
            "project_hslr expects semantic embedding vectors, got +/-1 symbolic hypervector; "
            "use a text embedding model output instead"
        )

    normalized_landmarks = _normalize_landmarks(landmarks, len(embedding))

    features = []
    landmark_scores = {}
    scored = []

    for landmark in normalized_landmarks:
        sim = cosine(embedding, landmark["embedding"])
        d = 1.0 - sim
        weight = float(landmark.get("weight", 1.0))

        landmark_scores[landmark["id"]] = sim

        for freq in frequencies:
            omega = math.pi * float(freq) * d
            features.append(math.sin(omega) * weight)
            features.append(math.cos(omega) * weight)

        scored.append({"id": landmark["id"], "sim": sim})

    dominant_landmarks = [x["id"] for x in sorted(scored, key=lambda x: x["sim"], reverse=True)[:5]]

    vector = l2_normalize(features)

    return {
        "vector": vector,
        # Backward-compatible alias used by ad-hoc analysis scripts.
        "hslr_vector": vector,
        "dominant_landmarks": dominant_landmarks,
        "entropy": entropy_from_scores([x["sim"] for x in scored]),
        "landmark_scores": landmark_scores,
    }


def overlap_ratio(a, b):
    if not a or not b:
        return 0.0
    if not all(isinstance(x, str) for x in a) or not all(isinstance(x, str) for x in b):
        raise TypeError("overlap_ratio expects lists of landmark id strings")
    bset = set(b)
    overlap = 0
    for x in a:
        if x in bset:
            overlap += 1
    return overlap / float(min(len(a), len(b)))


def base_score(query, candidate, weights):
    embedding_score = cosine(query["embedding"], candidate["embedding"])
    vsa_score = cosine(query["vsa_vector"], candidate["vsa_vector"])
    hslr_score = cosine(query["hslr_vector"], candidate["hslr_vector"])
    landmark_overlap = overlap_ratio(query["dominant_landmarks"], candidate["dominant_landmarks"])
    entropy_penalty = float(candidate["entropy"])

    score = (
        float(weights["embedding"]) * embedding_score
        + float(weights["vsa"]) * vsa_score
        + float(weights["hslr"]) * hslr_score
        + float(weights["landmark_overlap"]) * landmark_overlap
        - float(weights["entropy_penalty"]) * entropy_penalty
    )

    return {
        "embeddingScore": embedding_score,
        "vsaScore": vsa_score,
        "hslrScore": hslr_score,
        "landmarkOverlap": landmark_overlap,
        "entropyPenalty": entropy_penalty,
        "baseScore": score,
    }


def novelty_against_selected(candidate, selected):
    if not selected:
        return 1.0

    sims = [cosine(candidate["hslr_vector"], item["hslr_vector"]) for item in selected]
    max_sim = max(sims)
    mean_sim = sum(sims) / len(sims)
    lam = 0.7
    return 1.0 - (lam * max_sim + (1.0 - lam) * mean_sim)


def rerank_hybrid(query, candidates, top_n=24, weights=None):
    weights = weights or DEFAULT_RERANK_WEIGHTS

    pool = []
    for candidate in candidates:
        pool.append({"candidate": candidate, "base": base_score(query, candidate, weights)})

    selected = []
    diagnostics = []

    while len(selected) < int(top_n) and pool:
        best_idx = 0
        best_score = -float("inf")
        best_diag = None

        for idx, row in enumerate(pool):
            candidate = row["candidate"]
            base = row["base"]
            diversity_boost = novelty_against_selected(candidate, selected)
            final_score = base["baseScore"] + float(weights["diversity"]) * diversity_boost

            if final_score > best_score:
                best_idx = idx
                best_score = final_score
                best_diag = {
                    "memoryId": candidate["id"],
                    "embeddingScore": base["embeddingScore"],
                    "vsaScore": base["vsaScore"],
                    "hslrScore": base["hslrScore"],
                    "landmarkOverlap": base["landmarkOverlap"],
                    "entropyPenalty": base["entropyPenalty"],
                    "baseScore": base["baseScore"],
                    "finalScore": final_score,
                    "dominantLandmarks": list(candidate["dominant_landmarks"]),
                }

        chosen = pool.pop(best_idx)
        selected.append(chosen["candidate"])
        if best_diag is not None:
            diagnostics.append(best_diag)

    return {"items": selected, "diagnostics": diagnostics}


def build_memory_item(item_id, text, atoms, embedding, landmarks, metadata=None):
    dim = len(embedding) if embedding else DEFAULT_VSA_DIM
    vsa_vector = encode_memory_vsa(atoms, dim)
    hslr = project_hslr(embedding, landmarks)

    meta = {}
    if metadata:
        meta.update(metadata)
    meta["landmarkScores"] = hslr["landmark_scores"]

    return {
        "id": item_id,
        "text": text,
        "atoms": atoms,
        "embedding": [float(x) for x in embedding],
        "vsa_vector": vsa_vector,
        "hslr_vector": hslr["vector"],
        "dominant_landmarks": hslr["dominant_landmarks"],
        "entropy": hslr["entropy"],
        "metadata": meta,
    }


def build_query_item(query_text, query_atoms, embedding, landmarks):
    query = build_memory_item("query", query_text, query_atoms, embedding, landmarks)
    query["id"] = "query"
    return query


def build_certification_retrieval_context(claim_id, evidence_ids, diagnostics):
    warnings = []

    high_hslr_low_embedding = [
        d for d in diagnostics if d["hslrScore"] > 0.75 and d["embeddingScore"] < 0.25
    ]
    if high_hslr_low_embedding:
        warnings.append(
            "Some candidates have high H-SLR resonance but low embedding similarity; inspect for false analogy."
        )

    high_entropy = [d for d in diagnostics if d["entropyPenalty"] > 0.85]
    if high_entropy:
        warnings.append(
            "Some candidates have high landmark entropy; inspect for diffuse or unfocused relevance."
        )

    return {
        "claimId": claim_id,
        "evidenceIds": list(evidence_ids),
        "retrievalDiagnostics": deepcopy(diagnostics),
        "warnings": warnings,
    }


def hslr_conductance_boost(a, b, lam=0.15):
    sim = cosine(a["hslr_vector"], b["hslr_vector"])
    return 1.0 + float(lam) * sim


def effective_conductance(base_conductance, a, b, lam=0.15):
    return float(base_conductance) * hslr_conductance_boost(a, b, lam)


def tokenize_text(text):
    if not text:
        return []

    return [
        token
        for token in re.sub(r"[^a-z0-9_\s-]", " ", text.lower()).split()
        if token
    ]


def _normalize_phrase(text, max_tokens=10):
    tokens = tokenize_text(text)
    if not tokens:
        return ""
    return " ".join(tokens[: int(max_tokens)])


def infer_meta_categories(atom):
    relation = str(atom.get("relation") or "").lower()
    subject = str(atom.get("subject") or "").lower()
    obj = str(atom.get("object") or "").lower()
    qualifiers = atom.get("qualifiers") or []

    bag = " ".join([relation, subject, obj, " ".join(str(x).lower() for x in qualifiers)])
    categories = []

    if relation in {"commit_to", "obligated_to", "prohibited_from", "responsible_for"}:
        categories.extend(["obligation", "commitment"])
    if any(
        token in bag
        for token in (
            "commit",
            "promise",
            "pledge",
            "agree to",
            "must",
            "should",
            "required",
            "oblig",
            "due",
            "deadline",
            "need to",
            "has to",
        )
    ):
        categories.extend(["obligation", "commitment"])

    if any(token in bag for token in ("goal", "target", "objective", "aim", "plan")):
        categories.append("goal")
    if any(token in bag for token in ("because", "cause", "causal", "lead to", "result", "impact", "effect")):
        categories.append("causality")
    if any(token in bag for token in ("evidence", "proof", "source", "citation", "data", "according to")):
        categories.append("evidence")
    if any(token in bag for token in ("risk", "failure", "danger", "threat", "uncertain", "uncertainty")):
        categories.append("risk")
    if any(token in bag for token in ("before", "after", "by", "until", "then", "schedule", "deadline", "when")):
        categories.append("temporal_order")

    relation_variants = []
    if relation:
        relation_variants.append(relation)
        relation_variants.extend(relation.split("_"))
        relation_variants.extend(relation.split("-"))
    relation_variants.extend(tokenize_text(relation))
    relation_variants.extend(tokenize_text(bag))

    for raw in relation_variants:
        token = str(raw).strip().lower()
        if not token:
            continue

        mapped = VERB_META_CATEGORY_LOOKUP.get(token)

        if mapped:
            categories.extend(mapped)

    seen = set()
    out = []
    for x in categories:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


def _build_atom(subject, relation, obj, qualifiers=None, meta=None):
    subject = _normalize_phrase(subject, max_tokens=8)
    relation = _normalize_phrase(relation, max_tokens=4)
    obj = _normalize_phrase(obj, max_tokens=12)

    if not subject or not relation or not obj:
        return None

    atom = {
        "subject": subject,
        "relation": relation,
        "object": obj,
    }

    if qualifiers:
        qvals = []
        for q in qualifiers:
            qn = _normalize_phrase(q, max_tokens=6)
            if qn:
                qvals.append(qn)
        if qvals:
            atom["qualifiers"] = qvals

    inferred_meta = infer_meta_categories(atom)
    if meta:
        if isinstance(meta, str):
            meta = [meta]
        inferred_meta.extend(str(x) for x in meta if x)

    if inferred_meta:
        seen = set()
        deduped = []
        for x in inferred_meta:
            if x not in seen:
                seen.add(x)
                deduped.append(x)
        atom["meta"] = deduped
        atom["meta_categories"] = list(deduped)

    return atom


def _extract_structured_atoms(text):
    atoms = []
    clauses = [c.strip() for c in re.split(r"[.;\n]+", str(text)) if c.strip()]
    if not clauses:
        clauses = [str(text).strip()]

    patterns = [
        (
            re.compile(r"^(?P<subject>.+?)\s+(?:commits?|promises?|pledges?|agrees?)\s+to\s+(?P<object>.+)$", re.IGNORECASE),
            "commit_to",
            ["obligation", "commitment"],
        ),
        (
            re.compile(
                r"^(?P<subject>.+?)\s+(?:must|should|needs?\s+to|need\s+to|has\s+to|required\s+to)\s+(?P<object>.+)$",
                re.IGNORECASE,
            ),
            "obligated_to",
            ["obligation"],
        ),
        (
            re.compile(r"^(?P<subject>.+?)\s+is\s+responsible\s+for\s+(?P<object>.+)$", re.IGNORECASE),
            "responsible_for",
            ["obligation", "agency"],
        ),
        (
            re.compile(r"^(?P<subject>.+?)\s+(?:must\s+not|cannot|can'?t|should\s+not)\s+(?P<object>.+)$", re.IGNORECASE),
            "prohibited_from",
            ["obligation", "constraint"],
        ),
        (
            re.compile(r"^(?P<subject>.+?)\s+because\s+(?P<object>.+)$", re.IGNORECASE),
            "caused_by",
            ["causality"],
        ),
        (
            re.compile(r"^(?P<subject>.+?)\s+leads?\s+to\s+(?P<object>.+)$", re.IGNORECASE),
            "leads_to",
            ["causality"],
        ),
        (
            re.compile(r"^(?P<subject>.+?)\s+is\s+(?P<object>.+)$", re.IGNORECASE),
            "is_a",
            None,
        ),
        (
            re.compile(r"^(?P<subject>.+?)\s+has\s+(?P<object>.+)$", re.IGNORECASE),
            "has",
            None,
        ),
        (
            re.compile(r"^(?P<subject>.+?)\s+uses?\s+(?P<object>.+)$", re.IGNORECASE),
            "uses",
            None,
        ),
    ]

    for clause in clauses:
        stripped = clause.strip()
        if not stripped:
            continue
        matched = False
        for regex, relation, meta in patterns:
            m = regex.match(stripped)
            if not m:
                continue
            atom = _build_atom(
                m.group("subject"),
                relation,
                m.group("object"),
                meta=meta,
            )
            if atom:
                atoms.append(atom)
                matched = True
            break
        if matched:
            continue

        tokens = tokenize_text(stripped)
        if len(tokens) >= 3:
            atom = _build_atom(tokens[0], tokens[1], tokens[2], qualifiers=tokens[3:7])
            if atom:
                atoms.append(atom)
        elif len(tokens) >= 2:
            atom = _build_atom(tokens[0], "related_to", tokens[1], qualifiers=tokens[2:5])
            if atom:
                atoms.append(atom)

    return atoms


def extract_atoms(text, max_atoms=4):
    max_atoms = max(1, int(max_atoms))
    atoms = _extract_structured_atoms(text)

    if not atoms:
        tokens = tokenize_text(text)
        if len(tokens) >= 3:
            fallback = _build_atom(tokens[0], tokens[1], tokens[2], qualifiers=tokens[3:7])
            if fallback:
                atoms.append(fallback)
        elif len(tokens) >= 2:
            fallback = _build_atom(tokens[0], "related_to", tokens[1], qualifiers=tokens[2:5])
            if fallback:
                atoms.append(fallback)

    return atoms[:max_atoms]
