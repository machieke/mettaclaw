# Codex Instructions: Implement Search as Bounded Field Evolution Under a Query

## Purpose

Implement search as the runtime loop of a compositional coactivation field, not as a stateless nearest-neighbor lookup.

The target behavior is:

```text
search(q, Φ_t, κ_t) -> answer, Φ_{t+1}, κ_{t+1}, trace
```

not:

```text
search(q, index) -> nearest_neighbors
```

In this implementation, search is a bounded field-evolution step triggered by a query. It should inject the query, activate compatible field nodes, open conductance between coactivated structures, diffuse activation, read out a weighted field mixture, clean/stabilize that mixture, optionally apply typed rewrite rules, and reinsert the search episode into the field.

## Source Context

Use the existing prototype code as the vector-fiber and activation substrate. It already contains reusable pieces for:

- VSA symbol vectors, binding, bundling, atom encoding, and VSA memory encoding.
- H-SLR projection over semantic landmarks.
- Hybrid scoring over embedding similarity, VSA similarity, H-SLR similarity, landmark overlap, entropy, and diversity.
- Atom extraction from text.
- Partial cleanup via `decode_atoms` and `peel_extract`.
- Conductance-style boosting via H-SLR similarity.

The theory document defines the operational loop as:

```text
maintain field -> inject query -> compute activation -> open conductance
-> diffuse -> apply activated rewrites -> cleanup -> typed drop if executable
-> run or reinsert result
```

Your task is to turn that loop into concrete code while preserving the existing helper functions and reranking behavior.

## Core Design Rule

Do not replace the existing hybrid retrieval code. Wrap and extend it.

Existing functions such as these should remain usable:

```python
extract_atoms
build_query_item
build_memory_item
rerank_hybrid
base_score
cosine
encode_memory_vsa
decode_atoms
project_hslr
effective_conductance
hslr_conductance_boost
```

The new implementation should treat the current hybrid reranker as the **initial activation / candidate seeding phase** of a larger CCFT-style search loop.

## Required Deliverables

Create a new module, preferably:

```text
ccft_search.py
```

or, if the repository already has a better module boundary, add the implementation there and export it cleanly.

The implementation must include:

1. Data structures for field nodes, edges, field state, search configuration, cleaned readout, rewrite rules, traces, and results.
2. A main `ccft_search(...)` function.
3. Helper functions for activation, conductance update, diffusion, readout, cleanup, rewrite application, execution gating, and trace reinsertion.
4. Unit tests covering the bounded-loop behavior.
5. Backward compatibility with the existing stateless reranking helpers.

## Minimal Public API

Implement this public entrypoint:

```python
def ccft_search(
    query_text: str,
    state: "FieldState",
    embed_text_fn,
    *,
    candidate_provider=None,
    allow_execution: bool = False,
    config: "SearchConfig | None" = None,
) -> "SearchResult":
    """
    Run bounded field evolution under a query.

    Returns an answer/readout plus updated field state and a detailed trace.
    Does not execute latent code unless allow_execution=True and type checks pass.
    """
```

The function must return a `SearchResult` containing:

```python
SearchResult(
    answer=...,               # renderable answer or stabilized readout
    cleaned=...,              # cleaned symbolic/fact/code candidates
    top_items=...,            # ranked/diffused memory nodes
    activation=...,           # node_id -> initial activation alpha
    diffused_activation=...,  # node_id -> post-diffusion psi
    diagnostics=...,          # scoring and loop diagnostics
    rewrite_trace=...,        # activated rewrite records
    execution_result=None,    # only non-None after safe typed execution
    state=updated_state,      # Φ_{t+1}, κ_{t+1}
    trace=...,                # full search episode trace
)
```

## Recommended Data Structures

Use `dataclasses` unless the repository already uses Pydantic or another schema system.

```python
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Tuple

@dataclass
class FieldNode:
    id: str
    item: dict
    node_type: str = "memory"       # memory, claim, evidence, tool, process, trace, query, result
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
```

Define `FieldState` as the stateful carrier:

```python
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
```

Define `SearchConfig`:

```python
@dataclass
class SearchConfig:
    top_k_seed: int = 64
    top_k_active: int = 24
    top_k_readout: int = 12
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
```

Default should be safe and bounded. No unbounded graph traversal, no unbounded rewrite loops, and no code execution by default.

