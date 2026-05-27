import type { Atom, Vec } from "../types"
import { seededRandom } from "./seededRandom"

export const DEFAULT_VSA_DIM = 4096

export function symbolVector(symbol: string, dim = DEFAULT_VSA_DIM): Vec {
  const rng = seededRandom(symbol)
  const out = new Float32Array(dim)
  for (let i = 0; i < dim; i++) out[i] = rng() > 0.5 ? 1 : -1
  return out
}

export function bind(a: Vec, b: Vec): Vec {
  if (a.length !== b.length) throw new Error("bind dimension mismatch")
  const out = new Float32Array(a.length)
  for (let i = 0; i < a.length; i++) out[i] = a[i] * b[i]
  return out
}

export function bundle(vectors: Vec[], dim = DEFAULT_VSA_DIM): Vec {
  if (vectors.length === 0) return symbolVector("EMPTY_BUNDLE", dim)

  const out = new Float32Array(vectors[0].length)

  for (const v of vectors) {
    if (v.length !== out.length) throw new Error("bundle dimension mismatch")
    for (let i = 0; i < v.length; i++) out[i] += v[i]
  }

  for (let i = 0; i < out.length; i++) out[i] = out[i] >= 0 ? 1 : -1
  return out
}

export function encodeAtom(atom: Atom, dim = DEFAULT_VSA_DIM): Vec {
  const parts: Vec[] = []

  if (atom.subject) {
    parts.push(bind(symbolVector("ROLE:SUBJECT", dim), symbolVector(atom.subject, dim)))
  }

  if (atom.relation) {
    parts.push(bind(symbolVector("ROLE:RELATION", dim), symbolVector(atom.relation, dim)))
  }

  if (atom.object) {
    parts.push(bind(symbolVector("ROLE:OBJECT", dim), symbolVector(atom.object, dim)))
  }

  for (const q of atom.qualifiers ?? []) {
    parts.push(bind(symbolVector("ROLE:QUALIFIER", dim), symbolVector(q, dim)))
  }

  return bundle(parts, dim)
}

export function encodeMemoryVSA(atoms: Atom[], dim = DEFAULT_VSA_DIM): Vec {
  if (atoms.length === 0) return symbolVector("EMPTY_ATOMS", dim)
  return bundle(atoms.map((a) => encodeAtom(a, dim)), dim)
}
