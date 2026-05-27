import { describe, expect, it } from "vitest"
import { cosine } from "../vectors/cosine"
import { encodeAtom, symbolVector } from "../vectors/vsa"

describe("vsa", () => {
  it("symbol vectors are deterministic", () => {
    const a = symbolVector("x")
    const b = symbolVector("x")
    expect(Array.from(a)).toEqual(Array.from(b))
  })

  it("different symbols are approximately orthogonal", () => {
    const a = symbolVector("alpha")
    const b = symbolVector("beta")
    expect(Math.abs(cosine(a, b))).toBeLessThan(0.1)
  })

  it("same atom encodes deterministically", () => {
    const atom = {
      subject: "doctor",
      relation: "treats",
      object: "patient",
      qualifiers: ["urgent"],
    }
    const x = encodeAtom(atom)
    const y = encodeAtom(atom)
    expect(Array.from(x)).toEqual(Array.from(y))
  })

  it("similar structure has higher cosine than unrelated", () => {
    const a = encodeAtom({ subject: "doctor", relation: "treats", object: "patient" })
    const b = encodeAtom({ subject: "nurse", relation: "treats", object: "patient" })
    const c = encodeAtom({ subject: "volcano", relation: "erupts", object: "ash" })

    expect(cosine(a, b)).toBeGreaterThan(cosine(a, c))
  })

  it("role changes matter", () => {
    const ab = encodeAtom({ subject: "A", relation: "causes", object: "B" })
    const ba = encodeAtom({ subject: "B", relation: "causes", object: "A" })

    expect(Array.from(ab)).not.toEqual(Array.from(ba))
    expect(cosine(ab, ba)).toBeLessThan(0.95)
  })
})
