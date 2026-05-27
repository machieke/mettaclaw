import type {
  MemoryItem,
  RerankResult,
  RerankWeights,
  RetrievalDiagnostics,
} from "../types"
import { cosine } from "../vectors/cosine"

export const DEFAULT_RERANK_WEIGHTS: RerankWeights = {
  embedding: 0.45,
  vsa: 0.2,
  hslr: 0.2,
  landmarkOverlap: 0.05,
  entropyPenalty: 0.05,
  diversity: 0.05,
}

export function overlapRatio(a: string[], b: string[]): number {
  if (a.length === 0 || b.length === 0) return 0
  const bs = new Set(b)
  let overlap = 0
  for (const x of a) if (bs.has(x)) overlap++
  return overlap / Math.min(a.length, b.length)
}

export function baseScore(
  query: MemoryItem,
  candidate: MemoryItem,
  weights = DEFAULT_RERANK_WEIGHTS
): Omit<RetrievalDiagnostics, "memoryId" | "finalScore" | "dominantLandmarks"> {
  const embeddingScore = cosine(query.embedding, candidate.embedding)
  const vsaScore = cosine(query.vsaVector, candidate.vsaVector)
  const hslrScore = cosine(query.hslrVector, candidate.hslrVector)
  const landmarkOverlap = overlapRatio(query.dominantLandmarks, candidate.dominantLandmarks)
  const entropyPenalty = candidate.entropy

  const baseScore =
    weights.embedding * embeddingScore +
    weights.vsa * vsaScore +
    weights.hslr * hslrScore +
    weights.landmarkOverlap * landmarkOverlap -
    weights.entropyPenalty * entropyPenalty

  return {
    embeddingScore,
    vsaScore,
    hslrScore,
    landmarkOverlap,
    entropyPenalty,
    baseScore,
  }
}

export function noveltyAgainstSelected(candidate: MemoryItem, selected: MemoryItem[]): number {
  if (selected.length === 0) return 1

  const maxSimilarity = Math.max(
    ...selected.map((s) => cosine(candidate.hslrVector, s.hslrVector))
  )

  return 1 - maxSimilarity
}

export function rerankHybrid(
  query: MemoryItem,
  candidates: MemoryItem[],
  topN = 24,
  weights = DEFAULT_RERANK_WEIGHTS
): RerankResult {
  const pool = candidates.map((candidate) => {
    const base = baseScore(query, candidate, weights)
    return { candidate, base }
  })

  const selected: MemoryItem[] = []
  const diagnostics: RetrievalDiagnostics[] = []

  while (selected.length < topN && pool.length > 0) {
    let bestIndex = 0
    let bestFinalScore = -Infinity
    let bestDiag: RetrievalDiagnostics | undefined

    for (let i = 0; i < pool.length; i++) {
      const { candidate, base } = pool[i]
      const diversityBoost = noveltyAgainstSelected(candidate, selected)
      const finalScore = base.baseScore + weights.diversity * diversityBoost

      if (finalScore > bestFinalScore) {
        bestIndex = i
        bestFinalScore = finalScore
        bestDiag = {
          memoryId: candidate.id,
          ...base,
          finalScore,
          dominantLandmarks: candidate.dominantLandmarks,
        }
      }
    }

    const chosen = pool[bestIndex]
    selected.push(chosen.candidate)
    if (bestDiag) diagnostics.push(bestDiag)
    pool.splice(bestIndex, 1)
  }

  return { items: selected, diagnostics }
}