## Field Semantics

Map the CCFT notation to implementation objects as follows:

| CCFT concept | Implementation |
|---|---|
| `Φ_t(x)` | `FieldNode.item`, usually a memory item with text, atoms, embedding, VSA vector, H-SLR vector, metadata |
| `X_t` | Graph induced by `FieldState.nodes` and `FieldState.edges` |
| `κ_t(x, y)` | `FieldEdge.kappa` |
| `q_t` | Query memory item from `build_query_item(...)` |
| `α_q(x)` | Initial softmax activation over compatible field nodes |
| `L_κ` / `P_κ` | Conductance-weighted transition matrix/operator over active subgraph |
| `Ψ_q(x)` | Diffused activation distribution |
| `read_q(Φ)` | Weighted mixture of active node contents |
| `clean(...)` | Stabilization into facts, symbols, top evidence, and typed candidates |
| `R(Φ, q)` | Activated rewrite rules |
| `quote/drop` | Quoted process metadata and typed execution gate |

## Whole Loop Implementation

### Step 1: Query Injection

Convert the query into the same multimodal representation as memory items.

Required behavior:

```python
query_atoms = extract_atoms(query_text)
query_embedding = embed_text_fn(query_text)
query_item = build_query_item(query_text, query_atoms, query_embedding, state.landmarks)
```

Validation:

- `embed_text_fn` must return a numeric vector.
- `state.landmarks` must be available. If not provided, create default or semantic landmarks consistently with existing codebase conventions.
- Query representation must include `embedding`, `vsa_vector`, `hslr_vector`, `dominant_landmarks`, and `atoms`.

### Step 2: Candidate Seeding

Use the existing retrieval/index path if available. Do not scan the entire graph unless the state is small.

Candidate source priority:

1. `candidate_provider(query_item, state, config)` if supplied.
2. Existing ANN/vector index if the repository has one.
3. Fallback to all `state.nodes.values()` only when node count is below a safe threshold or tests require it.

Return a list of candidate memory items compatible with `rerank_hybrid(...)`.

Then call:

```python
seeded = rerank_hybrid(query_item, candidates, top_n=config.top_k_active)
active_items = seeded["items"]
seed_diagnostics = seeded["diagnostics"]
```

This is the initial activation candidate set.

### Step 3: Initial Activation

Compute compatibility score for each active item. Reuse existing `base_score(...)` or diagnostics from `rerank_hybrid(...)` when possible.

Convert scores into a stable softmax:

```python
def stable_softmax(scores: Dict[str, float], beta: float) -> Dict[str, float]:
    if not scores:
        return {}
    m = max(scores.values())
    exps = {k: math.exp(beta * (v - m)) for k, v in scores.items()}
    z = sum(exps.values())
    return {k: v / z for k, v in exps.items()} if z > 0 else {}
```

Interpretation:

```text
α_q(x) = softmax(beta * compatibility(q, Φ(x)))
```

Store this as `activation` in the trace.

### Step 4: Active Subgraph Construction

Build a bounded subgraph around active nodes.

Required behavior:

- Start from active candidate node ids.
- Expand through graph edges up to `config.adjacency_expansion_depth`.
- Cap total nodes at `config.active_node_limit`.
- Include edge endpoints only if their items are present in `state.nodes`.
- If no edges exist, create temporary similarity edges among top active nodes only for this search episode. Do not persist temporary edges unless configured.

This subgraph is the local base `X_q` for bounded field evolution.

### Step 5: Open Conductance

Update conductance on edges in the active subgraph.

Use the theoretical rule:

```text
κ_xy <- decay(κ_xy) + η α(x) α(y) sim(Φ(x), Φ(y))
```

Implement a practical bounded version:

```python
def update_conductance(state, active_node_ids, activation, config):
    updates = []
    for (src, dst), edge in relevant_edges(state, active_node_ids):
        a_src = activation.get(src, 0.0)
        a_dst = activation.get(dst, 0.0)
        if a_src <= 0.0 and a_dst <= 0.0:
            continue

        src_item = state.nodes[src].item
        dst_item = state.nodes[dst].item
        structural_sim = compatibility_between_items(src_item, dst_item)

        old = edge.kappa
        decayed = (1.0 - config.conductance_decay) * old
        boosted = decayed + config.conductance_eta * a_src * a_dst * structural_sim
        edge.kappa = clamp(boosted, config.conductance_min, config.conductance_max)

        updates.append({
            "source": src,
            "target": dst,
            "old": old,
            "new": edge.kappa,
            "activationSource": a_src,
            "activationTarget": a_dst,
            "similarity": structural_sim,
        })
    return updates
```

