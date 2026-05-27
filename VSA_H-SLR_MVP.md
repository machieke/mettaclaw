# OmegaClaw VSA + H-SLR MVP — Codex Implementation Instructions

## Purpose

Build a clean MVP retrieval augmentation module for OmegaClaw that combines:

1. **Embeddings** for local semantic similarity.
2. **VSA / HDC-style hypervectors** for symbolic and relational structure.
3. **H-SLR** — Hierarchical Sine Landmark Resonance — for landmark-anchored, multi-scale semantic routing.

The MVP must improve OmegaClaw recall before reasoning, without making VSA or H-SLR responsible for truth, certainty, or epistemic admissibility.

The intended pipeline is:

```text
query
  -> embedding retrieval top-K
  -> VSA structural encoding
  -> H-SLR harmonic projection
  -> hybrid reranking
  -> conductance diffusion
  -> PLN/NAL reasoning
  -> certification / quarantine
```

The first implementation should be a standalone TypeScript module that can later be integrated into OmegaClaw.

---

## Core Architectural Principle

Do **not** replace existing OmegaClaw reasoning.

This module only improves candidate selection before reasoning.

The responsibilities are:

| Layer | Responsibility |
|---|---|
| Embeddings | Local semantic proximity |
| VSA / HDC | Symbolic and relational structure |
| H-SLR | Landmark-anchored semantic routing |
| Conductance | Propagation control |
| PLN / NAL | Symbolic reasoning |
| Certification | Truth, admissibility, contradiction, quarantine |

Important rule:

```text
VSA and H-SLR may suggest relevance.
They must never imply truth.
Certification remains authoritative.
```

---

## MVP Success Criteria

The module is successful if, compared against embedding-only top-24 retrieval, it achieves at least one of:

```text
+15% useful premise hit rate
-20% duplicate recall rate
better structural analogy recall
same or lower certification rejection rate
same answer quality with fewer retrieved premises
lower diffusion branch entropy
```

The benchmark must include:

```text
10 direct recall queries
10 structural analogy queries
10 adversarial false analogy queries
```

---

## Required File Layout

Create the following structure:

```text
omegaclaw-vsa-hslr/
  package.json
  tsconfig.json
  README.md
  src/
    index.ts
    types.ts
    vectors/
      cosine.ts
      normalize.ts
      seededRandom.ts
      vsa.ts
      hslr.ts
    landmarks/
      defaultLandmarks.ts
    retrieval/
      rerank.ts
      omegaRecall.ts
    conductance/
      hslrConductance.ts
    certification/
      certificationDiagnostics.ts
    eval/
      benchmark.ts
      queryCases.ts
      metrics.ts
    __tests__/
      cosine.test.ts
      vsa.test.ts
      hslr.test.ts
      rerank.test.ts
      benchmark.test.ts
```

Use TypeScript. Keep the implementation dependency-light.

Recommended runtime:

```text
Node.js >= 20
TypeScript >= 5
Vitest for tests
```

---

## Package Setup

Create `package.json` with scripts:

```json
{
  "name": "omegaclaw-vsa-hslr",
  "version": "0.1.0",
  "type": "module",
  "private": true,
  "scripts": {
    "build": "tsc",
    "test": "vitest run",
    "bench": "tsx src/eval/benchmark.ts",
    "lint": "tsc --noEmit"
  },
  "dependencies": {},
  "devDependencies": {
    "@types/node": "latest",
    "tsx": "latest",
    "typescript": "latest",
    "vitest": "latest"
  }
}
```

Create `tsconfig.json`:

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "module": "ES2022",
    "moduleResolution": "Bundler",
    "strict": true,
    "declaration": true,
    "outDir": "dist",
    "rootDir": "src",
    "skipLibCheck": true
  },
  "include": ["src"]
}
```

---

## Type Definitions

Create `src/types.ts`.

```ts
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
```

---

# Part 1 — Vector Utilities

## `src/vectors/cosine.ts`

Implement cosine similarity.

Requirements:

- Accept `Float32Array`.
- Return `0` for invalid or zero-norm vectors.
- Throw on dimension mismatch.

```ts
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
```

---

## `src/vectors/normalize.ts`

```ts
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
```

---

## `src/vectors/seededRandom.ts`

Implement deterministic symbol vectors.

Requirements:

- Same string always produces same random stream.
- Do not use `Math.random()`.
- Use a simple deterministic hash + PRNG.

Suggested implementation:

```ts
export function hashStringToUint32(input: string): number {
  let h = 2166136261
  for (let i = 0; i < input.length; i++) {
    h ^= input.charCodeAt(i)
    h = Math.imul(h, 16777619)
  }
  return h >>> 0
}

