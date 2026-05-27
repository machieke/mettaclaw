import { describe, expect, it } from "vitest"
import { defaultLandmarks } from "../landmarks/defaultLandmarks"
import { cosine } from "../vectors/cosine"
import { projectHSLR } from "../vectors/hslr"
import { symbolVector } from "../vectors/vsa"

function slightPerturbation(v: Float32Array): Float32Array {
  const out = new Float32Array(v)
  const flips = Math.max(1, Math.floor(v.length * 0.05))
  for (let i = 0; i < flips; i++) {
    const idx = (i * 37) % v.length
    out[idx] = -out[idx]
  }
  return out
}

describe("hslr", () => {
  const dim = 4096
  const landmarks = defaultLandmarks(dim)

  it("creates the expected projection dimension", () => {
    const embedding = symbolVector("embed:a", dim)
    const sig = projectHSLR(embedding, landmarks)
    expect(sig.vector.length).toBe(32 * 4 * 2)
  })

  it("is deterministic", () => {
    const embedding = symbolVector("embed:b", dim)
    const a = projectHSLR(embedding, landmarks)
    const b = projectHSLR(embedding, landmarks)
    expect(Array.from(a.vector)).toEqual(Array.from(b.vector))
    expect(a.dominantLandmarks).toEqual(b.dominantLandmarks)
    expect(a.entropy).toBeCloseTo(b.entropy, 8)
  })

  it("returns dominant landmarks", () => {
    const embedding = symbolVector("embed:c", dim)
    const sig = projectHSLR(embedding, landmarks)
    expect(sig.dominantLandmarks.length).toBe(5)
    expect(sig.dominantLandmarks.every((x) => landmarks.some((l) => l.id === x))).toBe(true)
  })

  it("keeps entropy in [0,1]", () => {
    const embedding = symbolVector("embed:d", dim)
    const sig = projectHSLR(embedding, landmarks)
    expect(sig.entropy).toBeGreaterThanOrEqual(0)
    expect(sig.entropy).toBeLessThanOrEqual(1)
  })

  it("similar embeddings have higher H-SLR cosine than dissimilar embeddings", () => {
    const base = symbolVector("embed:base", dim)
    const similar = slightPerturbation(base)
    const far = symbolVector("embed:far", dim)

    const hBase = projectHSLR(base, landmarks).vector
    const hSimilar = projectHSLR(similar, landmarks).vector
    const hFar = projectHSLR(far, landmarks).vector

    expect(cosine(hBase, hSimilar)).toBeGreaterThan(cosine(hBase, hFar))
  })
})