For `compatibility_between_items(...)`, combine:

- embedding cosine,
- VSA cosine,
- H-SLR cosine,
- landmark overlap,
- explicit edge relation/type metadata if available.

Do not let conductance grow without bounds.

### Step 6: Diffuse Activation

Implement bounded personalized PageRank-style diffusion over the active subgraph:

```text
Ψ = restart * α + (1 - restart) * P_κ Ψ
```

Use a small fixed number of iterations, not convergence by default.

Pseudocode:

```python
def diffuse_activation(initial, edges, config):
    psi = dict(initial)
    transition = build_row_normalized_transition(edges)

    for _ in range(config.diffusion_steps):
        propagated = {node_id: 0.0 for node_id in psi}
        for src, targets in transition.items():
            mass = psi.get(src, 0.0)
            for dst, prob in targets.items():
                propagated[dst] = propagated.get(dst, 0.0) + mass * prob

        all_nodes = set(initial) | set(propagated)
        psi = {
            n: config.diffusion_restart * initial.get(n, 0.0)
               + (1.0 - config.diffusion_restart) * propagated.get(n, 0.0)
            for n in all_nodes
        }
        psi = normalize_distribution(psi)

    return psi
```

Important:

- Include reverse edges if the graph is intended to be undirected.
- Preserve direction if relation semantics are directional.
- Add self-loops if needed to prevent activation from disappearing.
- The sum of `psi` should be approximately 1.0 when non-empty.

### Step 7: Weighted Field Readout

Compute a weighted mixture over the diffused active nodes.

Readout should include:

```python
{
    "weighted_embedding": ...,
    "weighted_vsa": ...,
    "weighted_hslr": ...,
    "atom_votes": ...,
    "symbol_votes": ...,
    "top_items": ...,
    "text_evidence": ...,
}
```

Rules:

- Use `psi[node_id]` as the weight.
- Normalize continuous vectors after weighted summation.
- For VSA vectors, keep both a continuous weighted sum and a sign-bundled vector if useful.
- Keep top contributing items with their weights for explanation and debugging.
- Keep atom-level votes by subject, relation, object, qualifier, and meta category.

This step is the implementation of:

```text
read_q(Φ) = Σ_x Ψ_q(x) Φ(x)
```

### Step 8: Cleanup and Stabilization

Cleanup must turn noisy coexistence into stable symbolic structures.

Implement:

```python
def cleanup_readout(readout, state, config) -> CleanedReadout:
    ...
```

Required cleanup outputs:

1. Top contributing items.
2. Stable facts reconstructed from atom votes.
3. Optional VSA-decoded atoms using `decode_atoms(...)`.
4. Candidate symbols ranked by confidence.
5. Candidate quoted/executable structures, but never executed here.
6. Warnings for low confidence, high entropy, contradictory evidence, or unsafe executable candidates.

Use `state.symbol_table` as cleanup memory when available. Populate it from known atom fields if missing:

```python
subjects + relations + objects + qualifiers + meta categories
```

Use existing cleanup helper:

```python
decode_atoms(
    vsa_bundle=readout["weighted_vsa_sign"],
    known_symbols=state.symbol_table,
    max_atoms=config.cleanup_max_atoms,
    threshold=config.cleanup_threshold,
)
```

Cleanup should be conservative. A low-confidence readout should return uncertainty, not a fabricated exact fact.

### Step 9: Activated Rewrite Rules

Add a small rewrite interface. Rewrite rules must be typed, bounded, and traceable.

Recommended protocol:

```python
class RewriteRule:
    id: str
    threshold: float

    def activation(self, cleaned: CleanedReadout, query_item: dict, state: FieldState, psi: Dict[str, float]) -> float:
        ...

    def apply(self, cleaned: CleanedReadout, query_item: dict, state: FieldState, strength: float) -> List[FieldNode]:
        ...
```

The main search loop should run each rule at most once per search call by default:

