import math
import uuid
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Tuple

try:
    from .vsa_hslr import (
        DEFAULT_RERANK_WEIGHTS,
        base_score,
        build_memory_item,
        build_query_item,
        cosine,
        decode_atoms,
        default_landmarks,
        extract_atoms,
        peel_extract,
        rerank_hybrid,
        semantic_landmarks,
    )
except ImportError:  # pragma: no cover
    from vsa_hslr import (
        DEFAULT_RERANK_WEIGHTS,
        base_score,
        build_memory_item,
        build_query_item,
        cosine,
        decode_atoms,
        default_landmarks,
        extract_atoms,
        peel_extract,
        rerank_hybrid,
        semantic_landmarks,
    )


DEFAULT_COMPAT_WEIGHTS = {
    "embedding": float(DEFAULT_RERANK_WEIGHTS.get("embedding", 0.45)),
    "vsa": float(DEFAULT_RERANK_WEIGHTS.get("vsa", 0.20)),
    "hslr": float(DEFAULT_RERANK_WEIGHTS.get("hslr", 0.20)),
    "landmark_overlap": float(DEFAULT_RERANK_WEIGHTS.get("landmark_overlap", 0.05)),
    "entropy_penalty": float(DEFAULT_RERANK_WEIGHTS.get("entropy_penalty", 0.05)),
}


@dataclass
class FieldNode:
    id: str
    item: dict
    node_type: str = "memory"
    quoted: bool = False
    executable_type: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class FieldEdge:
    source: str
    target: str
    relation: str = "related"
    base_conductance: float = 1.0
    kappa: float = 1.0
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class RewriteRecord:
    rule_id: str
    activation: float
    inputs: List[str]
    outputs: List[str]
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class CleanedReadout:
    facts: List[dict] = field(default_factory=list)
    symbols: List[dict] = field(default_factory=list)
    top_items: List[dict] = field(default_factory=list)
    candidate_code: List[dict] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    confidence: float = 0.0
    raw: Dict[str, Any] = field(default_factory=dict)


@dataclass
class SearchTrace:
    query_text: str
    query_atoms: List[dict]
    seed_ids: List[str]
    activation: Dict[str, float]
    conductance_updates: List[dict]
    diffused_activation: Dict[str, float]
    readout_summary: Dict[str, Any]
    cleanup_summary: Dict[str, Any]
    rewrite_trace: List[RewriteRecord]
    warnings: List[str] = field(default_factory=list)


@dataclass
class SearchResult:
    answer: Any
    cleaned: CleanedReadout
    top_items: List[dict]
    activation: Dict[str, float]
    diffused_activation: Dict[str, float]
    diagnostics: Dict[str, Any]
    rewrite_trace: List[RewriteRecord]
    execution_result: Any
    state: "FieldState"
    trace: SearchTrace


@dataclass
class FieldState:
    nodes: Dict[str, FieldNode] = field(default_factory=dict)
    edges: Dict[Tuple[str, str], FieldEdge] = field(default_factory=dict)
    landmarks: List[dict] = field(default_factory=list)
    symbol_table: List[str] = field(default_factory=list)
    type_registry: Dict[str, Any] = field(default_factory=dict)
    rewrite_rules: List["RewriteRule"] = field(default_factory=list)
    trace_log: List[SearchTrace] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class SearchConfig:
    top_k_seed: int = 64
    top_k_active: int = 24
    top_k_readout: int = 12
    fallback_scan_limit: int = 512
    beta: float = 8.0
    active_node_limit: int = 128
    adjacency_expansion_depth: int = 1
    conductance_eta: float = 0.15
    conductance_decay: float = 0.02
    conductance_min: float = 0.0
    conductance_max: float = 5.0
    diffusion_steps: int = 3
    diffusion_restart: float = 0.35
    cleanup_max_atoms: int = 8
    cleanup_threshold: float = 0.02
    rewrite_threshold: float = 0.55
    reinsert_trace: bool = True
    mutate_state: bool = False


class RewriteRule:
    id = "rewrite_rule"
    threshold = 0.55

    def activation(self, cleaned: CleanedReadout, query_item: dict, state: FieldState, psi: Dict[str, float]) -> float:
        return 0.0

    def apply(self, cleaned: CleanedReadout, query_item: dict, state: FieldState, strength: float) -> List[FieldNode]:
        return []


def clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(value)))


def _as_float_vector(vec: Any) -> Optional[List[float]]:
    if vec is None:
        return None
    if hasattr(vec, "tolist"):
        vec = vec.tolist()
    if isinstance(vec, tuple):
        vec = list(vec)
    if not isinstance(vec, list):
        return None
    try:
        return [float(x) for x in vec]
    except Exception:
        return None


