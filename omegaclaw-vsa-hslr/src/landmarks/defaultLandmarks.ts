import type { Landmark } from "../types"
import { symbolVector } from "../vectors/vsa"

export const DEFAULT_LANDMARK_DIM = 4096

export function defaultLandmarks(dim = DEFAULT_LANDMARK_DIM): Landmark[] {
  const specs: Array<Omit<Landmark, "embedding">> = [
    { id: "causality", label: "Causality", type: "relation", weight: 1 },
    { id: "evidence", label: "Evidence", type: "epistemic", weight: 1 },
    { id: "contradiction", label: "Contradiction", type: "epistemic", weight: 1 },
    { id: "agency", label: "Agency", type: "causal_role", weight: 1 },
    { id: "constraint", label: "Constraint", type: "causal_role", weight: 1 },
    { id: "resource", label: "Resource", type: "causal_role", weight: 1 },
    { id: "tool", label: "Tool", type: "causal_role", weight: 1 },
    { id: "goal", label: "Goal", type: "causal_role", weight: 1 },
    { id: "prediction", label: "Prediction", type: "epistemic", weight: 1 },
    { id: "uncertainty", label: "Uncertainty", type: "epistemic", weight: 1 },
    { id: "analogy", label: "Analogy", type: "relation", weight: 1 },
    { id: "temporal_order", label: "Temporal Order", type: "temporal", weight: 1 },
    { id: "feedback", label: "Feedback", type: "control", weight: 1 },
    { id: "control", label: "Control", type: "control", weight: 1 },
    { id: "memory", label: "Memory", type: "domain", weight: 1 },
    { id: "obligation", label: "Obligation", type: "domain", weight: 1 },
    { id: "attention", label: "Attention", type: "domain", weight: 1 },
    { id: "commitment", label: "Commitment", type: "domain", weight: 1 },
    { id: "diffusion", label: "Diffusion", type: "relation", weight: 1 },
    { id: "compression", label: "Compression", type: "relation", weight: 1 },
    { id: "abstraction", label: "Abstraction", type: "relation", weight: 1 },
    { id: "classification", label: "Classification", type: "relation", weight: 1 },
    { id: "identity", label: "Identity", type: "relation", weight: 1 },
    { id: "trust", label: "Trust", type: "epistemic", weight: 1 },
    { id: "risk", label: "Risk", type: "epistemic", weight: 1 },
    { id: "reward", label: "Reward", type: "economic", weight: 1 },
    { id: "cost", label: "Cost", type: "economic", weight: 1 },
    { id: "liquidity", label: "Liquidity", type: "economic", weight: 1 },
    { id: "flow", label: "Flow", type: "relation", weight: 1 },
    { id: "equilibrium", label: "Equilibrium", type: "relation", weight: 1 },
    { id: "failure", label: "Failure", type: "epistemic", weight: 1 },
    { id: "repair", label: "Repair", type: "control", weight: 1 },
  ]

  return specs.map((s) => ({
    ...s,
    embedding: symbolVector(`LANDMARK:${s.id}`, dim),
  }))
}