```python
rewrite_trace = []
for rule in state.rewrite_rules:
    strength = rule.activation(cleaned, query_item, state, psi)
    if strength >= max(rule.threshold, config.rewrite_threshold):
        new_nodes = rule.apply(cleaned, query_item, state, strength)
        insert_new_nodes_as_quoted_results(state, new_nodes)
        rewrite_trace.append(RewriteRecord(...))
```

Example rewrite rules to support in tests:

```text
claim + evidence -> supported_claim
claim + contradiction -> disputed_claim
question + retrieved_fact -> answer_candidate
goal + tool_affordance -> candidate_action
```

Do not implement arbitrary code generation as a rewrite rule. Rewrites produce typed field nodes, not side effects.

### Step 10: Type Gate and Optional Drop

Execution is disabled by default.

The search loop may retrieve quoted executable candidates, but must not run them unless all of the following are true:

1. `allow_execution is True`.
2. The cleaned candidate has an executable type such as `CodeType` in `state.type_registry`.
3. The candidate was produced by a trusted source or rule.
4. A safe runner is explicitly configured.
5. The candidate passes validation.

Never use Python `eval` or `exec` as the default drop implementation.

The default behavior should be:

```python
execution_result = None
if cleaned.candidate_code:
    cleaned.warnings.append("Executable candidates retrieved but not run; allow_execution=False or type gate not satisfied.")
```

If execution support is added later, isolate it behind a `safe_runner` callback and include full trace metadata.

### Step 11: Reinsert Search Episode

Search should leave a trace in the field unless disabled.

If `config.reinsert_trace` is true, add a trace node and optionally a result node:

```python
trace_node = FieldNode(
    id=make_trace_id(query_text),
    node_type="trace",
    quoted=True,
    item=build_memory_item(
        item_id=trace_id,
        text=trace_summary_text,
        atoms=trace_atoms,
        embedding=embed_text_fn(trace_summary_text),
        landmarks=state.landmarks,
        metadata={"trace": serialized_trace_summary},
    ),
)
```

Connect it to:

- the query node,
- top activated nodes,
- result node if created,
- rewrite output nodes.

This implements:

```text
Φ_{t+1} = Φ_t ⊕ [[search_episode]]
```

and makes future search stateful.

## Main Loop Pseudocode

```python
def ccft_search(query_text, state, embed_text_fn, *, candidate_provider=None, allow_execution=False, config=None):
    config = config or SearchConfig()
    work_state = state if config.mutate_state else deepcopy(state)

    # 1. Inject query
    query_atoms = extract_atoms(query_text)
    query_embedding = embed_text_fn(query_text)
    query_item = build_query_item(query_text, query_atoms, query_embedding, work_state.landmarks)

    # 2. Candidate seeding and hybrid rerank
    candidates = get_candidates(query_item, work_state, candidate_provider, config)
    seeded = rerank_hybrid(query_item, candidates, top_n=config.top_k_active)
    active_items = seeded["items"]

    # 3. Initial activation
    raw_scores = {item["id"]: compatibility(query_item, item) for item in active_items}
    activation = stable_softmax(raw_scores, beta=config.beta)

    # 4. Active subgraph
    active_node_ids = build_active_subgraph(work_state, activation, config)

    # 5. Conductance update
    conductance_updates = update_conductance(work_state, active_node_ids, activation, config)

    # 6. Diffusion
    psi = diffuse_activation(activation, active_node_ids, work_state.edges, config)

    # 7. Readout
    readout = weighted_field_readout(work_state, psi, config)

    # 8. Cleanup
    cleaned = cleanup_readout(readout, work_state, config)

    # 9. Activated rewrite
    rewrite_trace = apply_activated_rewrites(cleaned, query_item, work_state, psi, config)

    # 10. Optional typed execution
    execution_result = maybe_execute(cleaned, work_state, allow_execution, config)

    # 11. Reinsert trace
    trace = build_search_trace(
        query_text=query_text,
        query_atoms=query_atoms,
        seed_ids=[item["id"] for item in active_items],
        activation=activation,
        conductance_updates=conductance_updates,
        diffused_activation=psi,
        readout=readout,
        cleaned=cleaned,
        rewrite_trace=rewrite_trace,
    )
    if config.reinsert_trace:
        reinsert_search_trace(work_state, trace, cleaned, embed_text_fn, config)
    work_state.trace_log.append(trace)

    return SearchResult(
        answer=render_answer(cleaned, execution_result),
        cleaned=cleaned,
        top_items=cleaned.top_items,
        activation=activation,
        diffused_activation=psi,
        diagnostics={
            "seedDiagnostics": seeded["diagnostics"],
            "conductanceUpdates": conductance_updates,
            "readoutSummary": summarize_readout(readout),
            "warnings": cleaned.warnings,
        },
        rewrite_trace=rewrite_trace,
        execution_result=execution_result,
        state=work_state,
        trace=trace,
    )
```