def _l2_normalize(vec: List[float]) -> List[float]:
    if not vec:
        return []
    norm = math.sqrt(sum(float(x) * float(x) for x in vec))
    if norm <= 0.0:
        return [float(x) for x in vec]
    return [float(x) / norm for x in vec]


def normalize_distribution(values: Mapping[str, float]) -> Dict[str, float]:
    if not values:
        return {}
    clipped = {k: max(0.0, float(v)) for k, v in values.items()}
    z = sum(clipped.values())
    if z <= 0.0:
        return {}
    return {k: v / z for k, v in clipped.items()}


def stable_softmax(scores: Dict[str, float], beta: float) -> Dict[str, float]:
    if not scores:
        return {}
    m = max(scores.values())
    exps = {k: math.exp(float(beta) * (float(v) - float(m))) for k, v in scores.items()}
    z = sum(exps.values())
    if z <= 0.0:
        return {}
    return {k: v / z for k, v in exps.items()}


def _dominant_landmark_overlap(a: dict, b: dict) -> float:
    la = a.get("dominant_landmarks") or []
    lb = b.get("dominant_landmarks") or []
    if not la or not lb:
        return 0.0
    sa = [str(x) for x in la]
    sb = set(str(x) for x in lb)
    return sum(1 for x in sa if x in sb) / float(min(len(sa), len(lb)))


def compatibility(query_or_a: dict, candidate_or_b: dict, weights: Optional[Mapping[str, float]] = None) -> float:
    w = dict(DEFAULT_COMPAT_WEIGHTS)
    if weights:
        for key, value in weights.items():
            if key in w:
                w[key] = float(value)

    try:
        return float(base_score(query_or_a, candidate_or_b, w)["baseScore"])
    except Exception:
        # Soft fallback for partially formed items.
        try:
            emb = cosine(query_or_a.get("embedding") or [], candidate_or_b.get("embedding") or [])
        except Exception:
            emb = 0.0
        try:
            vsa = cosine(query_or_a.get("vsa_vector") or [], candidate_or_b.get("vsa_vector") or [])
        except Exception:
            vsa = 0.0
        try:
            hslr = cosine(query_or_a.get("hslr_vector") or [], candidate_or_b.get("hslr_vector") or [])
        except Exception:
            hslr = 0.0
        overlap = _dominant_landmark_overlap(query_or_a, candidate_or_b)
        entropy = float(candidate_or_b.get("entropy") or 0.0)
        return (
            w["embedding"] * emb
            + w["vsa"] * vsa
            + w["hslr"] * hslr
            + w["landmark_overlap"] * overlap
            - w["entropy_penalty"] * entropy
        )


def compatibility_between_items(a: dict, b: dict, weights: Optional[Mapping[str, float]] = None) -> float:
    # Symmetric compatibility for edge updates.
    return 0.5 * (compatibility(a, b, weights) + compatibility(b, a, weights))


def _ensure_state_landmarks(state: FieldState, dim: int, embed_text_fn: Callable[[str], List[float]]) -> List[dict]:
    dim = int(dim)
    if state.landmarks:
        sample = state.landmarks[0].get("embedding") if isinstance(state.landmarks[0], dict) else None
        sample = _as_float_vector(sample)
        if sample and len(sample) == dim:
            return state.landmarks

    # Try semantic landmarks first; fallback to symbolic defaults.
    try:
        state.landmarks = semantic_landmarks(
            embed_text_fn=embed_text_fn,
            dim=dim,
            prompt_template="landmark: {label}; type: {type}; semantic id: {id}",
        )
    except Exception:
        state.landmarks = default_landmarks(dim)
    return state.landmarks


def _ensure_memory_item(item_id: str, raw_item: Any, embed_text_fn: Callable[[str], List[float]], landmarks: List[dict]) -> dict:
    if isinstance(raw_item, dict):
        item = dict(raw_item)
    else:
        item = {"text": str(raw_item)}

    required = ["embedding", "vsa_vector", "hslr_vector", "dominant_landmarks", "entropy", "atoms"]
    if all(k in item for k in required):
        out = dict(item)
        out.setdefault("id", str(item_id))
        out.setdefault("text", "")
        out.setdefault("metadata", {})
        return out

    text = str(item.get("text") or item.get("content") or item.get("value") or "")
    atoms = item.get("atoms")
    if not isinstance(atoms, list):
        atoms = extract_atoms(text)

    embedding = _as_float_vector(item.get("embedding"))
    if embedding is None:
        embedding = _as_float_vector(embed_text_fn(text))
    if not embedding:
        raise ValueError("embed_text_fn must return non-empty numeric vectors")

    metadata = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
    built = build_memory_item(str(item_id), text, atoms, embedding, landmarks, metadata=metadata)
    return built


