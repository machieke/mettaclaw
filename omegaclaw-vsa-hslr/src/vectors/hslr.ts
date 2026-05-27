import type { HSLRSignature, Landmark, Vec } from "../types"
import { cosine } from "./cosine"
import { l2Normalize } from "./normalize"

export const DEFAULT_HSLR_FREQUENCIES = [1, 2, 4, 8]

export function entropyFromScores(scores: number[]): number {
  const positives = scores.map((x) => Math.max(0, x))
  const sum = positives.reduce((a, b) => a + b, 0)
  if (sum <= 0) return 1

  let entropy = 0
  for (const x of positives) {
    const p = x / sum
    if (p > 0) entropy -= p * Math.log2(p)
  }

  const maxEntropy = Math.log2(positives.length || 1)
  return maxEntropy > 0 ? entropy / maxEntropy : 0
}

export function projectHSLR(
  embedding: Vec,
  landmarks: Landmark[],
  frequencies = DEFAULT_HSLR_FREQUENCIES
): HSLRSignature {
  const features: number[] = []
  const landmarkScores: Record<string, number> = {}

  const scored = landmarks.map((landmark) => {
    const sim = cosine(embedding, landmark.embedding)
    const d = 1 - sim
    landmarkScores[landmark.id] = sim

    for (const w of frequencies) {
      features.push(Math.sin(Math.PI * w * d) * landmark.weight)
      features.push(Math.cos(Math.PI * w * d) * landmark.weight)
    }

    return { id: landmark.id, sim }
  })

  const dominantLandmarks = [...scored]
    .sort((a, b) => b.sim - a.sim)
    .slice(0, 5)
    .map((x) => x.id)

  return {
    vector: l2Normalize(Float32Array.from(features)),
    dominantLandmarks,
    entropy: entropyFromScores(scored.map((x) => x.sim)),
    landmarkScores,
  }
}