## Compatibility Function

Implement a single compatibility function used consistently by activation and conductance:

```python
def compatibility(query_or_a: dict, candidate_or_b: dict, weights=None) -> float:
    ...
```

Default weights should mirror the existing reranker where possible:

```python
{
    "embedding": 0.45,
    "vsa": 0.20,
    "hslr": 0.20,
    "landmark_overlap": 0.05,
    "entropy_penalty": 0.05,
}
```

Do not include diversity in pairwise compatibility; diversity is a selection/reranking property, not a node-node similarity property.

## Exact Identity vs Approximate Similarity

Keep exact symbolic identity separate from approximate vector similarity.

Required rules:

- Node ids are exact.
- Symbol names in `state.symbol_table` are exact.
- VSA/H-SLR/embedding similarity can propose candidates, but cannot by itself authorize execution or identity merging.
- If two nodes appear similar, do not merge them automatically. Add a `same_entity_candidate` edge or warning unless an exact resolver confirms identity.

## Diagnostics Requirements

Every `SearchResult` must expose enough diagnostics to understand the loop:

```python
result.diagnostics = {
    "seedDiagnostics": [...],
    "activationTop": [...],
    "conductanceUpdates": [...],
    "diffusionMass": {...},
    "readoutSummary": {...},
    "cleanupConfidence": ...,
    "warnings": [...],
}
```

At minimum, include:

- top initial activation nodes,
- top post-diffusion nodes,
- conductance updates with old/new values,
- cleanup confidence,
- rewrite records,
- execution gate decision.

## Boundedness Requirements

This is mandatory.

- `diffusion_steps` must be finite and small by default.
- `active_node_limit` must cap subgraph size.
- Rewrite rules run at most once each per search by default.
- No recursive search inside rewrite rules unless an explicit depth budget exists.
- No default execution of retrieved code.
- No unbounded cleanup loops.
- No global all-pairs conductance updates on large graphs.

## Backward Compatibility

Add tests showing existing functions still work:

- `extract_atoms(...)`
- `build_memory_item(...)`
- `build_query_item(...)`
- `rerank_hybrid(...)`
- `decode_atoms(...)`
- `effective_conductance(...)`

The new `ccft_search(...)` should be additive. Existing users who only want stateless hybrid retrieval should not be forced to use field evolution.

## Suggested Tests

Create a test file such as:

```text
test_ccft_search.py
```

### Test 1: Degenerate Search Matches Hybrid Retrieval

Given a state with no edges and `diffusion_steps=0`, `ccft_search` should return the same top candidate as `rerank_hybrid`.

### Test 2: Subject-Role-Object Retrieval

Build nodes for:

```text
Alice likes Bob.
Alice owns Book.
Bob lives in Paris.
```

Query:

```text
What does Alice like?
```

Expected:

- top activation includes the Alice-likes-Bob node,
- cleaned facts or top items identify Bob as the object candidate,
- result includes trace diagnostics.

### Test 3: Multiple Coexistent Answers

Build nodes for:

```text
Alice likes Bob.
Alice likes Pizza.
Alice likes Music.
```

Query:

```text
What does Alice like?
```

Expected:

- readout preserves multiple candidates,
- cleanup returns a ranked set or bundle, not a single fabricated answer,
- confidence/warnings reflect multiplicity if needed.

### Test 4: Conductance Opens Between Coactivated Nodes

Create two related evidence nodes with an edge.

Expected after search:

- `edge.kappa` increases when both endpoints are coactivated,
- `edge.kappa` remains bounded by `conductance_max`,
- conductance update appears in trace.

### Test 5: Diffusion Enables One-Hop Evidence Discovery

Create:

```text
claim node -> evidence node
```