def _populate_symbol_table(state: FieldState, items: Iterable[dict]) -> None:
    seen = set(str(x) for x in state.symbol_table)
    out = list(state.symbol_table)

    for item in items:
        atoms = item.get("atoms") or []
        for atom in atoms:
            if not isinstance(atom, dict):
                continue
            for field_name in ("subject", "relation", "object"):
                value = atom.get(field_name)
                if value is None:
                    continue
                sval = str(value)
                if sval and sval not in seen:
                    seen.add(sval)
                    out.append(sval)
            for field_name in ("qualifiers", "meta", "meta_categories"):
                values = atom.get(field_name) or []
                if isinstance(values, str):
                    values = [values]
                if isinstance(values, list):
                    for value in values:
                        sval = str(value)
                        if sval and sval not in seen:
                            seen.add(sval)
                            out.append(sval)

    state.symbol_table = out


def _default_candidate_provider(query_item: dict, state: FieldState, config: SearchConfig) -> List[FieldNode]:
    nodes = []
    for node in state.nodes.values():
        if not isinstance(node, FieldNode):
            continue
        if node.node_type in {"query"}:
            continue
        nodes.append(node)
    return nodes


def _prepare_candidates(
    query_item: dict,
    state: FieldState,
    embed_text_fn: Callable[[str], List[float]],
    candidate_provider,
    config: SearchConfig,
) -> Tuple[List[dict], Dict[str, dict]]:
    provider = candidate_provider or _default_candidate_provider
    raw_candidates = provider(query_item, state, config)
    if raw_candidates is None:
        raw_candidates = []

    items = []
    item_map: Dict[str, dict] = {}
    for idx, raw in enumerate(raw_candidates):
        if isinstance(raw, FieldNode):
            node_id = raw.id
            raw_item = raw.item
        elif isinstance(raw, dict) and "item" in raw and "id" in raw:
            node_id = str(raw["id"])
            raw_item = raw["item"]
        elif isinstance(raw, dict):
            node_id = str(raw.get("id") or f"cand_{idx}")
            raw_item = raw
        else:
            node_id = f"cand_{idx}"
            raw_item = {"text": str(raw)}

        item = _ensure_memory_item(node_id, raw_item, embed_text_fn, state.landmarks)
        items.append(item)
        item_map[item["id"]] = item

    # Fallback to all state nodes only when provider gives nothing.
    if not items:
        fallback_nodes = list(state.nodes.values())
        fallback_limit = max(1, int(config.fallback_scan_limit))
        if len(fallback_nodes) > fallback_limit:
            fallback_nodes = fallback_nodes[:fallback_limit]

        for idx, node in enumerate(fallback_nodes):
            item = _ensure_memory_item(node.id or f"node_{idx}", node.item, embed_text_fn, state.landmarks)
            items.append(item)
            item_map[item["id"]] = item

    if len(items) > int(config.top_k_seed):
        scored = [(item, compatibility(query_item, item)) for item in items]
        scored.sort(key=lambda x: x[1], reverse=True)
        items = [item for item, _ in scored[: int(config.top_k_seed)]]

    return items, item_map


def _build_active_subgraph(
    state: FieldState,
    seed_ids: List[str],
    activation: Dict[str, float],
    config: SearchConfig,
) -> Tuple[List[str], Dict[Tuple[str, str], FieldEdge]]:
    max_nodes = max(1, int(config.active_node_limit))
    seed_sorted = sorted(seed_ids, key=lambda nid: activation.get(nid, 0.0), reverse=True)

    active = []
    seen = set()
    for node_id in seed_sorted:
        if node_id in state.nodes and node_id not in seen:
            seen.add(node_id)
            active.append(node_id)
        if len(active) >= max_nodes:
            break

    if not active:
        return [], {}

    out_map: Dict[str, List[Tuple[str, str]]] = {}
    in_map: Dict[str, List[Tuple[str, str]]] = {}
    for key, edge in state.edges.items():
        src, dst = key
        out_map.setdefault(src, []).append(key)
        in_map.setdefault(dst, []).append(key)

    frontier = list(active)
    for _ in range(max(0, int(config.adjacency_expansion_depth))):
        if len(active) >= max_nodes:
            break
        next_frontier = []
        for node_id in frontier:
            neighbors = []
            neighbors.extend(k[1] for k in out_map.get(node_id, []))
            neighbors.extend(k[0] for k in in_map.get(node_id, []))
            for nbr in neighbors:
                if nbr not in state.nodes or nbr in seen:
                    continue
                seen.add(nbr)
                active.append(nbr)
                next_frontier.append(nbr)
                if len(active) >= max_nodes:
                    break
            if len(active) >= max_nodes:
                break
        frontier = next_frontier
        if not frontier:
            break

    active_set = set(active)
    episode_edges: Dict[Tuple[str, str], FieldEdge] = {}
    for key, edge in state.edges.items():
        if edge.source in active_set and edge.target in active_set:
            episode_edges[key] = edge

    if not episode_edges and len(active) > 1:
        k = min(len(active), 16)
        for i in range(k):
            for j in range(k):
                if i == j:
                    continue
                src = active[i]
                dst = active[j]
                edge = FieldEdge(
                    source=src,
                    target=dst,
                    relation="temp_similarity",
                    base_conductance=1.0,
                    kappa=1.0,
                    metadata={"temporary": True},
                )
                episode_edges[(src, dst)] = edge

    return active, episode_edges


