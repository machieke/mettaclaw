export type Vec = Float32Array

export type Atom = {
  subject?: string
  relation?: string
  object?: string
  qualifiers?: string[]
}

export type LandmarkType =
  | "domain"
  | "relation"
  | "causal_role"
  | "epistemic"
  | "temporal"
  | "control"
  | "economic"

export type Landmark = {
  id: string
  label: string
  description?: string
  type: LandmarkType
  embedding: Vec
  weight: number
}

export type HSLRSignature = {
  vector: Vec
  dominantLandmarks: string[]
  entropy: number
  landmarkScores: Record<string, number>
}

export type MemoryItem = {
  id: string
  text: string
  atoms: Atom[]
  embedding: Vec
  vsaVector: Vec
  hslrVector: Vec
  dominantLandmarks: string[]
  entropy: number
  metadata?: Record<string, unknown>
}

export type QueryItem = MemoryItem & {
  id: "query"
}

export type RerankWeights = {
  embedding: number
  vsa: number
  hslr: number
  landmarkOverlap: number
  entropyPenalty: number
  diversity: number
}

export type RetrievalDiagnostics = {
  memoryId: string
  embeddingScore: number
  vsaScore: number
  hslrScore: number
  landmarkOverlap: number
  entropyPenalty: number
  baseScore: number
  finalScore: number
  dominantLandmarks: string[]
}

export type RerankResult = {
  items: MemoryItem[]
  diagnostics: RetrievalDiagnostics[]
}
