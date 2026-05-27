import type { Vec } from "../types"

export function l2Normalize(v: Vec): Vec {
  let norm = 0
  for (let i = 0; i < v.length; i++) norm += v[i] * v[i]
  norm = Math.sqrt(norm)

  if (norm <= 0) return new Float32Array(v)

  const out = new Float32Array(v.length)
  for (let i = 0; i < v.length; i++) out[i] = v[i] / norm
  return out
}