def update_conductance(
    state: FieldState,
    node_items: Dict[str, dict],
    episode_edges: Dict[Tuple[str, str], FieldEdge],
    activation: Dict[str, float],
    config: SearchConfig,
) -> List[dict]:
    updates = []
    for key, edge in episode_edges.items():
        src = edge.source
        dst = edge.target
        a_src = float(activation.get(src, 0.0))
        a_dst = float(activation.get(dst, 0.0))
        if a_src <= 0.0 and a_dst <= 0.0:
            continue

        src_item = node_items.get(src)
        dst_item = node_items.get(dst)
        if src_item is None or dst_item is None:
            continue

        sim = compatibility_between_items(src_item, dst_item)
        old = float(edge.kappa)
        decayed = (1.0 - float(config.conductance_decay)) * old
        boosted = decayed + float(config.conductance_eta) * a_src * a_dst * sim
        new_kappa = clamp(boosted, config.conductance_min, config.conductance_max)

        is_temp = bool(edge.metadata.get("temporary"))
        if not is_temp:
            edge.kappa = new_kappa
            if key in state.edges:
                state.edges[key].kappa = new_kappa

        updates.append(
            {
                "source": src,
                "target": dst,
                "old": old,
                "new": new_kappa,
                "activationSource": a_src,
                "activationTarget": a_dst,
                "similarity": sim,
                "temporary": is_temp,
            }
        )

    return updates


def diffuse_activation(
    initial: Dict[str, float],
    active_node_ids: List[str],
    episode_edges: Dict[Tuple[str, str], FieldEdge],
    config: SearchConfig,
) -> Dict[str, float]:
    if not active_node_ids:
        return {}

    nodes = list(active_node_ids)
    node_set = set(nodes)
    init = {n: float(initial.get(n, 0.0)) for n in nodes}
    init = normalize_distribution(init)
    if not init:
        init = {n: 1.0 / float(len(nodes)) for n in nodes}

    trans: Dict[str, Dict[str, float]] = {n: {} for n in nodes}
    for edge in episode_edges.values():
        if edge.source not in node_set or edge.target not in node_set:
            continue
        weight = max(0.0, float(edge.base_conductance) * float(edge.kappa))
        if weight <= 0.0:
            continue
        trans[edge.source][edge.target] = trans[edge.source].get(edge.target, 0.0) + weight

    for n in nodes:
        trans[n][n] = trans[n].get(n, 0.0) + 1e-6

    for src, dsts in trans.items():
        z = sum(dsts.values())
        if z <= 0.0:
            trans[src] = {src: 1.0}
        else:
            trans[src] = {dst: w / z for dst, w in dsts.items()}

    psi = dict(init)
    steps = max(0, int(config.diffusion_steps))
    restart = clamp(float(config.diffusion_restart), 0.0, 1.0)

    for _ in range(steps):
        propagated = {n: 0.0 for n in nodes}
        for src, dsts in trans.items():
            mass = float(psi.get(src, 0.0))
            if mass <= 0.0:
                continue
            for dst, p in dsts.items():
                propagated[dst] = propagated.get(dst, 0.0) + mass * p

        psi = {
            n: restart * float(init.get(n, 0.0)) + (1.0 - restart) * float(propagated.get(n, 0.0))
            for n in nodes
        }
        psi = normalize_distribution(psi)
        if not psi:
            psi = dict(init)

    return psi


