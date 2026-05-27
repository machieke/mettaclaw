import { describe, expect, it } from "vitest"
import type { Atom, MemoryItem } from "../types"
import { rerankHybrid } from "../retrieval/rerank"

function item(input: {
  id: string
  embedding: number[]
  vsa: number[]
  hslr: number[]
  landmarks?: string[]
  entropy?: number
  atoms?: Atom[]
}): MemoryItem {
  return {
    id: input.id,
    text: input.id,
    atoms: input.atoms ?? [],
    embedding: Float32Array.from(input.embedding),
    vsaVector: Float32Array.from(input.vsa),
    hslrVector: Float32Array.from(input.hslr),
    dominantLandmarks: input.landmarks ?? ["a", "b", "c"],
    entropy: input.entropy ?? 0.2,
  }
}

describe("rerankHybrid", () => {
  const query = item({
    id: "query",
    embedding: [1, 0],
    vsa: [1, 0],
    hslr: [1, 0],
    landmarks: ["causality", "evidence", "control"],
  })

  it("returns topN items", () => {
    const candidates = [
      item({ id: "a", embedding: [1, 0], vsa: [1, 0], hslr: [1, 0] }),
      item({ id: "b", embedding: [0.9, 0.1], vsa: [0, 1], hslr: [1, 0] }),
      item({ id: "c", embedding: [0.8, 0.2], vsa: [0, 1], hslr: [0, 1] }),
    ]

    const result = rerankHybrid(query, candidates, 2)
    expect(result.items).toHaveLength(2)
    expect(result.diagnostics).toHaveLength(2)
  })

  it("is deterministic for same input", () => {
    const candidates = [
      item({ id: "a", embedding: [1, 0], vsa: [0, 1], hslr: [1, 0] }),
      item({ id: "b", embedding: [0.8, 0.2], vsa: [1, 0], hslr: [1, 0] }),
      item({ id: "c", embedding: [0.7, 0.3], vsa: [1, 0], hslr: [0, 1] }),
    ]

    const x = rerankHybrid(query, candidates, 3)
    const y = rerankHybrid(query, candidates, 3)
    expect(x.items.map((i) => i.id)).toEqual(y.items.map((i) => i.id))
  })

  it("strong VSA/H-SLR can outrank slightly stronger embedding", () => {
    const embedFavored = item({
      id: "embed_favored",
      embedding: [0.98, 0.2],
      vsa: [0, 1],
      hslr: [0, 1],
      landmarks: ["risk", "cost", "flow"],
    })

    const hybridFavored = item({
      id: "hybrid_favored",
      embedding: [0.9, 0.43],
      vsa: [1, 0],
      hslr: [1, 0],
      landmarks: ["causality", "evidence", "control"],
    })

    const result = rerankHybrid(query, [embedFavored, hybridFavored], 2)
    expect(result.items[0].id).toBe("hybrid_favored")
  })

  it("diversity reduces near-duplicate selection", () => {
    const dup1 = item({
      id: "dup1",
      embedding: [0.99, 0.01],
      vsa: [1, 0],
      hslr: [1, 0],
    })

    const dup2 = item({
      id: "dup2",
      embedding: [0.75, 0.25],
      vsa: [1, 0],
      hslr: [0.999, 0.001],
      landmarks: ["x", "y", "z"],
      entropy: 1,
    })

    const novel = item({
      id: "novel",
      embedding: [0.96, 0.04],
      vsa: [1, 0],
      hslr: [0.7, 0.714],
    })

    const result = rerankHybrid(query, [dup1, dup2, novel], 2)
    expect(result.items.map((x) => x.id)).toEqual(["dup1", "novel"])
  })

  it("populates diagnostics", () => {
    const candidates = [
      item({ id: "a", embedding: [1, 0], vsa: [1, 0], hslr: [1, 0] }),
      item({ id: "b", embedding: [0.9, 0.1], vsa: [1, 0], hslr: [0, 1] }),
    ]

    const result = rerankHybrid(query, candidates, 2)
    expect(result.diagnostics[0].memoryId).toBe(result.items[0].id)
    expect(result.diagnostics.every((d) => Number.isFinite(d.finalScore))).toBe(true)
  })
})
