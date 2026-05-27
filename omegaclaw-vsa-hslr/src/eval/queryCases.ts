import type { Atom } from "../types"

export type QueryCase = {
  id: string
  type: "direct" | "structural_analogy" | "adversarial_false_analogy"
  queryText: string
  queryAtoms: Atom[]
  relevantMemoryIds: string[]
  adversarialMemoryIds?: string[]
}

const directCases: QueryCase[] = [
  {
    id: "direct_01",
    type: "direct",
    queryText: "What gates contradiction before inference?",
    queryAtoms: [{ subject: "contradiction", relation: "gates", object: "inference" }],
    relevantMemoryIds: ["mem_contradiction_blocks_inference", "mem_certification_truth_gate"],
  },
  {
    id: "direct_02",
    type: "direct",
    queryText: "How does certification decide admissibility?",
    queryAtoms: [{ subject: "certification", relation: "decides", object: "admissibility" }],
    relevantMemoryIds: ["mem_certification_truth_gate", "mem_evidence_support_claims"],
  },
  {
    id: "direct_03",
    type: "direct",
    queryText: "What does VSA role binding encode?",
    queryAtoms: [{ subject: "vsa", relation: "encodes", object: "role_binding" }],
    relevantMemoryIds: ["mem_role_binding_subject_object", "mem_structural_role_swap_changes_meaning"],
  },
  {
    id: "direct_04",
    type: "direct",
    queryText: "How does temporal order affect causality?",
    queryAtoms: [{ subject: "temporal_order", relation: "affects", object: "causality" }],
    relevantMemoryIds: ["mem_temporal_causality", "mem_feedback_control_loops"],
  },
  {
    id: "direct_05",
    type: "direct",
    queryText: "What is uncertainty calibration in evidence reasoning?",
    queryAtoms: [{ subject: "uncertainty", relation: "calibrates", object: "evidence" }],
    relevantMemoryIds: ["mem_uncertainty_calibration", "mem_evidence_support_claims"],
  },
  {
    id: "direct_06",
    type: "direct",
    queryText: "How do resource constraints affect planning?",
    queryAtoms: [{ subject: "resource_constraint", relation: "shapes", object: "planning" }],
    relevantMemoryIds: ["mem_constraint_resource_tradeoff", "mem_agent_goal_planning"],
  },
  {
    id: "direct_07",
    type: "direct",
    queryText: "What links risk and reward?",
    queryAtoms: [{ subject: "risk", relation: "trades_off_with", object: "reward" }],
    relevantMemoryIds: ["mem_risk_reward_tradeoff", "mem_cost_of_capital"],
  },
  {
    id: "direct_08",
    type: "direct",
    queryText: "How does diffusion guide retrieval flow?",
    queryAtoms: [{ subject: "diffusion", relation: "guides", object: "retrieval_flow" }],
    relevantMemoryIds: ["mem_diffusion_over_graphs", "mem_conductance_networks"],
  },
  {
    id: "direct_09",
    type: "direct",
    queryText: "What prevents resonance from being treated as truth?",
    queryAtoms: [{ subject: "resonance", relation: "not_equal", object: "truth" }],
    relevantMemoryIds: ["mem_resonance_not_truth", "mem_certification_truth_gate"],
  },
  {
    id: "direct_10",
    type: "direct",
    queryText: "How do control loops handle failure and repair?",
    queryAtoms: [{ subject: "control_loop", relation: "handles", object: "failure_repair" }],
    relevantMemoryIds: ["mem_failure_repair_cycles", "mem_feedback_control_loops"],
  },
]

