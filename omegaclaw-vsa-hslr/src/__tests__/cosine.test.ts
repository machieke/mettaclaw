import { describe, expect, it } from "vitest"
import { cosine } from "../vectors/cosine"

describe("cosine", () => {
  it("computes cosine similarity", () => {
    const a = Float32Array.from([1, 2, 3])
    const b = Float32Array.from([1, 2, 3])
    expect(cosine(a, b)).toBeCloseTo(1, 6)
  })

  it("returns 0 when one vector has zero norm", () => {
    const a = Float32Array.from([0, 0, 0])
    const b = Float32Array.from([1, 2, 3])
    expect(cosine(a, b)).toBe(0)
  })

  it("throws on dimension mismatch", () => {
    const a = Float32Array.from([1, 2])
    const b = Float32Array.from([1, 2, 3])
    expect(() => cosine(a, b)).toThrow(/dimension mismatch/i)
  })
})