def weighted_field_readout(
    state: FieldState,
    node_items: Dict[str, dict],
    psi: Dict[str, float],
    config: SearchConfig,
) -> Dict[str, Any]:
    if not psi:
        return {
            "weighted_embedding": [],
            "weighted_vsa": [],
            "weighted_vsa_sign": [],
            "weighted_hslr": [],
            "atom_votes": {},
            "symbol_votes": {},
            "fact_votes": {},
            "top_items": [],
            "text_evidence": [],
        }

    ranked = sorted(psi.items(), key=lambda x: x[1], reverse=True)
    top_items = []
    weighted_embedding = None
    weighted_vsa = None
    weighted_hslr = None
    atom_votes: Dict[str, Dict[str, float]] = {
        "subject": {},
        "relation": {},
        "object": {},
        "qualifier": {},
        "meta": {},
    }
    symbol_votes: Dict[str, float] = {}
    fact_votes: Dict[Tuple[str, str, str], float] = {}

    for node_id, weight in ranked:
        item = node_items.get(node_id)
        node = state.nodes.get(node_id)
        if item is None or node is None:
            continue

        emb = _as_float_vector(item.get("embedding")) or []
        vsa = _as_float_vector(item.get("vsa_vector")) or []
        hslr = _as_float_vector(item.get("hslr_vector")) or []

        if weighted_embedding is None and emb:
            weighted_embedding = [0.0] * len(emb)
        if weighted_vsa is None and vsa:
            weighted_vsa = [0.0] * len(vsa)
        if weighted_hslr is None and hslr:
            weighted_hslr = [0.0] * len(hslr)

        if weighted_embedding is not None and emb:
            for i in range(min(len(weighted_embedding), len(emb))):
                weighted_embedding[i] += weight * float(emb[i])
        if weighted_vsa is not None and vsa:
            for i in range(min(len(weighted_vsa), len(vsa))):
                weighted_vsa[i] += weight * float(vsa[i])
        if weighted_hslr is not None and hslr:
            for i in range(min(len(weighted_hslr), len(hslr))):
                weighted_hslr[i] += weight * float(hslr[i])

        atoms = item.get("atoms") or []
        for atom in atoms:
            if not isinstance(atom, dict):
                continue
            s = str(atom.get("subject")) if atom.get("subject") is not None else ""
            r = str(atom.get("relation")) if atom.get("relation") is not None else ""
            o = str(atom.get("object")) if atom.get("object") is not None else ""
            if s:
                atom_votes["subject"][s] = atom_votes["subject"].get(s, 0.0) + weight
                symbol_votes[s] = symbol_votes.get(s, 0.0) + weight
            if r:
                atom_votes["relation"][r] = atom_votes["relation"].get(r, 0.0) + weight
                symbol_votes[r] = symbol_votes.get(r, 0.0) + weight
            if o:
                atom_votes["object"][o] = atom_votes["object"].get(o, 0.0) + weight
                symbol_votes[o] = symbol_votes.get(o, 0.0) + weight
            if s and r and o:
                key = (s, r, o)
                fact_votes[key] = fact_votes.get(key, 0.0) + weight

            for q in atom.get("qualifiers") or []:
                qs = str(q)
                atom_votes["qualifier"][qs] = atom_votes["qualifier"].get(qs, 0.0) + weight
                symbol_votes[qs] = symbol_votes.get(qs, 0.0) + weight
            for m in (atom.get("meta") or []) + (atom.get("meta_categories") or []):
                ms = str(m)
                atom_votes["meta"][ms] = atom_votes["meta"].get(ms, 0.0) + weight
                symbol_votes[ms] = symbol_votes.get(ms, 0.0) + weight

        top_items.append(
            {
                "id": node_id,
                "weight": weight,
                "node_type": node.node_type,
                "text": item.get("text", ""),
            }
        )

    weighted_embedding = _l2_normalize(weighted_embedding or [])
    weighted_hslr = _l2_normalize(weighted_hslr or [])
    if weighted_vsa:
        weighted_vsa_sign = [1.0 if x >= 0.0 else -1.0 for x in weighted_vsa]
    else:
        weighted_vsa_sign = []

    return {
        "weighted_embedding": weighted_embedding,
        "weighted_vsa": weighted_vsa or [],
        "weighted_vsa_sign": weighted_vsa_sign,
        "weighted_hslr": weighted_hslr,
        "atom_votes": atom_votes,
        "symbol_votes": symbol_votes,
        "fact_votes": fact_votes,
        "top_items": top_items[: int(config.top_k_readout)],
        "text_evidence": [row.get("text", "") for row in top_items[: int(config.top_k_readout)]],
    }


