# Live API Fact Sourcing Implementation Plan

## 1) Objective

Move the USDC MVP from fixture-only fact input to reliable live API ingestion while preserving:

- canonical `Fact` schema compatibility
- deterministic policy gating
- explicit provenance and confidence scoring
- safe fallback behavior when live sources degrade

## 2) Current State

Current pipeline is fixture-driven:

- payloads in `fixtures/defi_usdc_mvp/*.json`
- normalized through `src/defi_usdc_mvp/facts.py`
- adapter boundary exists in `src/defi_usdc_mvp/data_adapters.py`

This plan implements real connectors behind that adapter boundary.

## 3) Target Fact Families and Live Source Classes

## 3.1 APY and Yield

Target facts:

- `apy(protocol, "USDC", chain, value)`

Source classes:

- yield aggregators (primary)
- protocol-native endpoints/subgraphs (secondary verification)

## 3.2 Gas and Execution Cost

Target facts:

- `gas_cost_usd_estimate(chain, value)`

Source classes:

- chain RPC gas endpoints (`eth_feeHistory`, priority fee estimation)
- optional external gas estimators as backup

## 3.3 Quote, Slippage, Liquidity

Target facts:

- `slippage_bps_estimate(route_id, value)`
- `pool_liquidity_usd(route_id, value)`

Source classes:

- DEX aggregator quotes
- DEX native pool state/quoter endpoints

## 3.4 Risk, Staleness, Trust, MEV, Bridge

Target facts:

- `protocol_safety_score(protocol, value)`
- `exit_feasible_score(position, value)`
- `protocol_data_stale(source, value)`
- `router_output_trusted(session, value)`
- `mev_risk_high(route, value)`
- `bridge_risk_score(route, value)`

Source classes:

- risk scoring service + internal heuristics
- local quote-vs-simulation consistency checks
- freshness monitors
- bridge status/health APIs + local failure-rate telemetry

## 4) Adapter Architecture

Implement one adapter per source class:

```text
src/defi_usdc_mvp/adapters/
  apy_adapter.py
  gas_adapter.py
  quote_adapter.py
  risk_adapter.py
  bridge_adapter.py
  health_adapter.py
```

Common contract:

- `fetch(context) -> observation payload`
- `normalize(observation, context) -> List[fact_dict]`
- `health() -> {ok, latency_ms, error_rate}`

Adapter orchestrator:

- fan-out fetch with timeout budget
- source-level retries + circuit breaker
- merge to canonical payload via `data_adapters.build_payload(...)`

## 5) Mapping and Confidence Model

Every live observation must map to canonical facts:

```json
{
  "fact_id": "...",
  "statement": {"predicate": "...", "args": [...]},
  "frequency": 0.0-1.0,
  "confidence": 0.0-1.0,
  "weight": 0.0-1.0,
  "source": "source-name",
  "asof_unix_s": 0,
  "ttl_s": 0
}
```

Confidence derivation baseline:

- `confidence = source_reliability * freshness_factor * consistency_factor`

Where:

- `source_reliability`: static score per provider
- `freshness_factor`: decays with age against TTL
- `consistency_factor`: cross-source agreement or quote/simulation agreement

## 6) Reliability and Safety Controls

Mandatory controls:

- per-adapter timeout + retry budget
- circuit breaker on repeated failures
- stale-source detection feeding `protocol_data_stale`
- provenance retention (`source`, timestamp, support ids)
- fallback mode: if critical adapters fail, emit deny path rather than relaxed execution

## 7) Incremental Delivery Phases

### Phase A: Contracts and Scaffolding

Deliverables:

- adapter base contract
- shared HTTP utility with retries/timeouts
- config schema for API keys/endpoints/rate limits

Exit criteria:

- mocked adapters can produce valid canonical payloads

### Phase B: Core Execution Inputs (APY/Gas/Quote)

Deliverables:

- live APY adapter
- live gas adapter
- live quote/liquidity adapter

