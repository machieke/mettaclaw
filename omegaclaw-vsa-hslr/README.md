# OmegaClaw VSA + H-SLR MVP

A standalone TypeScript retrieval augmentation module for OmegaClaw.

It combines three retrieval signals:

- Embeddings for local semantic proximity.
- VSA/HDC hypervectors for symbolic and relational structure.
- H-SLR (Hierarchical Sine Landmark Resonance) for landmark-anchored multi-scale routing.

## Guardrail Statement

**H-SLR is a retrieval and routing prior, not an epistemic authority.**  
**VSA captures structural similarity, not truth.**  
**Certification remains responsible for admissibility.**

## What This Module Does

- Builds deterministic VSA vectors from atomized relations.
- Projects embeddings into H-SLR landmark resonance signatures.
- Reranks embedding-retrieved candidates with a hybrid score.
- Adds a weak H-SLR conductance prior hook.
- Produces retrieval diagnostics for certification scrutiny.
- Includes an offline deterministic benchmark harness.

## What This Module Does Not Do

- It does not certify truth.
- It does not replace contradiction gates.
- It does not run full PLN/NAL reasoning.
- It does not include a production embedding provider.
- It does not learn landmarks automatically.

## Embeddings vs VSA vs H-SLR

- Embeddings answer: what is locally similar in text semantics.
- VSA answers: what is structurally similar in role/relation form.
- H-SLR answers: where a memory sits relative to semantic landmarks.

## Install

```bash
npm install
```

## Build

```bash
npm run build
```

## Test

```bash
npm test
```

## Benchmark

```bash
npm run bench
```

The benchmark compares:

- Baseline: embedding-only top 24
- Treatment: embedding top 100, then hybrid VSA + H-SLR rerank to top 24

## Integration With OmegaClaw

### Index-Time

1. Generate embedding.
2. Extract/receive atoms.
3. Encode VSA vector from atoms.
4. Project H-SLR vector from embedding + landmarks.
5. Store embedding + VSA + H-SLR + dominant landmarks.

### Query-Time

1. Embed query.
2. Extract query atoms if available.
3. Encode query VSA.
4. Project query H-SLR.
5. Retrieve top 100 by embedding.
6. Rerank with hybrid score.
7. Select top 16 to 24 for downstream reasoning.
8. Pass diagnostics to certification.

### Conductance-Time

Use H-SLR only as a weak multiplicative prior:

`effective = base * (1 + lambda * cosine(hslrA, hslrB))`

Do not allow this to restore edges rejected by contradiction/certification logic.

### Certification-Time

Use retrieval diagnostics to allocate scrutiny, for example:

- High H-SLR with low embedding similarity.
- High landmark entropy.

Do not map retrieval scores directly into truth or admissibility.

## API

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

## Deterministic Offline Mode

The benchmark/test harness uses `pseudoEmbed` for deterministic local evaluation.

This is not a production semantic model. Production integration should use OmegaClaw's real embedding provider for both memory and landmark embeddings.
