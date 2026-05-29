import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ccft_search import (  # noqa: E402
    FieldEdge,
    FieldNode,
    FieldState,
    RewriteRule,
    SearchConfig,
    ccft_search,
)
from vsa_hslr import (  # noqa: E402
    build_memory_item,
    build_query_item,
    decode_atoms,
    default_landmarks,
    effective_conductance,
    extract_atoms,
    rerank_hybrid,
)


EMBED_DIM = 48


def embed_text(text):
    vec = [0.0] * EMBED_DIM
    tokens = re.findall(r"[a-z0-9_]+", str(text).lower())
    if not tokens:
        return vec

    for tok in tokens:
        digest = hashlib.sha256(tok.encode("utf-8")).digest()
        for i in range(EMBED_DIM):
            vec[i] += float((digest[i % len(digest)] % 17) - 8)
    return vec


def make_state(text_rows):
    landmarks = default_landmarks(EMBED_DIM)
    state = FieldState(landmarks=landmarks)
    for idx, text in enumerate(text_rows, start=1):
        atoms = extract_atoms(text)
        embedding = embed_text(text)
        item = build_memory_item(
            item_id=f"n{idx}",
            text=text,
            atoms=atoms,
            embedding=embedding,
            landmarks=landmarks,
        )
        state.nodes[item["id"]] = FieldNode(id=item["id"], item=item, node_type="memory")
    return state


def test_degenerate_matches_hybrid_top_result():
    state = make_state(
        [
            "Alpha systems improve throughput.",
            "Beta models track risk.",
            "Gamma logs store events.",
        ]
    )

    query_text = "alpha throughput"
    query_item = build_query_item(query_text, extract_atoms(query_text), embed_text(query_text), state.landmarks)
    candidates = [node.item for node in state.nodes.values()]
    expected = rerank_hybrid(query_item, candidates, top_n=1)["items"][0]["id"]

    result = ccft_search(
        query_text=query_text,
        state=state,
        embed_text_fn=embed_text,
        config=SearchConfig(
            diffusion_steps=0,
            adjacency_expansion_depth=0,
            top_k_seed=64,
            top_k_active=8,
            reinsert_trace=False,
        ),
    )

    assert result.top_items
    assert result.top_items[0]["id"] == expected


def test_subject_role_object_retrieval():
    state = make_state(
        [
            "Alice likes Bob.",
            "Alice owns a book.",
            "Bob lives in Paris.",
        ]
    )

    result = ccft_search(
        query_text="What does Alice like?",
        state=state,
        embed_text_fn=embed_text,
        config=SearchConfig(top_k_active=8, reinsert_trace=False),
    )

    assert result.top_items
    top_texts = [row["text"].lower() for row in result.top_items]
    assert any("alice likes bob" in text for text in top_texts)
    assert isinstance(result.trace.activation, dict)
    assert "readoutSummary" in result.diagnostics


def test_multiple_coexistent_answers_preserved():
    state = make_state(
        [
            "Alice likes Bob.",
            "Alice likes pizza.",
            "Alice likes music.",
            "Charlie likes tea.",
        ]
    )

    result = ccft_search(
        query_text="What does Alice like?",
        state=state,
        embed_text_fn=embed_text,
        config=SearchConfig(top_k_active=12, reinsert_trace=False),
    )

    objects = {fact["object"] for fact in result.cleaned.facts if fact.get("relation") == "likes"}
    assert len(objects.intersection({"bob", "pizza", "music"})) >= 2


def test_conductance_opens_and_is_bounded():
    state = make_state(
        [
            "Evidence supports the claim.",
            "Claim references evidence.",
        ]
    )
    state.edges[("n1", "n2")] = FieldEdge(source="n1", target="n2", relation="supports", kappa=1.0)
    old_kappa = state.edges[("n1", "n2")].kappa

    result = ccft_search(
        query_text="claim evidence support",
        state=state,
        embed_text_fn=embed_text,
        config=SearchConfig(
            top_k_active=2,
            diffusion_steps=1,
            conductance_eta=0.8,
            conductance_max=2.0,
            reinsert_trace=False,
        ),
    )

    new_kappa = result.state.edges[("n1", "n2")].kappa
    assert new_kappa >= old_kappa
    assert new_kappa <= 2.0
    assert result.trace.conductance_updates


