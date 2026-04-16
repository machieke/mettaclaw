# USDC Yield Migration MVP Report

Generated: 2026-04-13 05:54:37 UTC

## Go/No-Go

- Ready: `true`
- Allow rate: `0.200`
- Emit count: `1`

### Readiness Checks

- all_traces_valid: **PASS**
- has_emit_path: **PASS**
- no_failures: **PASS**
- no_unknown_decision_codes: **PASS**

## Replay Summary

- Fixtures total: `5`
- Fixtures executed: `5`
- Fixtures failed: `0`
- Average edge (7d bps): `11.028`

### Decision Counts

| Decision Code | Count |
|---|---:|
| `DENY_BELIEF_CONFIDENCE_TOO_LOW` | 1 |
| `DENY_POLICY_BRIDGE_RISK` | 1 |
| `DENY_POLICY_NOTIONAL_LIMIT` | 1 |
| `EMIT_INTENT_APPROVED` | 1 |
| `REQUIRE_MANUAL_APPROVAL` | 1 |

## Notes

- This report is generated from fixture replay, not live trading.
- Use alongside operator runbook and policy review before deployment.
