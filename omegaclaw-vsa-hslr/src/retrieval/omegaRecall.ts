import type { Atom, Landmark, MemoryItem, QueryItem, Vec } from "../types"
import { encodeMemoryVSA } from "../vectors/vsa"
import { projectHSLR } from "../vectors/hslr"
import { rerankHybrid } from "./rerank"

export type VectorDb = {
  search: (embedding: Vec, topK: number) => Promise<MemoryItem[]>
}

export type Embedder = {
  embed: (text: string) => Promise<Vec>
}

export async function buildQueryItem(
  queryText: string,
  queryAtoms: Atom[],
  embedder: Embedder,
  landmarks: Landmark[]
): Promise<QueryItem> {
  const embedding = await embedder.embed(queryText)
  const vsaVector = encodeMemoryVSA(queryAtoms, embedding.length)
  const hslr = projectHSLR(embedding, landmarks)

  return {
    id: "query",
    text: queryText,
    atoms: queryAtoms,
    embedding,
    vsaVector,
    hslrVector: hslr.vector,
    dominantLandmarks: hslr.dominantLandmarks,
    entropy: hslr.entropy,
    metadata: { landmarkScores: hslr.landmarkScores },
  }
}

export async function omegaRecall(
  queryText: string,
  queryAtoms: Atom[],
  vectorDb: VectorDb,
  embedder: Embedder,
  landmarks: Landmark[],
  options?: { topK?: number; topN?: number }
) {
  const topK = options?.topK ?? 100
  const topN = options?.topN ?? 24

  const query = await buildQueryItem(queryText, queryAtoms, embedder, landmarks)
  const candidates = await vectorDb.search(query.embedding, topK)
  return rerankHybrid(query, candidates, topN)
}
