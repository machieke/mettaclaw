import type { Atom, Landmark, MemoryItem, Vec } from "./types"
import { projectHSLR } from "./vectors/hslr"
import { encodeMemoryVSA } from "./vectors/vsa"

export function buildMemoryItem(input: {
  id: string
  text: string
  atoms: Atom[]
  embedding: Vec
  landmarks: Landmark[]
  metadata?: Record<string, unknown>
}): MemoryItem {
  const vsaVector = encodeMemoryVSA(input.atoms, input.embedding.length)
  const hslr = projectHSLR(input.embedding, input.landmarks)

  return {
    id: input.id,
    text: input.text,
    atoms: input.atoms,
    embedding: input.embedding,
    vsaVector,
    hslrVector: hslr.vector,
    dominantLandmarks: hslr.dominantLandmarks,
    entropy: hslr.entropy,
    metadata: {
      ...input.metadata,
      landmarkScores: hslr.landmarkScores,
    },
  }
}

export * from "./types"
export * from "./vectors/cosine"
export * from "./vectors/normalize"
export * from "./vectors/seededRandom"
export * from "./vectors/vsa"
export * from "./vectors/hslr"
export * from "./landmarks/defaultLandmarks"
export * from "./retrieval/rerank"
export * from "./retrieval/omegaRecall"
export * from "./conductance/hslrConductance"
export * from "./certification/certificationDiagnostics"
export * from "./eval/pseudoEmbed"
export * from "./eval/queryCases"
export * from "./eval/metrics"
export * from "./eval/benchmark"