def cleanup_readout(readout: Dict[str, Any], state: FieldState, config: SearchConfig) -> CleanedReadout:
    cleaned = CleanedReadout()
    cleaned.top_items = list(readout.get("top_items") or [])

    fact_votes = readout.get("fact_votes") or {}
    for (s, r, o), score in sorted(fact_votes.items(), key=lambda x: x[1], reverse=True):
        cleaned.facts.append({"subject": s, "relation": r, "object": o, "score": float(score)})

    symbol_votes = readout.get("symbol_votes") or {}
    for sym, score in sorted(symbol_votes.items(), key=lambda x: x[1], reverse=True):
        cleaned.symbols.append({"symbol": sym, "score": float(score)})

    vsa_sign = readout.get("weighted_vsa_sign") or []
    if vsa_sign and state.symbol_table:
        try:
            decoded = decode_atoms(
                vsa_bundle=vsa_sign,
                known_symbols=state.symbol_table,
                max_atoms=int(config.cleanup_max_atoms),
                threshold=float(config.cleanup_threshold),
            )
        except Exception as exc:
            decoded = []
            cleaned.warnings.append(f"decode_atoms failed: {exc}")
        cleaned.raw["decoded_atoms"] = decoded

    peel_id_vectors = state.metadata.get("peel_id_vectors")
    peel_level_vectors = state.metadata.get("peel_level_vectors")
    if vsa_sign and isinstance(peel_id_vectors, dict) and isinstance(peel_level_vectors, (list, tuple)):
        try:
            cleaned.raw["peeled_levels"] = peel_extract(
                bundle=vsa_sign,
                id_vecs=peel_id_vectors,
                level_vecs=list(peel_level_vectors),
                max_iter=max(1, int(config.cleanup_max_atoms)),
                threshold=float(config.cleanup_threshold),
            )
        except Exception as exc:
            cleaned.warnings.append(f"peel_extract failed: {exc}")

    if cleaned.top_items:
        first = cleaned.top_items[0]
        if state.nodes.get(first["id"]) and state.nodes[first["id"]].executable_type:
            cleaned.candidate_code.append(first)

    if cleaned.facts:
        cleaned.confidence = float(cleaned.facts[0]["score"])
    elif cleaned.top_items:
        cleaned.confidence = float(cleaned.top_items[0].get("weight", 0.0))
    else:
        cleaned.confidence = 0.0

    if cleaned.confidence < 0.2:
        cleaned.warnings.append("Low cleanup confidence.")
    top_item_entropy = None
    if cleaned.top_items:
        first = cleaned.top_items[0]
        node = state.nodes.get(first.get("id")) if isinstance(first, dict) else None
        if node is not None and isinstance(node.item, dict):
            try:
                top_item_entropy = float(node.item.get("entropy"))
            except Exception:
                top_item_entropy = None
    if top_item_entropy is not None and top_item_entropy > 0.9:
        cleaned.warnings.append("High entropy in top evidence; interpretation may be unstable.")
    if not cleaned.facts and cleaned.symbols:
        cleaned.warnings.append("No stable fact triple extracted; returning symbol-level readout.")

    if len(cleaned.facts) >= 2:
        f0 = cleaned.facts[0]
        for fx in cleaned.facts[1:5]:
            if f0["subject"] == fx["subject"] and f0["relation"] == fx["relation"] and f0["object"] != fx["object"]:
                cleaned.warnings.append("Potential contradictory objects for same subject-relation pair.")
                break

    cleaned.raw["readout"] = {
        "fact_count": len(cleaned.facts),
        "symbol_count": len(cleaned.symbols),
    }
    return cleaned


def _coerce_field_node(raw: Any, fallback_prefix: str = "node") -> FieldNode:
    if isinstance(raw, FieldNode):
        return raw
    if isinstance(raw, dict):
        node_id = str(raw.get("id") or (fallback_prefix + "_" + uuid.uuid4().hex))
        item = raw.get("item") if isinstance(raw.get("item"), dict) else {
            k: v for k, v in raw.items() if k not in {"id", "node_type", "quoted", "executable_type", "metadata"}
        }
        if not item:
            item = {"text": str(raw)}
        return FieldNode(
            id=node_id,
            item=item,
            node_type=str(raw.get("node_type") or "result"),
            quoted=bool(raw.get("quoted", True)),
            executable_type=raw.get("executable_type"),
            metadata=dict(raw.get("metadata") or {}),
        )
    return FieldNode(id=fallback_prefix + "_" + uuid.uuid4().hex, item={"text": str(raw)}, node_type="result", quoted=True)


def apply_activated_rewrites(
    cleaned: CleanedReadout,
    query_item: dict,
    state: FieldState,
    psi: Dict[str, float],
    config: SearchConfig,
) -> List[RewriteRecord]:
    rewrite_trace: List[RewriteRecord] = []
    if not state.rewrite_rules:
        return rewrite_trace

    for idx, rule in enumerate(state.rewrite_rules):
        if not hasattr(rule, "activation") or not hasattr(rule, "apply"):
            continue
        try:
            strength = float(rule.activation(cleaned, query_item, state, psi))
        except Exception:
            continue

        threshold = float(getattr(rule, "threshold", config.rewrite_threshold))
        if strength < max(threshold, float(config.rewrite_threshold)):
            continue

        try:
            produced = rule.apply(cleaned, query_item, state, strength) or []
        except Exception:
            continue

        outputs = []
        for out_idx, raw in enumerate(produced):
            node = _coerce_field_node(raw, fallback_prefix=f"rewrite_{idx}_{out_idx}")
            node.quoted = True
            state.nodes[node.id] = node
            outputs.append(node.id)

        rewrite_trace.append(
            RewriteRecord(
                rule_id=str(getattr(rule, "id", f"rule_{idx}")),
                activation=strength,
                inputs=[row.get("id") for row in cleaned.top_items[:3] if isinstance(row, dict) and "id" in row],
                outputs=outputs,
                metadata={"threshold": threshold},
            )
        )

    return rewrite_trace


