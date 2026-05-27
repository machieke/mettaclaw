import type { MemoryItem } from "../types"
import { cosine } from "../vectors/cosine"
import type { QueryCase } from "./queryCases"

export type BenchmarkMetrics = {
  usefulPremiseHitRate: number
  duplicateRecallRate: number
  falseAnalogyRate: number
  averagePairwiseHslrSimilarity: number
  averagePairwiseEmbeddingSimilarity: number
  meanReciprocalRank: number
}

export type RetrievalRun = {
  queryCase: QueryCase
  retrievedItems: MemoryItem[]
}

function firstRelevantRank(run: RetrievalRun): number {
  const relevant = new Set(run.queryCase.relevantMemoryIds)
  for (let i = 0; i < run.retrievedItems.length; i++) {
    if (relevant.has(run.retrievedItems[i].id)) return i + 1
  }
  return 0
}

function usefulHitRate(runs: RetrievalRun[]): number {
  let hits = 0
  let total = 0

  for (const run of runs) {
    const retrieved = new Set(run.retrievedItems.map((x) => x.id))
    total += run.queryCase.relevantMemoryIds.length

    for (const id of run.queryCase.relevantMemoryIds) {
      if (retrieved.has(id)) hits++
    }
  }

  return total > 0 ? hits / total : 0
}

function falseAnalogyRate(runs: RetrievalRun[]): number {
  let adversarialHits = 0
  let totalAdversarial = 0

  for (const run of runs) {
    const adversarial = run.queryCase.adversarialMemoryIds ?? []
    if (adversarial.length === 0) continue

    const retrieved = new Set(run.retrievedItems.map((x) => x.id))
    totalAdversarial += adversarial.length

    for (const id of adversarial) {
      if (retrieved.has(id)) adversarialHits++
    }
  }

  return totalAdversarial > 0 ? adversarialHits / totalAdversarial : 0
}

function duplicateRateForItems(items: MemoryItem[], threshold = 0.92): number {
  if (items.length <= 1) return 0

  const representatives: MemoryItem[] = []
  let duplicates = 0

  for (const item of items) {
    const isDuplicate = representatives.some(
      (r) => r.text === item.text || cosine(r.embedding, item.embedding) >= threshold
    )

    if (isDuplicate) {
      duplicates++
    } else {
      representatives.push(item)
    }
  }

  return duplicates / items.length
}

function duplicateRecallRate(runs: RetrievalRun[]): number {
  if (runs.length === 0) return 0
  const total = runs.reduce((acc, run) => acc + duplicateRateForItems(run.retrievedItems), 0)
  return total / runs.length
}

function averagePairwiseSimilarity(
  runs: RetrievalRun[],
  vectorSelector: (item: MemoryItem) => Float32Array
): number {
  let sum = 0
  let count = 0

  for (const run of runs) {
    const items = run.retrievedItems
    for (let i = 0; i < items.length; i++) {
      for (let j = i + 1; j < items.length; j++) {
        sum += cosine(vectorSelector(items[i]), vectorSelector(items[j]))
        count++
      }
    }
  }

  return count > 0 ? sum / count : 0
}

function meanReciprocalRank(runs: RetrievalRun[]): number {
  if (runs.length === 0) return 0
  let sum = 0

  for (const run of runs) {
    const rank = firstRelevantRank(run)
    sum += rank > 0 ? 1 / rank : 0
  }

  return sum / runs.length
}

export function computeBenchmarkMetrics(runs: RetrievalRun[]): BenchmarkMetrics {
  return {
    usefulPremiseHitRate: usefulHitRate(runs),
    duplicateRecallRate: duplicateRecallRate(runs),
    falseAnalogyRate: falseAnalogyRate(runs),
    averagePairwiseHslrSimilarity: averagePairwiseSimilarity(runs, (x) => x.hslrVector),
    averagePairwiseEmbeddingSimilarity: averagePairwiseSimilarity(runs, (x) => x.embedding),
    meanReciprocalRank: meanReciprocalRank(runs),
  }
}

export function usefulPremiseHitRateForRuns(runs: RetrievalRun[]): number {
  return usefulHitRate(runs)
}
