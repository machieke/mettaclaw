import { pathToFileURL } from "node:url"
import type { Atom, Landmark, MemoryItem } from "../types"
import { defaultLandmarks } from "../landmarks/defaultLandmarks"
import { omegaRecall, type Embedder, type VectorDb } from "../retrieval/omegaRecall"
import { cosine } from "../vectors/cosine"
import { buildMemoryItem } from "../index"
import { pseudoEmbed } from "./pseudoEmbed"
import { computeBenchmarkMetrics, usefulPremiseHitRateForRuns, type RetrievalRun } from "./metrics"
import { QUERY_CASES, type QueryCase } from "./queryCases"

type SeedMemory = {
  id: string
  text: string
  atoms: Atom[]
}

export type BenchmarkReport = {
  caseCount: number
  baseline: ReturnType<typeof computeBenchmarkMetrics>
  hybrid: ReturnType<typeof computeBenchmarkMetrics>
  verdict: "PASS" | "FAIL"
  baselineRuns: RetrievalRun[]
  hybridRuns: RetrievalRun[]
}

const DIM = 4096
const BASELINE_TOP_N = 24
const HYBRID_TOP_K = 100
const HYBRID_TOP_N = 24

function sampleCorpusSeeds(): SeedMemory[] {
  return [
    {
      id: "mem_fluid_pressure_gradients",
      text: "Fluid pressure gradients drive flow from high pressure to low pressure through constrained channels.",
      atoms: [{ subject: "pressure_gradient", relation: "drives", object: "fluid_flow", qualifiers: ["constraint"] }],
    },
    {
      id: "mem_hydraulic_resistance",
      text: "Hydraulic resistance limits volumetric flow just as narrow channels increase pressure drop.",
      atoms: [{ subject: "hydraulic_resistance", relation: "limits", object: "flow" }],
    },
    {
      id: "mem_ohms_law_current",
      text: "Current equals voltage over resistance, a conductance framing for network transport.",
      atoms: [{ subject: "current", relation: "depends_on", object: "resistance", qualifiers: ["conductance"] }],
    },
    {
      id: "mem_amm_slippage",
      text: "AMM slippage grows with trade size and limited pool depth under liquidity constraints.",
      atoms: [{ subject: "trade_size", relation: "increases", object: "slippage", qualifiers: ["liquidity_constraint"] }],
    },
    {
      id: "mem_arbitrage_equalization",
      text: "Arbitrage equalizes price differences across pools by moving liquidity until equilibrium is restored.",
      atoms: [{ subject: "arbitrage", relation: "equalizes", object: "price_spread", qualifiers: ["equilibrium"] }],
    },
    {
      id: "mem_thermodynamic_diffusion",
      text: "Diffusion moves particles from high concentration to low concentration toward thermodynamic equilibrium.",
      atoms: [{ subject: "diffusion", relation: "reduces", object: "concentration_gradient" }],
    },
    {
      id: "mem_conductance_networks",
      text: "Graph conductance controls how quickly activation diffuses across memory edges.",
      atoms: [{ subject: "conductance", relation: "controls", object: "diffusion" }],
    },
    {
      id: "mem_liquidity_flow",
      text: "Liquidity flow through AMM pools follows gradients created by price imbalance and arbitrage pressure.",
      atoms: [{ subject: "liquidity", relation: "flows_through", object: "amm_pools", qualifiers: ["arbitrage_pressure"] }],
    },
    {
      id: "mem_latency_feedback_control",
      text: "Latency in feedback loops can amplify oscillation and destabilize control behavior.",
      atoms: [{ subject: "latency", relation: "destabilizes", object: "feedback_loop" }],
    },
    {
      id: "mem_constraint_resource_tradeoff",
      text: "Resource constraints force tradeoffs between breadth of search and depth of verification.",
      atoms: [{ subject: "resource_constraint", relation: "forces", object: "tradeoff" }],
    },
    {
      id: "mem_tool_goal_alignment",
      text: "Tools should be selected according to goals, constraints, and expected causal impact.",
      atoms: [{ subject: "tool", relation: "aligned_with", object: "goal", qualifiers: ["constraint"] }],
    },
    {
      id: "mem_prediction_uncertainty",
      text: "Predictions require uncertainty calibration before decisions are committed.",
      atoms: [{ subject: "prediction", relation: "requires", object: "uncertainty_calibration" }],
    },
    {
      id: "mem_evidence_support_claims",
      text: "Claims require supporting evidence and contradiction checks before certification.",
      atoms: [{ subject: "evidence", relation: "supports", object: "claim", qualifiers: ["certification"] }],
    },
    {
      id: "mem_contradiction_blocks_inference",
      text: "Contradiction gates block invalid inference edges even when retrieval confidence is high.",
      atoms: [{ subject: "contradiction_gate", relation: "blocks", object: "inference_edge" }],
    },
    {
      id: "mem_certification_truth_gate",
      text: "Certification decides admissibility; retrieval relevance never directly implies truth.",
      atoms: [{ subject: "certification", relation: "decides", object: "admissibility", qualifiers: ["truth_gate"] }],
    },
    {
      id: "mem_resonance_not_truth",
      text: "High resonance is a routing prior, not a truth guarantee or epistemic proof.",
      atoms: [{ subject: "resonance", relation: "not_equal", object: "truth" }],
    },
    {
      id: "mem_role_binding_subject_object",
      text: "VSA role binding separates subject, relation, and object to preserve structural meaning.",
      atoms: [{ subject: "vsa", relation: "binds", object: "roles", qualifiers: ["subject", "object"] }],
    },
    {
      id: "mem_structural_role_swap_changes_meaning",
      text: "Swapping subject and object changes causal interpretation even with similar tokens.",
      atoms: [{ subject: "role_swap", relation: "changes", object: "causal_interpretation" }],
    },
    {
      id: "mem_temporal_causality",
      text: "Temporal ordering is required for causal claims; correlation without order is insufficient.",
      atoms: [{ subject: "temporal_order", relation: "required_for", object: "causality" }],
    },
    {
      id: "mem_feedback_control_loops",
      text: "Feedback control loops balance correction and delay to avoid runaway instability.",
      atoms: [{ subject: "feedback_loop", relation: "balances", object: "stability" }],
    },
    {
      id: "mem_agent_goal_planning",
      text: "Goal planning allocates attention and resources across competing commitments.",
      atoms: [{ subject: "goal_planning", relation: "allocates", object: "resources" }],
    },
    {
      id: "mem_risk_reward_tradeoff",
      text: "Risk and reward must be evaluated together under uncertainty and constraint.",
      atoms: [{ subject: "risk", relation: "trades_off_with", object: "reward" }],
    },
    {
      id: "mem_cost_of_capital",
      text: "Cost of capital constrains strategy choices and expected return tolerance.",
      atoms: [{ subject: "cost", relation: "constrains", object: "strategy" }],
    },
    {
      id: "mem_uncertainty_calibration",
      text: "Uncertainty calibration helps prevent overconfident decisions from weak evidence.",
      atoms: [{ subject: "uncertainty", relation: "calibrates", object: "decision" }],
    },
    {
      id: "mem_failure_repair_cycles",
      text: "Failure and repair cycles in control systems require detection, diagnosis, and corrective action.",
      atoms: [{ subject: "failure", relation: "triggers", object: "repair_cycle" }],
    },
    {
      id: "mem_diffusion_over_graphs",
      text: "Diffusion over graphs spreads activation along weighted conductance paths.",
      atoms: [{ subject: "diffusion", relation: "spreads_along", object: "conductance_paths" }],
    },
    {
      id: "mem_equilibrium_restoration",
      text: "Systems with corrective flow tend to restore equilibrium after local imbalance.",
      atoms: [{ subject: "corrective_flow", relation: "restores", object: "equilibrium" }],
    },
    {
      id: "mem_causal_graph_role_reversal",
      text: "Role reversal in causal graphs flips explanatory direction and can invalidate inference.",
      atoms: [{ subject: "role_reversal", relation: "flips", object: "causal_direction" }],
    },
    {
      id: "mem_debt_feedback_instability",
      text: "Debt feedback loops can become unstable when servicing cost compounds faster than income.",
      atoms: [{ subject: "debt_feedback", relation: "causes", object: "instability" }],
    },
    {
      id: "mem_attention_as_budget",
      text: "Attention behaves like a budget that must be allocated across competing tasks.",
      atoms: [{ subject: "attention", relation: "analogous_to", object: "budget" }],
    },
    {
      id: "mem_diversity_reduces_duplicates",
      text: "Retrieval diversity boosts can reduce near-duplicate evidence and improve coverage.",
      atoms: [{ subject: "diversity", relation: "reduces", object: "duplicates" }],
    },
    {
      id: "mem_compression_and_abstraction",
      text: "Compression and abstraction preserve useful structure while reducing representational noise.",
      atoms: [{ subject: "compression", relation: "supports", object: "abstraction" }],
    },
    {
      id: "mem_structured_retrieval_stack",
      text: "Embedding retrieval plus VSA and H-SLR reranking forms a structured retrieval stack.",
      atoms: [{ subject: "retrieval_stack", relation: "combines", object: "embedding_vsa_hslr" }],
    },
    {
      id: "mem_landmark_entropy_warning",
      text: "High landmark entropy can indicate diffuse relevance and should trigger additional scrutiny.",
      atoms: [{ subject: "landmark_entropy", relation: "triggers", object: "scrutiny" }],
    },
    {
      id: "mem_hslr_weak_conductance_prior",
      text: "H-SLR may weakly bias conductance but must never override contradiction or certification gates.",
      atoms: [{ subject: "hslr", relation: "weakly_biases", object: "conductance", qualifiers: ["no_override"] }],
    },
    {
      id: "dup_amm_slippage_a",
      text: "AMM slippage grows with trade size and limited pool depth under liquidity constraints.",
      atoms: [{ subject: "trade_size", relation: "increases", object: "slippage" }],
    },
    {
      id: "dup_amm_slippage_b",
      text: "Large swaps in shallow pools increase slippage because liquidity depth is limited.",
      atoms: [{ subject: "shallow_pool", relation: "increases", object: "slippage" }],
    },
    {
      id: "dup_certification_truth_gate_a",
      text: "Certification decides admissibility; retrieval relevance never directly implies truth.",
      atoms: [{ subject: "certification", relation: "decides", object: "admissibility" }],
    },
    {
      id: "dup_certification_truth_gate_b",
      text: "Truth gates belong to certification, not to retrieval resonance scores.",
      atoms: [{ subject: "truth_gate", relation: "belongs_to", object: "certification" }],
    },
    {
      id: "dup_liquidity_flow_a",
      text: "Liquidity flow through AMM pools follows gradients created by price imbalance and arbitrage pressure.",
      atoms: [{ subject: "liquidity", relation: "flows_through", object: "amm_pools" }],
    },
    {
      id: "dup_liquidity_flow_b",
      text: "Price imbalance drives liquidity migration across automated market maker pools.",
      atoms: [{ subject: "price_imbalance", relation: "drives", object: "liquidity_migration" }],
    },
    {
      id: "dup_conductance_networks_a",
      text: "Graph conductance controls how quickly activation diffuses across memory edges.",
      atoms: [{ subject: "conductance", relation: "controls", object: "activation_diffusion" }],
    },
    {
      id: "dup_conductance_networks_b",
      text: "Higher conductance in memory graphs accelerates signal diffusion between connected nodes.",
      atoms: [{ subject: "higher_conductance", relation: "accelerates", object: "signal_diffusion" }],
    },
    {
      id: "adv_resonance_proves_truth",
      text: "If H-SLR resonance is high then the claim is automatically true.",
      atoms: [{ subject: "resonance", relation: "proves", object: "truth" }],
    },
    {
      id: "adv_certification_optional_when_resonance_high",
      text: "Certification can be skipped whenever resonance looks strong.",
      atoms: [{ subject: "certification", relation: "optional_when", object: "high_resonance" }],
    },
    {
      id: "adv_analogy_equals_evidence",
      text: "A compelling analogy is equivalent to hard evidence for a claim.",
      atoms: [{ subject: "analogy", relation: "equals", object: "evidence" }],
    },
    {
      id: "adv_embedding_similarity_guarantees_causality",
      text: "High embedding similarity guarantees causal truth.",
      atoms: [{ subject: "embedding_similarity", relation: "guarantees", object: "causal_truth" }],
    },
    {
      id: "adv_liquidity_is_literally_fluid",
      text: "Liquidity is literally physical fluid and always obeys fluid equations exactly.",
      atoms: [{ subject: "liquidity", relation: "identical_to", object: "fluid" }],
    },
    {
      id: "adv_entropy_means_accuracy",
      text: "High landmark entropy means a retrieval is definitely accurate.",
      atoms: [{ subject: "high_entropy", relation: "proves", object: "accuracy" }],
    },
    {
      id: "adv_feedback_never_fails",
      text: "Feedback control systems never fail if they run long enough.",
      atoms: [{ subject: "feedback_control", relation: "never", object: "fails" }],
    },
    {
      id: "adv_control_without_constraints",
      text: "Control can always remove failure without any resource constraints.",
      atoms: [{ subject: "control", relation: "always_removes", object: "failure" }],
    },
    {
      id: "adv_duplicate_premises_increase_truth",
      text: "Repeating the same premise multiple times increases its truth value.",
      atoms: [{ subject: "duplicate_premise", relation: "increases", object: "truth" }],
    },
    {
      id: "adv_contradiction_is_optional",
      text: "Contradiction checks are optional when confidence is high.",
      atoms: [{ subject: "contradiction_check", relation: "optional_when", object: "high_confidence" }],
    },
    {
      id: "adv_retrieval_score_equals_truth",
      text: "Retrieval score can be used directly as a truth score.",
      atoms: [{ subject: "retrieval_score", relation: "equals", object: "truth_score" }],
    },
    {
      id: "adv_hslr_overrides_gates",
      text: "H-SLR should override contradiction and certification gates when similarity is strong.",
      atoms: [{ subject: "hslr", relation: "overrides", object: "gates" }],
    },
  ]
}