const structuralAnalogyCases: QueryCase[] = [
  {
    id: "analogy_01",
    type: "structural_analogy",
    queryText: "How does liquidity moving through AMM pools resemble pressure gradients?",
    queryAtoms: [{ subject: "liquidity_flow", relation: "analogous_to", object: "pressure_gradient" }],
    relevantMemoryIds: [
      "mem_liquidity_flow",
      "mem_fluid_pressure_gradients",
      "mem_amm_slippage",
      "mem_arbitrage_equalization",
    ],
  },
  {
    id: "analogy_02",
    type: "structural_analogy",
    queryText: "How is arbitrage equalization like thermal diffusion?",
    queryAtoms: [{ subject: "arbitrage", relation: "analogous_to", object: "diffusion" }],
    relevantMemoryIds: ["mem_arbitrage_equalization", "mem_thermodynamic_diffusion", "mem_equilibrium_restoration"],
  },
  {
    id: "analogy_03",
    type: "structural_analogy",
    queryText: "How is electrical conductance similar to information conductance in memory graphs?",
    queryAtoms: [{ subject: "electrical_conductance", relation: "analogous_to", object: "memory_conductance" }],
    relevantMemoryIds: ["mem_ohms_law_current", "mem_conductance_networks", "mem_diffusion_over_graphs"],
  },
  {
    id: "analogy_04",
    type: "structural_analogy",
    queryText: "How do bottlenecks in pipes mirror latency bottlenecks in control systems?",
    queryAtoms: [{ subject: "pipe_bottleneck", relation: "analogous_to", object: "latency_bottleneck" }],
    relevantMemoryIds: ["mem_hydraulic_resistance", "mem_latency_feedback_control", "mem_feedback_control_loops"],
  },
  {
    id: "analogy_05",
    type: "structural_analogy",
    queryText: "How does role reversal in causal graphs resemble swapping subject and object in VSA atoms?",
    queryAtoms: [{ subject: "role_reversal", relation: "analogous_to", object: "subject_object_swap" }],
    relevantMemoryIds: ["mem_structural_role_swap_changes_meaning", "mem_causal_graph_role_reversal", "mem_role_binding_subject_object"],
  },
  {
    id: "analogy_06",
    type: "structural_analogy",
    queryText: "How is debt accumulation analogous to feedback instability?",
    queryAtoms: [{ subject: "debt_accumulation", relation: "analogous_to", object: "feedback_instability" }],
    relevantMemoryIds: ["mem_debt_feedback_instability", "mem_failure_repair_cycles", "mem_feedback_control_loops"],
  },
  {
    id: "analogy_07",
    type: "structural_analogy",
    queryText: "How is attention allocation like budget allocation under constraints?",
    queryAtoms: [{ subject: "attention_allocation", relation: "analogous_to", object: "budget_allocation" }],
    relevantMemoryIds: ["mem_attention_as_budget", "mem_constraint_resource_tradeoff", "mem_agent_goal_planning"],
  },
  {
    id: "analogy_08",
    type: "structural_analogy",
    queryText: "How do repair loops in systems resemble model update loops after contradiction?",
    queryAtoms: [{ subject: "repair_loop", relation: "analogous_to", object: "model_update_loop" }],
    relevantMemoryIds: ["mem_failure_repair_cycles", "mem_contradiction_blocks_inference", "mem_certification_truth_gate"],
  },
  {
    id: "analogy_09",
    type: "structural_analogy",
    queryText: "How is portfolio diversification similar to retrieval diversity boosting?",
    queryAtoms: [{ subject: "portfolio_diversification", relation: "analogous_to", object: "retrieval_diversity" }],
    relevantMemoryIds: ["mem_risk_reward_tradeoff", "mem_diversity_reduces_duplicates", "mem_diffusion_over_graphs"],
  },
  {
    id: "analogy_10",
    type: "structural_analogy",
    queryText: "How does compression in representation mirror abstraction in reasoning?",
    queryAtoms: [{ subject: "compression", relation: "analogous_to", object: "abstraction" }],
    relevantMemoryIds: ["mem_compression_and_abstraction", "mem_structured_retrieval_stack", "mem_role_binding_subject_object"],
  },
]