Make the claim highly query-relevant and evidence moderately relevant.

Expected:

- evidence node gets higher post-diffusion mass than initial activation,
- evidence appears in top readout items.

### Test 6: Rewrite Produces Supported Claim

Install a test rewrite rule:

```text
claim + evidence -> supported_claim
```

Expected:

- rewrite fires only above threshold,
- output node is inserted as quoted/stabilized field content,
- rewrite trace contains rule id, activation, inputs, and outputs.

### Test 7: Executable Candidate Is Not Run By Default

Create a quoted executable candidate.

Expected:

- `allow_execution=False` returns no execution result,
- warning is added,
- no `eval` or `exec` is called.

### Test 8: Statefulness

Run two searches.

Expected:

- first search inserts a trace node when `reinsert_trace=True`,
- second search can activate that trace node,
- `state.trace_log` grows by one per search call.

## Implementation Notes

### Vector Handling

The existing code uses Python lists. Preserve that style unless the repository already uses NumPy.

If NumPy is introduced, keep public inputs/outputs compatible with lists and avoid breaking existing tests.

### Graph Representation

Start with adjacency dictionaries for simplicity:

```python
out_edges: Dict[str, List[FieldEdge]]
in_edges: Dict[str, List[FieldEdge]]
```

The authoritative edge store can remain:

```python
Dict[Tuple[str, str], FieldEdge]
```

### Temporary Similarity Edges

If no explicit graph exists, bounded search may create temporary similarity edges among active nodes. These should be used for diffusion but not persisted unless explicitly configured.

### Confidence

A simple initial confidence heuristic is acceptable:

```text
confidence = max(diffused_activation) adjusted by cleanup agreement
```

Increase confidence when embedding, VSA, H-SLR, and atom votes agree. Decrease confidence when top candidates disagree, entropy is high, or multiple incompatible facts are coactivated.

### Rendering the Answer

`render_answer(cleaned, execution_result)` should be conservative:

- If execution produced a result, render that result with trace metadata.
- If cleaned facts are available, render facts with confidence and supporting item ids.
- If only top items are available, return top items and a warning that cleanup did not stabilize a fact.
- If confidence is low, return uncertainty rather than a fabricated answer.

## Anti-Goals

Do not implement search as only:

```python
embedding_search(query) -> top_k
```

Do not implement search as only:

```python
rerank_hybrid(query, candidates) -> top_k
```

Do not treat VSA unbinding alone as the whole search loop.

Do not execute latent code without explicit typed authorization.

Do not collapse exact symbolic identity into approximate vector similarity.

Do not update conductance globally over all node pairs.

Do not create unbounded recursive reasoning.

## Acceptance Criteria

The implementation is acceptable when all of the following are true:

1. `ccft_search(...)` runs the full bounded loop: inject, activate, conduct, diffuse, readout, cleanup, rewrite, type-gate, reinsert.
2. The function returns both a result and an updated field state.
3. Initial retrieval still uses the existing VSA/H-SLR/embedding hybrid machinery.
4. Conductance changes are query-sensitive and traceable.
5. Diffusion can change rankings relative to initial activation.
6. Cleanup produces stable symbolic candidates and uncertainty warnings when appropriate.
7. Rewrite rules are bounded, typed, and traceable.
8. Execution is impossible by default and only possible through an explicit type gate and safe runner.
9. Search traces can be reinserted into the field as quoted memory/process structures.
10. Unit tests cover degenerate retrieval, diffusion, conductance, cleanup, rewrite, safety, and statefulness.

## Compact Target Formula

The final implementation should make this true in code:

```text
ccft_search(q):
    q_item        = inject(q)
    α             = activate(q_item, Φ_t)
    κ_{t+1}       = open_conductance(κ_t, α, Φ_t)
    Ψ             = diffuse(α, κ_{t+1})
    r             = readout(Ψ, Φ_t)
    m             = clean(r)
    ΔΦ            = rewrite(m, q_item)
    exec_result   = typed_drop(m) only if explicitly allowed
    Φ_{t+1}       = Φ_t ⊕ ΔΦ ⊕ quote(trace(q, α, Ψ, m))
    return answer(m, exec_result), Φ_{t+1}, κ_{t+1}, trace
```

This is the required interpretation of “search as bounded field evolution under a query.”