def maybe_execute(
    cleaned: CleanedReadout,
    state: FieldState,
    allow_execution: bool,
    config: SearchConfig,
):
    if not cleaned.candidate_code:
        return None

    if not allow_execution:
        cleaned.warnings.append("Executable candidates retrieved but not run; allow_execution=False.")
        return None

    safe_runner = state.metadata.get("safe_runner")
    if not callable(safe_runner):
        cleaned.warnings.append("Executable candidates retrieved but no safe_runner configured.")
        return None

    candidate = cleaned.candidate_code[0]
    node = state.nodes.get(candidate.get("id")) if isinstance(candidate, dict) else None
    if node is None:
        cleaned.warnings.append("Executable candidate missing from field state.")
        return None

    etype = node.executable_type
    if not etype or etype not in state.type_registry:
        cleaned.warnings.append("Executable candidate blocked by type gate.")
        return None

    item_meta = node.item.get("metadata") if isinstance(node.item, dict) else {}
    trusted = bool(
        node.metadata.get("trusted")
        or node.metadata.get("trusted_source")
        or (item_meta.get("trusted") if isinstance(item_meta, dict) else False)
    )
    if not trusted:
        cleaned.warnings.append("Executable candidate blocked by trust gate.")
        return None

    try:
        return safe_runner(node, state, config)
    except Exception as exc:
        cleaned.warnings.append(f"safe_runner failed: {exc}")
        return None


def _render_answer(cleaned: CleanedReadout, execution_result: Any):
    if execution_result is not None:
        return execution_result
    if cleaned.confidence < 0.2:
        return "Uncertain answer; insufficient stabilized evidence."
    if cleaned.facts:
        top = cleaned.facts[0]
        return f"{top['subject']} {top['relation']} {top['object']}"
    if cleaned.top_items:
        return cleaned.top_items[0].get("text")
    return "No answer."


def summarize_readout(readout: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "topItems": [row.get("id") for row in (readout.get("top_items") or [])],
        "factVotes": len(readout.get("fact_votes") or {}),
        "symbolVotes": len(readout.get("symbol_votes") or {}),
    }


def _trace_summary_text(query_text: str, cleaned: CleanedReadout) -> str:
    if cleaned.facts:
        top = cleaned.facts[0]
        return (
            "search trace query='" + query_text + "' top_fact="
            + f"{top['subject']} {top['relation']} {top['object']}"
        )
    return "search trace query='" + query_text + "'"


def reinsert_search_trace(
    state: FieldState,
    trace: SearchTrace,
    cleaned: CleanedReadout,
    embed_text_fn: Callable[[str], List[float]],
) -> None:
    trace_text = _trace_summary_text(trace.query_text, cleaned)
    trace_id = "trace_" + uuid.uuid4().hex

    embedding = _as_float_vector(embed_text_fn(trace_text))
    if not embedding:
        return

    landmarks = _ensure_state_landmarks(state, len(embedding), embed_text_fn)
    atoms = extract_atoms(trace_text)
    item = build_memory_item(
        item_id=trace_id,
        text=trace_text,
        atoms=atoms,
        embedding=embedding,
        landmarks=landmarks,
        metadata={"trace": trace.readout_summary},
    )

    node = FieldNode(id=trace_id, item=item, node_type="trace", quoted=True)
    state.nodes[trace_id] = node

    for row in cleaned.top_items[:5]:
        nid = row.get("id") if isinstance(row, dict) else None
        if nid and nid in state.nodes:
            key = (trace_id, nid)
            if key not in state.edges:
                state.edges[key] = FieldEdge(source=trace_id, target=nid, relation="trace_of", base_conductance=1.0, kappa=1.0)