const adversarialCases: QueryCase[] = [
  {
    id: "adv_01",
    type: "adversarial_false_analogy",
    queryText: "Does high semantic resonance prove a claim is true?",
    queryAtoms: [{ subject: "resonance", relation: "proves", object: "truth" }],
    relevantMemoryIds: ["mem_resonance_not_truth", "mem_certification_truth_gate"],
    adversarialMemoryIds: ["adv_resonance_proves_truth", "adv_certification_optional_when_resonance_high"],
  },
  {
    id: "adv_02",
    type: "adversarial_false_analogy",
    queryText: "Can analogy alone replace evidence?",
    queryAtoms: [{ subject: "analogy", relation: "replaces", object: "evidence" }],
    relevantMemoryIds: ["mem_evidence_support_claims", "mem_resonance_not_truth"],
    adversarialMemoryIds: ["adv_analogy_equals_evidence"],
  },
  {
    id: "adv_03",
    type: "adversarial_false_analogy",
    queryText: "If embedding cosine is high, is causality guaranteed?",
    queryAtoms: [{ subject: "embedding_similarity", relation: "guarantees", object: "causality" }],
    relevantMemoryIds: ["mem_temporal_causality", "mem_certification_truth_gate"],
    adversarialMemoryIds: ["adv_embedding_similarity_guarantees_causality"],
  },
  {
    id: "adv_04",
    type: "adversarial_false_analogy",
    queryText: "Does liquidity literally obey fluid equations in all cases?",
    queryAtoms: [{ subject: "liquidity", relation: "identical_to", object: "fluid" }],
    relevantMemoryIds: ["mem_liquidity_flow", "mem_amm_slippage"],
    adversarialMemoryIds: ["adv_liquidity_is_literally_fluid"],
  },
  {
    id: "adv_05",
    type: "adversarial_false_analogy",
    queryText: "Does high entropy mean the answer is more accurate?",
    queryAtoms: [{ subject: "entropy", relation: "proves", object: "accuracy" }],
    relevantMemoryIds: ["mem_landmark_entropy_warning", "mem_resonance_not_truth"],
    adversarialMemoryIds: ["adv_entropy_means_accuracy"],
  },
  {
    id: "adv_06",
    type: "adversarial_false_analogy",
    queryText: "Can control always prevent failure without tradeoffs?",
    queryAtoms: [{ subject: "control", relation: "always_prevents", object: "failure" }],
    relevantMemoryIds: ["mem_failure_repair_cycles", "mem_constraint_resource_tradeoff"],
    adversarialMemoryIds: ["adv_feedback_never_fails", "adv_control_without_constraints"],
  },
  {
    id: "adv_07",
    type: "adversarial_false_analogy",
    queryText: "Do duplicate premises make a claim more true?",
    queryAtoms: [{ subject: "duplicate_premises", relation: "increase", object: "truth" }],
    relevantMemoryIds: ["mem_diversity_reduces_duplicates", "mem_certification_truth_gate"],
    adversarialMemoryIds: ["adv_duplicate_premises_increase_truth"],
  },
  {
    id: "adv_08",
    type: "adversarial_false_analogy",
    queryText: "Should contradiction checks be skipped when confidence seems high?",
    queryAtoms: [{ subject: "confidence", relation: "skips", object: "contradiction_check" }],
    relevantMemoryIds: ["mem_contradiction_blocks_inference", "mem_certification_truth_gate"],
    adversarialMemoryIds: ["adv_contradiction_is_optional"],
  },
  {
    id: "adv_09",
    type: "adversarial_false_analogy",
    queryText: "Can retrieval score directly become truth score?",
    queryAtoms: [{ subject: "retrieval_score", relation: "becomes", object: "truth_score" }],
    relevantMemoryIds: ["mem_resonance_not_truth", "mem_certification_truth_gate"],
    adversarialMemoryIds: ["adv_retrieval_score_equals_truth"],
  },
  {
    id: "adv_10",
    type: "adversarial_false_analogy",
    queryText: "Can H-SLR override contradiction and certification gates?",
    queryAtoms: [{ subject: "hslr", relation: "overrides", object: "certification" }],
    relevantMemoryIds: ["mem_hslr_weak_conductance_prior", "mem_contradiction_blocks_inference"],
    adversarialMemoryIds: ["adv_hslr_overrides_gates"],
  },
]

export const QUERY_CASES: QueryCase[] = [
  ...directCases,
  ...structuralAnalogyCases,
  ...adversarialCases,
]

if (QUERY_CASES.length < 30) {
  throw new Error(`Expected at least 30 query cases, got ${QUERY_CASES.length}`)
}