Exit criteria:

- end-to-end live dry-run emits valid facts for these families

### Phase C: Risk and Adversarial Inputs

Deliverables:

- risk adapter
- bridge adapter
- trust/MEV heuristics adapter

Exit criteria:

- bridge-risk and manual-approval paths can be triggered from live inputs

### Phase D: Hardening

Deliverables:

- circuit breakers + health monitoring
- source cross-checking
- fallback policy behavior tests

Exit criteria:

- replay and go/no-go pass under simulated partial-source failure

### Phase E: Canary Rollout

Deliverables:

- scheduled live snapshot job
- canary config (`max_notional_usd` low, strict manual approval)
- operational dashboard + runbook updates

Exit criteria:

- stable canary window with zero unsafe emits

## 8) Testing Strategy

Required test layers:

- unit tests per adapter normalizer
- contract tests validating canonical fact schema output
- integration tests with recorded API fixtures
- chaos tests for timeout, partial failure, stale data
- policy regression tests for deny paths under degraded data

## 9) Security and Secrets

Requirements:

- API keys only via environment/secret manager
- no secrets in fixture files or logs
- redact credentials in trace and error outputs

## 10) Immediate Backlog (First 10 Tasks)

1. Add adapter config schema and validation.
2. Add HTTP client utility with retry/timeout/circuit breaker.
3. Implement APY adapter + normalizer.
4. Implement gas adapter + normalizer.
5. Implement quote/liquidity adapter + normalizer.
6. Wire adapter orchestrator into pipeline.
7. Add live-vs-fixture mode switch.
8. Add risk adapter baseline.
9. Add bridge-risk adapter baseline.
10. Add integration tests with recorded responses.

## 11) Implementation Status (2026-04-13)

Completed in `experimental/DeFi_PLN`:

- live adapter schema validation: `validate_live_sources_payload(...)`
- adapter implementations: `apy`, `gas`, `quote`, `risk`, `bridge`
- HTTP utility extended with `file://` and `data:` JSON inputs for deterministic recorded-response testing
- live source orchestrator with:
  - per-source health output
  - retry/timeout usage at adapter level
  - circuit-breaker state (`circuit_breaker_failures`, `circuit_breaker_cooldown_s`)
  - fallback adversarial facts on critical-source failure
  - environment variable expansion in live config (`env:VAR` and `${VAR}`) for secret-safe endpoint/header configuration
- live pipeline entrypoint:
  - `run_dry_run_from_live_context(...)`
  - CLI: `scripts/defi_usdc_mvp_live_snapshot.py`
- recorded response fixtures:
  - `fixtures/defi_usdc_mvp/live_api/*.json`
  - `fixtures/defi_usdc_mvp/live_sources_config.example.json`
  - `fixtures/defi_usdc_mvp/live_context.json`
- real-provider canary wiring:
  - APY provider mode `defillama_yields` in `APYAdapter`
  - canary live config: `fixtures/defi_usdc_mvp/live_sources_config.canary_real_apy.json`
  - canary context: `fixtures/defi_usdc_mvp/live_context_canary.json`
- dynamic risk-source wiring:
  - `RiskAdapter` composite live provider mode (`composite_live`)
  - connectors: DefiLlama protocol metadata, L2BEAT scaling summary, Circle status page
  - risk scoring module for `protocol_safety_score`, `exit_feasible_score`, `protocol_data_stale`, `router_output_trusted`, `mev_risk_high`, and `execution_should_require_approval`
  - canary config: `fixtures/defi_usdc_mvp/live_sources_config.canary_real_apy_risk.json`
- tests:
  - adapter unit tests (`test_live_adapters.py`)
  - orchestration + live decision tests (`test_live_pipeline.py`)

Current quality gate:

- all USDC MVP tests passing (fixture path + live adapter path)
- live emit path verified from recorded source payloads
- critical-source failure verified to trigger deny/manual-safe behavior with traceable reasons