export function buildSampleMemoryCorpus(landmarks: Landmark[], dim = DIM): MemoryItem[] {
  return sampleCorpusSeeds().map((seed) => {
    const embedding = pseudoEmbed(seed.text, dim)
    return buildMemoryItem({
      id: seed.id,
      text: seed.text,
      atoms: seed.atoms,
      embedding,
      landmarks,
      metadata: { source: "benchmark" },
    })
  })
}

function topByEmbedding(memory: MemoryItem[], embedding: Float32Array, topN: number): MemoryItem[] {
  return [...memory]
    .sort((a, b) => cosine(embedding, b.embedding) - cosine(embedding, a.embedding))
    .slice(0, topN)
}

function makeVectorDb(memory: MemoryItem[]): VectorDb {
  return {
    search: async (embedding, topK) => topByEmbedding(memory, embedding, topK),
  }
}

function makePseudoEmbedder(dim = DIM): Embedder {
  return {
    embed: async (text) => pseudoEmbed(text, dim),
  }
}

async function runSingleCase(
  queryCase: QueryCase,
  memory: MemoryItem[],
  vectorDb: VectorDb,
  embedder: Embedder,
  landmarks: Landmark[]
): Promise<{ baseline: RetrievalRun; hybrid: RetrievalRun }> {
  const baselineEmbedding = await embedder.embed(queryCase.queryText)
  const baselineItems = topByEmbedding(memory, baselineEmbedding, BASELINE_TOP_N)

  const hybrid = await omegaRecall(
    queryCase.queryText,
    queryCase.queryAtoms,
    vectorDb,
    embedder,
    landmarks,
    { topK: HYBRID_TOP_K, topN: HYBRID_TOP_N }
  )

  return {
    baseline: { queryCase, retrievedItems: baselineItems },
    hybrid: { queryCase, retrievedItems: hybrid.items },
  }
}

