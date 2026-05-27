import type { Vec } from "../types"
import { bundle, symbolVector } from "../vectors/vsa"

export function pseudoEmbed(text: string, dim = 4096): Vec {
  const tokens = text
    .toLowerCase()
    .replace(/[^a-z0-9_\s-]/g, " ")
    .split(/\s+/)
    .filter(Boolean)

  if (tokens.length === 0) return symbolVector("EMPTY_TEXT", dim)
  return bundle(tokens.map((t) => symbolVector(`TOKEN:${t}`, dim)), dim)
}