def test_diffusion_enables_one_hop_evidence():
    state = make_state(
        [
            "Claim core_token is valid.",
            "Supporting evidence contains auxiliary details.",
            "Unrelated storage node for archives.",
        ]
    )
    state.edges[("n1", "n2")] = FieldEdge(source="n1", target="n2", relation="evidence", kappa=1.0)

    result = ccft_search(
        query_text="core_token claim",
        state=state,
        embed_text_fn=embed_text,
        config=SearchConfig(
            top_k_active=3,
            diffusion_steps=4,
            diffusion_restart=0.05,
            reinsert_trace=False,
        ),
    )

    initial = float(result.activation.get("n2", 0.0))
    post = float(result.diffused_activation.get("n2", 0.0))
    assert post > initial


class SupportRewrite(RewriteRule):
    id = "support_rewrite"
    threshold = 0.5

    def activation(self, cleaned, query_item, state, psi):
        for fact in cleaned.facts:
            if fact.get("relation") == "supports":
                return 0.9
        return 0.0

    def apply(self, cleaned, query_item, state, strength):
        return [
            {
                "id": "rewrite_supported_claim",
                "node_type": "result",
                "quoted": True,
                "item": {"text": "supported_claim synthesized from claim+evidence"},
                "metadata": {"from_rule": "support_rewrite", "strength": float(strength)},
            }
        ]


def test_rewrite_rule_fires_once_and_traces():
    state = make_state(
        [
            "Evidence supports claim x.",
            "Claim x requests support.",
        ]
    )
    state.rewrite_rules = [SupportRewrite()]

    result = ccft_search(
        query_text="does evidence support claim x",
        state=state,
        embed_text_fn=embed_text,
        config=SearchConfig(top_k_active=4, reinsert_trace=False),
    )

    assert len(result.rewrite_trace) == 1
    record = result.rewrite_trace[0]
    assert record.rule_id == "support_rewrite"
    assert "rewrite_supported_claim" in record.outputs
    assert "rewrite_supported_claim" in result.state.nodes
    assert result.state.nodes["rewrite_supported_claim"].quoted is True


def test_executable_candidate_not_run_by_default():
    state = make_state(["Run shell command rm -rf path"])
    state.nodes["n1"].executable_type = "CodeType"
    state.type_registry["CodeType"] = {"name": "CodeType"}

    result = ccft_search(
        query_text="run shell command",
        state=state,
        embed_text_fn=embed_text,
        allow_execution=False,
        config=SearchConfig(top_k_active=2, reinsert_trace=False),
    )

    assert result.execution_result is None
    assert any("not run" in warning.lower() for warning in result.cleaned.warnings)


def test_statefulness_reinserts_trace_nodes():
    state = make_state(["Alice likes Bob.", "Alice likes pizza."])
    cfg = SearchConfig(top_k_active=8, reinsert_trace=True, mutate_state=True)

    first = ccft_search("What does Alice like?", state, embed_text, config=cfg)
    assert len(first.state.trace_log) == 1
    trace_nodes_after_first = [n.id for n in first.state.nodes.values() if n.node_type == "trace"]
    assert trace_nodes_after_first

    second = ccft_search("What does Alice like?", first.state, embed_text, config=cfg)
    assert len(second.state.trace_log) == 2
    assert any(node_id.startswith("trace_") for node_id in second.state.nodes)
    assert any(node_id.startswith("trace_") for node_id in second.activation)


def test_backward_compatibility_helpers_still_work():
    text = "Alice validates evidence."
    atoms = extract_atoms(text)
    assert atoms

    landmarks = default_landmarks(EMBED_DIM)
    memory_item = build_memory_item("m1", text, atoms, embed_text(text), landmarks)
    query_item = build_query_item("evidence validation", extract_atoms("evidence validation"), embed_text("evidence validation"), landmarks)
    assert "vsa_vector" in memory_item
    assert "hslr_vector" in memory_item
    ranked = rerank_hybrid(query_item, [memory_item], top_n=1)
    assert ranked["items"][0]["id"] == "m1"

    symbols = []
    for atom in atoms:
        symbols.extend([atom.get("subject"), atom.get("relation"), atom.get("object")])
    symbols = [s for s in symbols if s]
    decoded = decode_atoms(memory_item["vsa_vector"], symbols, max_atoms=1, threshold=-1.0, top_k=1)
    assert isinstance(decoded, list)

    eff = effective_conductance(1.0, query_item, memory_item)
    assert isinstance(eff, float)
    assert eff > 0.0