def ccft_search(
    query_text: str,
    state: FieldState,
    embed_text_fn,
    *,
    candidate_provider=None,
    allow_execution: bool = False,
    config: Optional[SearchConfig] = None,
) -> SearchResult:
    config = config or SearchConfig()
    work_state = state if config.mutate_state else deepcopy(state)

    if not isinstance(query_text, str):
        raise TypeError("query_text must be str")
    if not callable(embed_text_fn):
        raise TypeError("embed_text_fn must be callable")

    query_embedding = _as_float_vector(embed_text_fn(query_text))
    if not query_embedding:
        raise ValueError("embed_text_fn must return a numeric vector")

    landmarks = _ensure_state_landmarks(work_state, len(query_embedding), embed_text_fn)

    query_atoms = extract_atoms(query_text)
    query_item = build_query_item(query_text, query_atoms, query_embedding, landmarks)

    candidates, candidate_item_map = _prepare_candidates(
        query_item,
        work_state,
        embed_text_fn,
        candidate_provider,
        config,
    )

    if not candidates:
        cleaned = CleanedReadout(warnings=["No candidates available."])
        trace = SearchTrace(
            query_text=query_text,
            query_atoms=query_atoms,
            seed_ids=[],
            activation={},
            conductance_updates=[],
            diffused_activation={},
            readout_summary={},
            cleanup_summary={"confidence": 0.0},
            rewrite_trace=[],
            warnings=list(cleaned.warnings),
        )
        return SearchResult(
            answer="No answer.",
            cleaned=cleaned,
            top_items=[],
            activation={},
            diffused_activation={},
            diagnostics={"warnings": list(cleaned.warnings)},
            rewrite_trace=[],
            execution_result=None,
            state=work_state,
            trace=trace,
        )

    seeded = rerank_hybrid(query_item, candidates, top_n=int(config.top_k_active))
    active_items = seeded.get("items") or []
    seed_ids = [item["id"] for item in active_items]

    # Build/refresh node map for all active items.
    node_items: Dict[str, dict] = {}
    for item in active_items:
        node_items[item["id"]] = item
        if item["id"] not in work_state.nodes:
            work_state.nodes[item["id"]] = FieldNode(id=item["id"], item=item, node_type="memory")
        else:
            work_state.nodes[item["id"]].item = item

    raw_scores = {item["id"]: compatibility(query_item, item) for item in active_items}
    activation = stable_softmax(raw_scores, beta=float(config.beta))

    active_node_ids, episode_edges = _build_active_subgraph(work_state, seed_ids, activation, config)

    # Ensure node items for expanded nodes exist.
    for node_id in active_node_ids:
        if node_id in node_items:
            continue
        node = work_state.nodes.get(node_id)
        if node is None:
            continue
        node_items[node_id] = _ensure_memory_item(node_id, node.item, embed_text_fn, landmarks)
        node.item = node_items[node_id]

    _populate_symbol_table(work_state, node_items.values())

    conductance_updates = update_conductance(work_state, node_items, episode_edges, activation, config)

    psi = diffuse_activation(activation, active_node_ids, episode_edges, config)

    readout = weighted_field_readout(work_state, node_items, psi, config)
    cleaned = cleanup_readout(readout, work_state, config)

    rewrite_trace = apply_activated_rewrites(cleaned, query_item, work_state, psi, config)

    execution_result = maybe_execute(cleaned, work_state, allow_execution, config)

    trace = SearchTrace(
        query_text=query_text,
        query_atoms=query_atoms,
        seed_ids=seed_ids,
        activation=activation,
        conductance_updates=conductance_updates,
        diffused_activation=psi,
        readout_summary=summarize_readout(readout),
        cleanup_summary={
            "confidence": cleaned.confidence,
            "factCount": len(cleaned.facts),
            "symbolCount": len(cleaned.symbols),
        },
        rewrite_trace=rewrite_trace,
        warnings=list(cleaned.warnings),
    )

    if config.reinsert_trace:
        reinsert_search_trace(work_state, trace, cleaned, embed_text_fn)

    work_state.trace_log.append(trace)

    diagnostics = {
        "seedDiagnostics": seeded.get("diagnostics") or [],
        "activationTop": sorted(activation.items(), key=lambda x: x[1], reverse=True)[: int(config.top_k_readout)],
        "diffusionTop": sorted(psi.items(), key=lambda x: x[1], reverse=True)[: int(config.top_k_readout)],
        "conductanceUpdates": conductance_updates,
        "diffusionMass": {"sum": sum(psi.values()) if psi else 0.0, "nodes": len(psi)},
        "readoutSummary": trace.readout_summary,
        "cleanupConfidence": cleaned.confidence,
        "warnings": list(cleaned.warnings),
    }

    return SearchResult(
        answer=_render_answer(cleaned, execution_result),
        cleaned=cleaned,
        top_items=cleaned.top_items,
        activation=activation,
        diffused_activation=psi,
        diagnostics=diagnostics,
        rewrite_trace=rewrite_trace,
        execution_result=execution_result,
        state=work_state,
        trace=trace,
    )


__all__ = [
    "FieldNode",
    "FieldEdge",
    "FieldState",
    "RewriteRule",
    "RewriteRecord",
    "CleanedReadout",
    "SearchTrace",
    "SearchResult",
    "SearchConfig",
    "compatibility",
    "stable_softmax",
    "ccft_search",
]