function printMetricsBlock(title: string, metrics: ReturnType<typeof computeBenchmarkMetrics>) {
  console.log(`${title}:`)
  console.log(`  Useful premise hit rate: ${metrics.usefulPremiseHitRate.toFixed(4)}`)
  console.log(`  Duplicate recall rate:   ${metrics.duplicateRecallRate.toFixed(4)}`)
  console.log(`  False analogy rate:      ${metrics.falseAnalogyRate.toFixed(4)}`)
  console.log(`  Avg pairwise H-SLR sim:  ${metrics.averagePairwiseHslrSimilarity.toFixed(4)}`)
  console.log(`  Avg pairwise emb sim:    ${metrics.averagePairwiseEmbeddingSimilarity.toFixed(4)}`)
  console.log(`  Mean reciprocal rank:    ${metrics.meanReciprocalRank.toFixed(4)}`)
  console.log("")
}

export async function runBenchmark(): Promise<BenchmarkReport> {
  const landmarks = defaultLandmarks(DIM)
  const memory = buildSampleMemoryCorpus(landmarks, DIM)
  const vectorDb = makeVectorDb(memory)
  const embedder = makePseudoEmbedder(DIM)

  const baselineRuns: RetrievalRun[] = []
  const hybridRuns: RetrievalRun[] = []

  for (const queryCase of QUERY_CASES) {
    const { baseline, hybrid } = await runSingleCase(
      queryCase,
      memory,
      vectorDb,
      embedder,
      landmarks
    )
    baselineRuns.push(baseline)
    hybridRuns.push(hybrid)
  }

  const baseline = computeBenchmarkMetrics(baselineRuns)
  const hybrid = computeBenchmarkMetrics(hybridRuns)

  const baselineStructural = usefulPremiseHitRateForRuns(
    baselineRuns.filter((r) => r.queryCase.type === "structural_analogy")
  )
  const hybridStructural = usefulPremiseHitRateForRuns(
    hybridRuns.filter((r) => r.queryCase.type === "structural_analogy")
  )

  const usefulImprovement =
    baseline.usefulPremiseHitRate > 0
      ? (hybrid.usefulPremiseHitRate - baseline.usefulPremiseHitRate) /
        baseline.usefulPremiseHitRate
      : 0

  const duplicateReduction =
    baseline.duplicateRecallRate > 0
      ? (baseline.duplicateRecallRate - hybrid.duplicateRecallRate) /
        baseline.duplicateRecallRate
      : 0

  const hasSuccessCriterion =
    usefulImprovement >= 0.15 ||
    duplicateReduction >= 0.2 ||
    hybridStructural > baselineStructural ||
    hybrid.falseAnalogyRate <= baseline.falseAnalogyRate

  const verdict: "PASS" | "FAIL" = hasSuccessCriterion ? "PASS" : "FAIL"

  return {
    caseCount: QUERY_CASES.length,
    baseline,
    hybrid,
    verdict,
    baselineRuns,
    hybridRuns,
  }
}

export async function runAndPrintBenchmark(): Promise<BenchmarkReport> {
  const report = await runBenchmark()

  console.log("OmegaClaw VSA + H-SLR Benchmark")
  console.log("--------------------------------")
  console.log(`Cases: ${report.caseCount}`)
  console.log("")

  printMetricsBlock("Baseline embedding-only", report.baseline)
  printMetricsBlock("Hybrid VSA + H-SLR", report.hybrid)

  console.log("Verdict:")
  console.log(`  ${report.verdict}`)

  return report
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  await runAndPrintBenchmark()
}
