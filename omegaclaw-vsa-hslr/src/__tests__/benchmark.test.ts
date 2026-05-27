import { describe, expect, it } from "vitest"
import { runBenchmark } from "../eval/benchmark"

describe("benchmark", () => {
  it("runs with at least 30 cases and returns valid metrics", async () => {
    const report = await runBenchmark()

    expect(report.caseCount).toBeGreaterThanOrEqual(30)

    expect(report.baseline.usefulPremiseHitRate).toBeGreaterThanOrEqual(0)
    expect(report.baseline.usefulPremiseHitRate).toBeLessThanOrEqual(1)
    expect(report.hybrid.usefulPremiseHitRate).toBeGreaterThanOrEqual(0)
    expect(report.hybrid.usefulPremiseHitRate).toBeLessThanOrEqual(1)

    expect(report.baseline.duplicateRecallRate).toBeGreaterThanOrEqual(0)
    expect(report.baseline.duplicateRecallRate).toBeLessThanOrEqual(1)
    expect(report.hybrid.duplicateRecallRate).toBeGreaterThanOrEqual(0)
    expect(report.hybrid.duplicateRecallRate).toBeLessThanOrEqual(1)

    expect(report.baseline.falseAnalogyRate).toBeGreaterThanOrEqual(0)
    expect(report.baseline.falseAnalogyRate).toBeLessThanOrEqual(1)
    expect(report.hybrid.falseAnalogyRate).toBeGreaterThanOrEqual(0)
    expect(report.hybrid.falseAnalogyRate).toBeLessThanOrEqual(1)

    expect(report.baseline.meanReciprocalRank).toBeGreaterThanOrEqual(0)
    expect(report.baseline.meanReciprocalRank).toBeLessThanOrEqual(1)
    expect(report.hybrid.meanReciprocalRank).toBeGreaterThanOrEqual(0)
    expect(report.hybrid.meanReciprocalRank).toBeLessThanOrEqual(1)
  })

  it("is deterministic", async () => {
    const a = await runBenchmark()
    const b = await runBenchmark()

    expect(a.verdict).toEqual(b.verdict)
    expect(a.baseline).toEqual(b.baseline)
    expect(a.hybrid).toEqual(b.hybrid)
  })
})
