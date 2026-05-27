import type { MemoryItem } from "../types"
import { cosine } from "../vectors/cosine"

export function hslrConductanceBoost(
  a: MemoryItem,
  b: MemoryItem,
  lambda = 0.15
): number {
  const sim = cosine(a.hslrVector, b.hslrVector)
  return 1 + lambda * sim
}

export function effectiveConductance(
  baseConductance: number,
  a: MemoryItem,
  b: MemoryItem,
  lambda = 0.15
): number {
  return baseConductance * hslrConductanceBoost(a, b, lambda)
}
