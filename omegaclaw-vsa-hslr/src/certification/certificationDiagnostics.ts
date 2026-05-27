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
