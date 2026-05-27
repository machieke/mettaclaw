import type { Vec } from "../types"

export function cosine(a: Vec, b: Vec): number {
  if (a.length !== b.length) {
    throw new Error(`cosine dimension mismatch: ${a.length} != ${b.length}`)
  }

  let dot = 0
  let na = 0
  let nb = 0

  for (let i = 0; i < a.length; i++) {
    dot += a[i] * b[i]
    na += a[i] * a[i]
    nb += b[i] * b[i]
  }

  if (na <= 0 || nb <= 0) return 0
  return dot / (Math.sqrt(na) * Math.sqrt(nb))
}