export function mulberry32(seed: number): () => number {
  return function () {
    let t = (seed += 0x6d2b79f5)
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

export function seededRandom(seedText: string): () => number {
  return mulberry32(hashStringToUint32(seedText))
}
```

---

# Part 2 — Minimal VSA / HDC Layer

## Purpose

VSA captures symbolic and relational structure.

Example:

```text
doctor treats patient
```

Should encode role-filler bindings:

```text
SUBJECT * doctor
RELATION * treats
OBJECT * patient
```

This lets OmegaClaw compare structured claims, not just text similarity.

---

## `src/vectors/vsa.ts`

Implement bipolar hypervectors.

### Constants

```ts
export const DEFAULT_VSA_DIM = 4096
```

### Symbol Vector

```ts
import type { Atom, Vec } from "../types"
import { seededRandom } from "./seededRandom"

export function symbolVector(symbol: string, dim = DEFAULT_VSA_DIM): Vec {
  const rng = seededRandom(symbol)
  const out = new Float32Array(dim)
  for (let i = 0; i < dim; i++) out[i] = rng() > 0.5 ? 1 : -1
  return out
}
```

### Binding

Use element-wise multiplication.

```ts
export function bind(a: Vec, b: Vec): Vec {
  if (a.length !== b.length) throw new Error("bind dimension mismatch")
  const out = new Float32Array(a.length)
  for (let i = 0; i < a.length; i++) out[i] = a[i] * b[i]
  return out
}
```

### Bundling

Use sign-threshold superposition.

```ts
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
```

### Atom Encoding

```ts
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
```

### Memory Encoding

```ts
export function encodeMemoryVSA(atoms: Atom[], dim = DEFAULT_VSA_DIM): Vec {
  if (atoms.length === 0) return symbolVector("EMPTY_ATOMS", dim)
  return bundle(atoms.map((a) => encodeAtom(a, dim)), dim)
}
```

---

## VSA Tests

Create `src/__tests__/vsa.test.ts`.

Test:

1. `symbolVector("x")` is deterministic.
2. Different symbols are approximately orthogonal.
3. Same atom encodes to same vector.
4. Similar atom structure has higher cosine than unrelated atom structure.
5. Role changes should matter:

```text
A causes B
```

should not be identical to:

```text
B causes A
```

---

# Part 3 — H-SLR Projection Layer

## Purpose

H-SLR creates landmark-anchored, multi-scale semantic signatures.

Embeddings answer:

```text
What is locally similar?
```

H-SLR answers:

```text
Where does this memory sit relative to semantic landmarks?
```

---

## Projection Formula

For item embedding `x` and landmark embedding `L_i`:

```text
s_i(x) = cosine(x, L_i)
d_i(x) = 1 - s_i(x)
```

Then create harmonic features:

```text
sin(pi * w * d_i)
cos(pi * w * d_i)
```

Use frequencies:

```ts
[1, 2, 4, 8]
```

Each landmark contributes:

```text
4 frequencies × 2 sin/cos = 8 features
```

With 32 landmarks:

```text
32 × 8 = 256 H-SLR dimensions
```

---

## `src/vectors/hslr.ts`

```ts
import type { HSLRSignature, Landmark, Vec } from "../types"
import { cosine } from "./cosine"
import { l2Normalize } from "./normalize"

export const DEFAULT_HSLR_FREQUENCIES = [1, 2, 4, 8]

export function entropyFromScores(scores: number[]): number {
  const positives = scores.map((x) => Math.max(0, x))
  const sum = positives.reduce((a, b) => a + b, 0)
  if (sum <= 0) return 1

  let entropy = 0
  for (const x of positives) {
    const p = x / sum
    if (p > 0) entropy -= p * Math.log2(p)
  }

  const maxEntropy = Math.log2(positives.length || 1)
  return maxEntropy > 0 ? entropy / maxEntropy : 0
}

export function projectHSLR(
  embedding: Vec,
  landmarks: Landmark[],
  frequencies = DEFAULT_HSLR_FREQUENCIES
): HSLRSignature {
  const features: number[] = []
  const landmarkScores: Record<string, number> = {}

  const scored = landmarks.map((landmark) => {
    const sim = cosine(embedding, landmark.embedding)
    const d = 1 - sim
    landmarkScores[landmark.id] = sim

    for (const w of frequencies) {
      features.push(Math.sin(Math.PI * w * d) * landmark.weight)
      features.push(Math.cos(Math.PI * w * d) * landmark.weight)
    }

    return { id: landmark.id, sim }
  })

  const dominantLandmarks = [...scored]
    .sort((a, b) => b.sim - a.sim)
    .slice(0, 5)
    .map((x) => x.id)

  return {
    vector: l2Normalize(Float32Array.from(features)),
    dominantLandmarks,
    entropy: entropyFromScores(scored.map((x) => x.sim)),
    landmarkScores,
  }
}
```

---

## H-SLR Tests

Create `src/__tests__/hslr.test.ts`.

Test:

1. Projection vector has expected dimension.
2. Projection is deterministic.
3. Dominant landmarks are returned.
4. Entropy is between `0` and `1`.
5. Similar embeddings have higher H-SLR cosine than dissimilar embeddings.

---

# Part 4 — Default Landmarks

## `src/landmarks/defaultLandmarks.ts`

Create 32 default landmarks.

Because this MVP should run without an embedding provider, generate deterministic placeholder embeddings using symbol vectors or seeded pseudo-embeddings.

Later, these should be replaced with actual embedding-provider vectors.

For now:

```ts
import type { Landmark } from "../types"
import { symbolVector } from "../vectors/vsa"

export const DEFAULT_LANDMARK_DIM = 4096

export function defaultLandmarks(dim = DEFAULT_LANDMARK_DIM): Landmark[] {
  const specs: Array<Omit<Landmark, "embedding">> = [
    { id: "causality", label: "Causality", type: "relation", weight: 1 },
    { id: "evidence", label: "Evidence", type: "epistemic", weight: 1 },
    { id: "contradiction", label: "Contradiction", type: "epistemic", weight: 1 },
    { id: "agency", label: "Agency", type: "causal_role", weight: 1 },
    { id: "constraint", label: "Constraint", type: "causal_role", weight: 1 },
    { id: "resource", label: "Resource", type: "causal_role", weight: 1 },
    { id: "tool", label: "Tool", type: "causal_role", weight: 1 },
    { id: "goal", label: "Goal", type: "causal_role", weight: 1 },
    { id: "prediction", label: "Prediction", type: "epistemic", weight: 1 },
    { id: "uncertainty", label: "Uncertainty", type: "epistemic", weight: 1 },
    { id: "analogy", label: "Analogy", type: "relation", weight: 1 },
    { id: "temporal_order", label: "Temporal Order", type: "temporal", weight: 1 },
    { id: "feedback", label: "Feedback", type: "control", weight: 1 },
    { id: "control", label: "Control", type: "control", weight: 1 },
    { id: "memory", label: "Memory", type: "domain", weight: 1 },
    { id: "obligation", label: "Obligation", type: "domain", weight: 1 },
    { id: "attention", label: "Attention", type: "domain", weight: 1 },
    { id: "commitment", label: "Commitment", type: "domain", weight: 1 },
    { id: "diffusion", label: "Diffusion", type: "relation", weight: 1 },
    { id: "compression", label: "Compression", type: "relation", weight: 1 },
    { id: "abstraction", label: "Abstraction", type: "relation", weight: 1 },
    { id: "classification", label: "Classification", type: "relation", weight: 1 },
    { id: "identity", label: "Identity", type: "relation", weight: 1 },
    { id: "trust", label: "Trust", type: "epistemic", weight: 1 },
    { id: "risk", label: "Risk", type: "epistemic", weight: 1 },
    { id: "reward", label: "Reward", type: "economic", weight: 1 },
    { id: "cost", label: "Cost", type: "economic", weight: 1 },
    { id: "liquidity", label: "Liquidity", type: "economic", weight: 1 },
    { id: "flow", label: "Flow", type: "relation", weight: 1 },
    { id: "equilibrium", label: "Equilibrium", type: "relation", weight: 1 },
    { id: "failure", label: "Failure", type: "epistemic", weight: 1 },
    { id: "repair", label: "Repair", type: "control", weight: 1 }
  ]

  return specs.map((s) => ({
    ...s,
    embedding: symbolVector(`LANDMARK:${s.id}`, dim),
  }))
}
```

Important:

- This placeholder embedding strategy is only for tests and offline harnesses.
- In production, landmarks must use the same embedding model as memory items.

---

# Part 5 — Hybrid Reranking

## Reranking Formula

For query `q` and candidate memory `m`:

```text
Score(q,m)
=
α EmbeddingCosine(q,m)
+ β VSACosine(q,m)
+ γ HSLRCosine(q,m)
+ δ LandmarkOverlap(q,m)
- ε EntropyPenalty(m)
+ ζ DiversityBoost(m)
```

Default weights:

```ts
embedding: 0.45
vsa: 0.20
hslr: 0.20
landmarkOverlap: 0.05
entropyPenalty: 0.05
diversity: 0.05
```

---

## `src/retrieval/rerank.ts`

```ts
import type {
  MemoryItem,
  RerankResult,
  RerankWeights,
  RetrievalDiagnostics,
} from "../types"
import { cosine } from "../vectors/cosine"

export const DEFAULT_RERANK_WEIGHTS: RerankWeights = {
  embedding: 0.45,
  vsa: 0.2,
  hslr: 0.2,
  landmarkOverlap: 0.05,
  entropyPenalty: 0.05,
  diversity: 0.05,
}

export function overlapRatio(a: string[], b: string[]): number {
  if (a.length === 0 || b.length === 0) return 0
  const bs = new Set(b)
  let overlap = 0
  for (const x of a) if (bs.has(x)) overlap++
  return overlap / Math.min(a.length, b.length)
}

export function baseScore(
  query: MemoryItem,
  candidate: MemoryItem,
  weights = DEFAULT_RERANK_WEIGHTS
): Omit<RetrievalDiagnostics, "memoryId" | "finalScore" | "dominantLandmarks"> {
  const embeddingScore = cosine(query.embedding, candidate.embedding)
  const vsaScore = cosine(query.vsaVector, candidate.vsaVector)
  const hslrScore = cosine(query.hslrVector, candidate.hslrVector)
  const landmarkOverlap = overlapRatio(query.dominantLandmarks, candidate.dominantLandmarks)
  const entropyPenalty = candidate.entropy

  const baseScore =
    weights.embedding * embeddingScore +
    weights.vsa * vsaScore +
    weights.hslr * hslrScore +
    weights.landmarkOverlap * landmarkOverlap -
    weights.entropyPenalty * entropyPenalty

  return {
    embeddingScore,
    vsaScore,
    hslrScore,
    landmarkOverlap,
    entropyPenalty,
    baseScore,
  }
}

export function noveltyAgainstSelected(candidate: MemoryItem, selected: MemoryItem[]): number {
  if (selected.length === 0) return 1

  const maxSimilarity = Math.max(
    ...selected.map((s) => cosine(candidate.hslrVector, s.hslrVector))
  )

  return 1 - maxSimilarity
}

export function rerankHybrid(
  query: MemoryItem,
  candidates: MemoryItem[],
  topN = 24,
  weights = DEFAULT_RERANK_WEIGHTS
): RerankResult {
  const pool = candidates.map((candidate) => {
    const base = baseScore(query, candidate, weights)
    return { candidate, base }
  })

  const selected: MemoryItem[] = []
  const diagnostics: RetrievalDiagnostics[] = []

  while (selected.length < topN && pool.length > 0) {
    let bestIndex = 0
    let bestFinalScore = -Infinity
    let bestDiag: RetrievalDiagnostics | undefined

    for (let i = 0; i < pool.length; i++) {
      const { candidate, base } = pool[i]
      const diversityBoost = noveltyAgainstSelected(candidate, selected)
      const finalScore = base.baseScore + weights.diversity * diversityBoost

      if (finalScore > bestFinalScore) {
        bestIndex = i
        bestFinalScore = finalScore
        bestDiag = {
          memoryId: candidate.id,
          ...base,
          finalScore,
          dominantLandmarks: candidate.dominantLandmarks,
        }
      }
    }

    const chosen = pool[bestIndex]
    selected.push(chosen.candidate)
    if (bestDiag) diagnostics.push(bestDiag)
    pool.splice(bestIndex, 1)
  }

  return { items: selected, diagnostics }
}
```

---

## Reranking Tests

Create `src/__tests__/rerank.test.ts`.

Test:

1. Returns `topN` items.
2. Deterministic order for same input.
3. Candidate with stronger VSA/H-SLR can outrank candidate with slightly stronger embedding score.
4. Diversity penalty reduces near-duplicate selection.
5. Diagnostics are populated.

---

# Part 6 — Omega Recall Wrapper

## `src/retrieval/omegaRecall.ts`

Provide a generic wrapper that accepts an external vector DB.

```ts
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
  const vsaVector = encodeMemoryVSA(queryAtoms)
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
```

---

# Part 7 — Index-Time Helper

Add a helper for indexing memory items.

Create `src/index.ts` exports and a function:

```ts
import type { Atom, Landmark, MemoryItem, Vec } from "./types"
import { encodeMemoryVSA } from "./vectors/vsa"
import { projectHSLR } from "./vectors/hslr"

export function buildMemoryItem(input: {
  id: string
  text: string
  atoms: Atom[]
  embedding: Vec
  landmarks: Landmark[]
  metadata?: Record<string, unknown>
}): MemoryItem {
  const vsaVector = encodeMemoryVSA(input.atoms)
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
export * from "./vectors/vsa"
export * from "./vectors/hslr"
export * from "./landmarks/defaultLandmarks"
export * from "./retrieval/rerank"
export * from "./retrieval/omegaRecall"
```

---

# Part 8 — Conductance Hook

## Purpose

H-SLR may gently bias conductance diffusion.

It must not override symbolic contradiction gates or certification.

Formula:

```text
effectiveConductance(a,b)
=
baseConductance(a,b) × (1 + λ × cosine(HSLR(a), HSLR(b)))
```

Use:

```text
λ = 0.15
```

---

## `src/conductance/hslrConductance.ts`

```ts
import type { MemoryItem } from "../types"
import { cosine } from "../vectors/cosine"

export function hslrConductanceBoost(
  a: MemoryItem,
  b: MemoryItem,
  lambda = 0.15
): number {
  const sim = cosine(a.hslrVector, b.hslrVector)
  return 1 + lambda * sim
}

export function effectiveConductance(
  baseConductance: number,
  a: MemoryItem,
  b: MemoryItem,
  lambda = 0.15
): number {
  return baseConductance * hslrConductanceBoost(a, b, lambda)
}
```

Guardrail:

```text
If existing OmegaClaw contradiction or cert gates reject an edge, do not restore it using H-SLR.
```

---

# Part 9 — Certification Diagnostics Hook

## Purpose

Certification receives retrieval metadata only.

VSA/H-SLR signals may help allocate scrutiny, but they must never certify truth.

---

## `src/certification/certificationDiagnostics.ts`

```ts
import type { RetrievalDiagnostics } from "../types"

export type CertificationRetrievalContext = {
  claimId: string
  evidenceIds: string[]
  retrievalDiagnostics: RetrievalDiagnostics[]
  warnings: string[]
}

export function buildCertificationRetrievalContext(input: {
  claimId: string
  evidenceIds: string[]
  diagnostics: RetrievalDiagnostics[]
}): CertificationRetrievalContext {
  const warnings: string[] = []

  const highHslrLowEmbedding = input.diagnostics.filter(
    (d) => d.hslrScore > 0.75 && d.embeddingScore < 0.25
  )

  if (highHslrLowEmbedding.length > 0) {
    warnings.push(
      "Some candidates have high H-SLR resonance but low embedding similarity; inspect for false analogy."
    )
  }

  const highEntropy = input.diagnostics.filter((d) => d.entropyPenalty > 0.85)

  if (highEntropy.length > 0) {
    warnings.push(
      "Some candidates have high landmark entropy; inspect for diffuse or unfocused relevance."
    )
  }

  return {
    claimId: input.claimId,
    evidenceIds: input.evidenceIds,
    retrievalDiagnostics: input.diagnostics,
    warnings,
  }
}
```

---

# Part 10 — Benchmark Harness

## Goal

Compare:

```text
Baseline: embedding-only top 24
Treatment: embedding top 100 -> VSA + H-SLR rerank top 24
```

---

## Query Cases

Create `src/eval/queryCases.ts`.

Use a small in-memory dataset first.

Each case should include:

```ts
export type QueryCase = {
  id: string
  type: "direct" | "structural_analogy" | "adversarial_false_analogy"
  queryText: string
  queryAtoms: Atom[]
  relevantMemoryIds: string[]
  adversarialMemoryIds?: string[]
}
```

Include at least 30 cases:

```text
10 direct recall
10 structural analogy
10 adversarial false analogy
```

Example structural analogy query:

```text
How does liquidity moving through AMM pools resemble pressure gradients?
```

Relevant memory examples:

```text
fluid pressure gradients
resistance and conductance
liquidity pool slippage
arbitrage equalization
thermodynamic diffusion
```

Adversarial false analogy query:

```text
Does high semantic resonance prove a claim is true?
```

Expected answer:

```text
No. Resonance only suggests retrieval relevance. Certification decides admissibility.
```

---

## Metrics

Create `src/eval/metrics.ts`.

Required metrics:

```ts
export type BenchmarkMetrics = {
  usefulPremiseHitRate: number
  duplicateRecallRate: number
  falseAnalogyRate: number
  averagePairwiseHslrSimilarity: number
  averagePairwiseEmbeddingSimilarity: number
  meanReciprocalRank: number
}
```

Implement:

1. Useful premise hit rate.
2. False analogy rate.
3. Duplicate recall rate.
4. Average pairwise similarity.
5. MRR.

---

## Benchmark Runner

Create `src/eval/benchmark.ts`.

Behavior:

1. Build sample memory corpus.
2. Build embeddings using deterministic pseudo-embeddings for local testing.
3. Build VSA + H-SLR memory items.
4. For every query case:
   - run embedding-only baseline
   - run hybrid reranker
   - collect metrics
5. Print a comparison table.

The output should be human-readable:

```text
OmegaClaw VSA + H-SLR Benchmark
--------------------------------
Cases: 30

Baseline embedding-only:
  Useful premise hit rate: ...
  Duplicate recall rate: ...
  False analogy rate: ...

Hybrid VSA + H-SLR:
  Useful premise hit rate: ...
  Duplicate recall rate: ...
  False analogy rate: ...

Verdict:
  PASS / FAIL
```

---

# Part 11 — Deterministic Pseudo-Embedder for Tests

For unit tests and benchmark only, implement a pseudo-embedder.

It can use token-level seeded symbol vectors and bundle them.

```ts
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
```

Important:

```text
This is not a real semantic embedding model.
It is only for deterministic tests.
Production integration must use OmegaClaw’s actual embedding provider.
```

---

# Part 12 — README Requirements

Create a README explaining:

1. What the module does.
2. What it does not do.
3. The difference between embeddings, VSA, and H-SLR.
4. How to run tests.
5. How to run the benchmark.
6. How to integrate with OmegaClaw.
7. Certification guardrails.

Include this statement prominently:

```text
H-SLR is a retrieval and routing prior, not an epistemic authority.
VSA captures structural similarity, not truth.
Certification remains responsible for admissibility.
```

---

# Part 13 — Integration Notes for OmegaClaw

## Index-Time

When a memory is written:

```text
1. Generate embedding.
2. Extract or receive atoms.
3. Encode VSA vector from atoms.
4. Project H-SLR vector from embedding and landmarks.
5. Store embedding + VSA + H-SLR + dominant landmarks.
```

## Query-Time

```text
1. Embed query.
2. Extract query atoms if available.
3. Encode query VSA.
4. Project query H-SLR.
5. Retrieve top 100 by embedding.
6. Rerank top 100 using hybrid score.
7. Select top 16–24.
8. Pass selected items to conductance diffusion.
9. Pass retrieval diagnostics to certification.
```

## Conductance-Time

```text
Use H-SLR as a weak multiplicative conductance prior.
Do not allow H-SLR to override contradiction gates.
```

## Certification-Time

```text
Use VSA/H-SLR diagnostics to allocate scrutiny.
Do not use them as evidence of truth.
```

---

# Part 14 — Common Failure Modes and Required Guardrails

## Failure Mode 1 — False Analogy

High H-SLR resonance may retrieve structurally evocative but false analogies.

Guardrail:

```text
High H-SLR + low embedding similarity should trigger a warning.
Certification must inspect the candidate.
```

## Failure Mode 2 — Landmark Aliasing

Periodic sine/cosine projections can alias unrelated items.

Guardrails:

```text
Use multiple frequencies.
Use both sine and cosine.
Keep embeddings in the score.
Keep VSA in the score.
Use certification post-filtering.
```

## Failure Mode 3 — Bad Landmarks

Poor landmark selection degrades H-SLR.

Guardrails:

```text
Version landmarks.
Track landmark contribution.
Log dominant landmarks.
Evaluate by query class.
```

## Failure Mode 4 — VSA Role Confusion

Incorrect atom extraction creates misleading structural similarity.

Guardrails:

```text
Allow empty atoms.
Do not over-weight VSA initially.
Track VSA score separately.
Use VSA as a soft signal only.
```

## Failure Mode 5 — Certification Contamination

Retrieval confidence may be mistaken for truth confidence.

Guardrail:

```text
Never map VSA/H-SLR scores into truth, confidence, or admissibility directly.
```

---

# Part 15 — Initial Weights

Use these initial weights:

```ts
export const DEFAULT_RERANK_WEIGHTS = {
  embedding: 0.45,
  vsa: 0.20,
  hslr: 0.20,
  landmarkOverlap: 0.05,
  entropyPenalty: 0.05,
  diversity: 0.05,
}
```

Tuning guidance:

```text
If false analogies increase:
  reduce hslr from 0.20 to 0.10
  increase embedding from 0.45 to 0.55

If structural analogy recall is weak:
  increase hslr to 0.25
  increase vsa to 0.25

If retrieved results are repetitive:
  increase diversity from 0.05 to 0.10

If atom extraction is noisy:
  reduce vsa to 0.10
```

---

# Part 16 — What Not To Build Yet

Do not build yet:

```text
full symbolic parser
real MeTTa integration
full NAL/PLN inference
automatic landmark learning
complex graph DB integration
GPU vector search
adaptive certification thresholds
H-SLR as truth estimator
```

Keep the MVP small and testable.

---

# Part 17 — Expected Final Deliverables

Codex should produce:

```text
1. Complete TypeScript source tree.
2. Passing unit tests.
3. Runnable benchmark.
4. README with integration notes.
5. Clear exported API.
6. No hidden external services.
7. No network calls.
8. Deterministic test behavior.
```

The final command sequence should work:

```bash
npm install
npm run build
npm test
npm run bench
```

---

# Part 18 — Final API Target

The package should expose:

```ts
import {
  buildMemoryItem,
  omegaRecall,
  rerankHybrid,
  encodeMemoryVSA,
  projectHSLR,
  defaultLandmarks,
  hslrConductanceBoost,
  buildCertificationRetrievalContext,
} from "./src"
```

Minimal usage:

```ts
const landmarks = defaultLandmarks()

const memory = buildMemoryItem({
  id: "m1",
  text: "Liquidity moves through AMM pools under arbitrage pressure.",
  atoms: [
    {
      subject: "liquidity",
      relation: "moves_through",
      object: "amm_pools",
      qualifiers: ["arbitrage_pressure"],
    },
  ],
  embedding,
  landmarks,
})

const result = await omegaRecall(
  "How is liquidity flow similar to pressure gradients?",
  [
    {
      subject: "liquidity_flow",
      relation: "analogous_to",
      object: "pressure_gradient",
    },
  ],
  vectorDb,
  embedder,
  landmarks,
  { topK: 100, topN: 24 }
)
```

---

# Final Design Summary

The MVP should create three separable retrieval signals:

```text
Embedding signal:
  local semantic similarity

VSA signal:
  symbolic / role / relation similarity

H-SLR signal:
  landmark-anchored multi-scale resonance
```

The hybrid reranker should improve OmegaClaw by producing:

```text
better candidate premises
less duplicate recall
more useful structural analogies
cleaner diffusion input
better diagnostics for certification
```

without allowing retrieval scores to become truth scores.

