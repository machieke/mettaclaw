# USDC Yield Migration MVP Implementation Plan (Detailed PLN)

## 1) Goal

Build an MVP that can safely migrate USDC between approved DeFi yield venues by emitting bounded intents only when:

- belief-driven expected edge is positive with sufficient confidence
- policy constraints and risk gates are satisfied

Primary MVP objective:

- maximize risk-adjusted net yield for a single treasury USDC position
- with deterministic guardrails and explicit deny reasons

## 2) Scope and Non-Goals

In scope (MVP):

- one strategy family: USDC yield migration
- limited venue set on approved chains
- latent-state PLN reasoning (no tick-level market microstructure reasoning)
- policy-gated intent emission and one-step execution
- simulation and canary mode before live execution

Out of scope (MVP):

- fully autonomous multi-asset portfolio management
- cross-asset directional trading
- high-frequency/MEV execution optimization
- cross-chain state proofs beyond simple bridge health checks

## 3) Target MVP Strategy

At each decision epoch, the system evaluates:

1. Keep current USDC position
2. Migrate USDC from source venue to target venue
3. Defer migration (wait)

Candidate migration is accepted only if expected annualized net uplift and confidence exceed configured thresholds after accounting for:

- gas and slippage costs
- transfer/bridge risk penalties
- protocol/withdrawal risk
- liquidity and exit feasibility

## 4) System Architecture

### 4.1 Components

1. Data adapters:
   - protocol rates/APYs
   - pool liquidity and route quotes
   - gas estimators
   - protocol risk feeds and bridge status
2. Latent-state builder:
   - normalizes raw signals into latent belief atoms
3. PLN engine:
   - computes derived beliefs and confidence
   - revises beliefs as new evidence arrives
4. Policy engine:
   - evaluates hard constraints and thresholds
5. Intent generator:
   - creates bounded `ExecutableIntent` envelopes
6. Execution adapter:
   - simulates and then submits transactions
7. Audit log:
   - stores facts, beliefs, decisions, and execution outcomes

### 4.2 Decision Flow

1. Ingest and normalize facts.
2. Build/update latent beliefs.
3. Derive strategy beliefs (`RebalanceNow`, `WaitForBetterEntry`).
4. Generate candidate intents.
5. Evaluate `BeliefPermit` and `PolicyPermit`.
6. Emit `intent` or `deny`.
7. Simulate, then execute if allowed.
8. Record outcome and feed back into belief revision.

## 5) Detailed PLN Specification

### 5.1 Truth Representation

Use PLN-style truth values per statement:

- frequency `f` in `[0,1]`
- confidence `c` in `[0,1]`

Attach additional metadata:

- relevance weight `w`
- timestamp `t`
- ttl

Atomic evidence:

```lisp
(fact <id> <statement> <f> <c> <w> <source> <asof_unix_s> <ttl_s>)
```

Latent belief:

```lisp
(latent_belief <statement> <score_0_1> <support_fact_ids>)
```

### 5.2 Latent Belief Families (Required)

1. Protocol safety:
   - `Safe(protocol)`
   - `WithdrawalRisk(vault)`
   - `OracleIntegrity(feed)`
2. Market condition:
   - `StableSpreadLikely(assetA, assetB, chain)`
   - `LiquiditySufficient(pool, amount)`
   - `GasAcceptable(chain, actionClass)`
3. Position health:
   - `ExpectedNetYieldPositive(position, horizon)`
   - `ExitFeasible(position, size)`
   - `ImpermanentLossRiskHigh(position)` (if LP exposure exists)
4. Strategy desirability:
   - `RebalanceNow(position)`
   - `WaitForBetterEntry(route)`
   - `HarvestWorthIt(vault)`
5. Adversarial/failure:
   - `RouterOutputTrusted(session)`
   - `ProtocolDataStale(source)`
   - `MEVRiskHigh(route)`
   - `ExecutionShouldRequireApproval(action)`

### 5.3 Core PLN Rule Catalog for USDC Migration

Rule notation:

```text
premise_1, premise_2, ... => conclusion [strength, confidence]
```

### A) Net Yield Edge

```text
APY(target) > APY(source) by delta_min,
GasAcceptable(chain, "migrate"),
LiquiditySufficient(route, amount)
=> ExpectedNetYieldPositive(position, "7d")
```

### B) Rebalance Trigger

```text
ExpectedNetYieldPositive(position, "7d"),
Safe(target_protocol),
ExitFeasible(position, size),
NOT WaitForBetterEntry(route)
=> RebalanceNow(position)
```

### C) Defer Trigger

```text
MEVRiskHigh(route) OR VolatilityElevated(asset, "24h")
=> WaitForBetterEntry(route)
```

### D) Safety Downgrade

```text
ProtocolDataStale(source) OR OracleIntegrity(feed) low
=> Safe(protocol) reduced
```

### E) Approval Escalation

```text
ExecutionShouldRequireApproval(action) high
=> require_manual_approval(action)
```

### 5.4 Belief Revision and Decay

Evidence decay:

```text
c_eff = c * exp(-lambda * age_seconds)
```

Support/oppose aggregation:

```text
support = Σ(w_i * c_eff_i * f_i)
oppose  = Σ(w_j * c_eff_j * f_j)
score   = support / (support + oppose + eps)
```

Contradictory evidence handling:

- keep both supporting and opposing sets
- expose both totals and final score in trace
- deny emission when contradiction band is too wide

### 5.5 Permission Formulas

```text
BeliefPermit(intent) :=
  belief(RebalanceNow(position)) >= theta_rebalance
  AND
  belief(ExpectedNetYieldPositive(position, "7d")) >= theta_yield
  AND
  edge_7d_bps >= theta_edge_bps
```

```text
PolicyPermit(intent) :=
  all hard constraints pass
  AND thresholds pass
  AND adversarial overrides pass
```

```text
Emit(intent) iff BeliefPermit(intent) AND PolicyPermit(intent)
```

## 6) PolicyState for USDC Migration (MVP Defaults)

Hard constraints:

- allowed protocols: `aave-v3`, `compound-v3`, `morpho` (example allowlist)
- allowed chains: `base`, `ethereum`
- forbid action classes not in `migrate|hold|exit`
- require quote freshness `< 60s`

Thresholds:

- min belief confidence for `RebalanceNow`: `>= 0.72`
- min expected edge (net, 7d): `>= 20 bps`
- max notional per action: `<= 15,000 USDC`
- max slippage: `<= 30 bps`
- max gas/notional: `<= 40 bps`
- max bridge risk belief for bridged actions: `< 0.35`
- router trust minimum: `>= 0.65`

Approval gates:

- if `ExecutionShouldRequireApproval(action) >= 0.80`, require explicit approval

## 7) ExecutableIntent Envelope

Intent schema (minimum):

```lisp
(intent <id>
  (action "migrate-usdc-yield")
  (from_protocol <source>)
  (to_protocol <target>)
  (chain <chain>)
  (bounds
    (amount_usdc <min> <max>)
    (max_slippage_bps <v>)
    (max_gas_usd <v>))
  (valid_from <unix_s>)
  (valid_to <unix_s>)
  (preconditions <list>)
  (belief_trace_ref <id>)
  (policy_trace_ref <id>))
```

Execution contract:

- executor must reject intent if validity window expired
- executor must re-check bounded parameters at submission time
- executor must return structured success/failure with tx hash or error code

## 8) Build Plan (Phased)

### Phase 0: Scaffold and Fixtures (2-3 days)

Deliverables:

- repository modules for facts, beliefs, policy, intent, execution
- deterministic fixture loader for synthetic USDC scenarios

Exit criteria:

- one command runs full pipeline in dry-run mode

### Phase 1: Data and Latent Builder (4-6 days)

Deliverables:

- adapters for APY, gas, liquidity, risk, bridge status
- normalization into canonical `fact` atoms
- latent builder producing required belief families

Exit criteria:

- latent beliefs generated from fixtures and from at least one live data path

### Phase 2: PLN Inference Engine (5-7 days)

Deliverables:

- rule evaluation engine for catalog above
- confidence decay and belief revision
- trace output showing support/oppose evidence per conclusion

Exit criteria:

- unit tests validate rule outputs for nominal and adversarial scenarios

### Phase 3: Policy Engine and Permission Gate (3-4 days)

Deliverables:

- hard-constraint evaluator
- threshold evaluator
- adversarial override evaluator
- machine-readable deny reasons

Exit criteria:

- 100% of negative test cases return expected deny code

### Phase 4: Intent Generator + Simulator + Executor (5-7 days)

Deliverables:

- candidate intent generation for hold/migrate choices
- simulation mode with quote and cost checks
- execution adapter with bounded checks

Exit criteria:

- canary actions run in sandbox with full traces

### Phase 5: End-to-End Validation and Pilot (4-6 days)

Deliverables:

- backtest-like replay on historical snapshots
- canary policy with low notional cap
- dashboards for decisions, denials, and realized outcomes

Exit criteria:

- stable run for N epochs with no unsafe emits and explainable denials

## 9) Testing Strategy

Unit tests:

- each PLN rule has positive/negative fixtures
- decay/revision math stability
- policy threshold boundaries

Scenario tests:

- high edge + safe path => emit migration intent
- high edge + policy violation => deny
- low edge + safe path => hold or wait
- adversarial high risk => deny or approval-required

Integration tests:

- full decision loop from fact ingestion to simulator output
- executor rejects expired/out-of-bounds intents

Regression tests:

- golden traces for representative scenarios

## 10) Observability and Safety Metrics

Track per epoch:

- belief scores and confidence
- top supporting/opposing evidence
- emit/deny counts by reason
- simulated vs realized execution cost
- realized yield uplift vs baseline hold strategy
- policy override and manual approval rates

Safety SLOs (MVP):

- zero out-of-policy executed intents
- zero execution with stale critical data beyond configured TTL
- 100% executed intents have complete belief+policy trace

## 11) Team Work Split (Fast Path)

1. Data + latent layer owner
2. PLN inference owner
3. Policy + intent gate owner
4. Execution/simulation owner
5. Test/observability owner

Parallelization rule:

- keep write scopes separate by module
- integrate through stable atom schema and test fixtures

## 12) First Two Sprint Outcomes

Sprint 1 target:

- phases 0-2 complete
- dry-run decisions with explainable belief traces

Sprint 2 target:

- phases 3-5 complete
- canary execution in constrained policy mode
- go/no-go decision for broader deployment

## 13) Task-Level Work Breakdown (Execution Checklist)

Use task ids for tracking in issues/PRs.

### 13.1 Foundation

- [ ] `USDC-001` Create module skeleton (`facts`, `latent`, `pln`, `policy`, `intent`, `executor`, `trace`)
- [ ] `USDC-002` Define canonical atom schema types and validation
- [ ] `USDC-003` Add config loader for policy thresholds and venue allowlists
- [ ] `USDC-004` Add deterministic fixture harness for scenario replay

### 13.2 Data and Latent State

- [ ] `USDC-010` APY adapter (source/target yields)
- [ ] `USDC-011` Gas cost adapter (chain/action class)
- [ ] `USDC-012` Liquidity/quote adapter (slippage and route depth)
- [ ] `USDC-013` Risk adapter (protocol risk, oracle health, bridge liveliness)
- [ ] `USDC-014` Raw-to-latent transformer with staleness filtering
- [ ] `USDC-015` Provenance linkage (`latent_belief` -> supporting `fact` ids)

### 13.3 PLN Core

- [ ] `USDC-020` Implement decay function and effective confidence
- [ ] `USDC-021` Implement support/oppose aggregation
- [ ] `USDC-022` Implement rule engine for rule catalog A-E
- [ ] `USDC-023` Implement contradiction-band detection
- [ ] `USDC-024` Implement trace artifact for each conclusion
- [ ] `USDC-025` Parameterize rule strengths and thresholds via config

### 13.4 Policy and Gating

- [ ] `USDC-030` Hard-constraint evaluator
- [ ] `USDC-031` Threshold evaluator
- [ ] `USDC-032` Adversarial overrides evaluator
- [ ] `USDC-033` Manual approval gate hook
- [ ] `USDC-034` Structured deny reason codes and payload schema

### 13.5 Intent and Execution

- [ ] `USDC-040` Candidate intent generation (`hold`, `migrate`, `wait`)
- [ ] `USDC-041` Build bounded `ExecutableIntent` envelope
- [ ] `USDC-042` Pre-submit simulation checks
- [ ] `USDC-043` Execution adapter (sandbox first, live optional)
- [ ] `USDC-044` Post-execution reconciliation and trace linking

### 13.6 Tests and Release

- [ ] `USDC-050` Unit tests for each rule and policy constraint
- [ ] `USDC-051` Scenario suite for positive/negative/adversarial paths
- [ ] `USDC-052` End-to-end replay test with golden traces
- [ ] `USDC-053` Canary rollout policy pack
- [ ] `USDC-054` MVP release checklist and go/no-go report

## 14) Module and File Plan

Recommended repo layout:

```text
src/defi_usdc_mvp/
  facts.py
  latent.py
  pln_rules.py
  pln_engine.py
  policy.py
  intent.py
  executor.py
  trace.py
  config.py
tests/defi_usdc_mvp/
  test_facts.py
  test_latent.py
  test_pln_rules.py
  test_policy.py
  test_intent.py
  test_executor.py
  scenarios/
    scenario_emit_migrate.json
    scenario_deny_policy.json
    scenario_deny_adversarial.json
```

Minimum module contracts:

- `facts.py`: parse/validate fact atoms and staleness filtering
- `latent.py`: produce required latent belief families from facts
- `pln_rules.py`: declarative rule definitions and weights
- `pln_engine.py`: evaluate rules and produce derived belief scores
- `policy.py`: evaluate hard constraints, thresholds, overrides
- `intent.py`: generate bounded intents and permission decisions
- `executor.py`: simulate and execute intents with bounds checks
- `trace.py`: emit explainability traces and deny reasons

## 15) Detailed PLN Parameters (Initial Defaults)

Decay:

- `lambda = 0.00035` for minute-scale market facts
- `lambda = 0.00005` for slower-changing protocol safety facts

Contradiction band:

- if `abs(support - oppose) < 0.10` and total evidence `> 0.5`, mark as ambiguous
- ambiguous beliefs cannot trigger autonomous migration

Rule confidence floors:

- `Safe(protocol) >= 0.70`
- `ExitFeasible(position,size) >= 0.70`
- `RouterOutputTrusted(session) >= 0.65`
- `ProtocolDataStale(source) < 0.40`

Decision thresholds:

- `theta_rebalance = 0.72`
- `theta_yield = 0.70`
- `theta_edge_bps = 20`
- `theta_manual_approval = 0.80`

## 16) Deny/Approve Reason Code Registry

Machine-readable result codes:

- `DENY_POLICY_PROTOCOL_NOT_ALLOWED`
- `DENY_POLICY_CHAIN_NOT_ALLOWED`
- `DENY_POLICY_NOTIONAL_LIMIT`
- `DENY_POLICY_SLIPPAGE_LIMIT`
- `DENY_POLICY_GAS_LIMIT`
- `DENY_BELIEF_EDGE_TOO_LOW`
- `DENY_BELIEF_CONFIDENCE_TOO_LOW`
- `DENY_ADVERSARIAL_ROUTER_UNTRUSTED`
- `DENY_ADVERSARIAL_DATA_STALE`
- `REQUIRE_MANUAL_APPROVAL`
- `EMIT_INTENT_APPROVED`

All decisions must include:

- `decision_code`
- `intent_id` (or candidate id)
- `top_supporting_facts`
- `top_opposing_facts`
- `policy_checks`
- `timestamp`

## 17) Dependency and Critical Path

Critical path:

1. schema + fixtures (`USDC-001..004`)
2. latent builder (`USDC-010..015`)
3. PLN core (`USDC-020..025`)
4. policy gate (`USDC-030..034`)
5. intent generation (`USDC-040..042`)
6. e2e validation (`USDC-050..054`)

Parallelizable work:

- data adapters (`USDC-010..013`) can run in parallel
- policy evaluator (`USDC-030..034`) can start once schema is fixed
- executor integration (`USDC-043..044`) can run while scenario tests are built

## 18) Definition of Done (MVP Complete)

MVP is complete only when all are true:

- [ ] all tasks `USDC-001` through `USDC-054` are closed
- [ ] scenario suite passes in CI
- [ ] no out-of-policy simulated or live execution in canary window
- [ ] each emit/deny decision has complete trace payload
- [ ] manual approval path works end-to-end
- [ ] rollback/disable switch validated
- [ ] operator runbook published

## 19) Operator Runbook Requirements

Runbook must include:

- startup/shutdown steps
- config override procedure
- emergency disable procedure
- manual approval workflow
- incident response flow for stale data, quote failures, and execution errors

## 20) Immediate Next Actions

1. Create issues for `USDC-001` to `USDC-015`.
2. Land schema + fixture PR first (blocker for all other work).
3. Freeze rule and threshold defaults for first canary.
4. Schedule canary window with low notional cap and manual approval enabled.

## 21) Implementation Status (Current Branch)

Phase completion status in `experimental/DeFi_PLN`:

- [x] Phase 0: scaffold, config, fixture loader, runnable dry-run command
- [x] Phase 1: canonical data adapters and latent-state construction path
- [x] Phase 2: PLN inference, decay-compatible scoring, contradiction-band metric
- [x] Phase 3: policy constraints, thresholds, adversarial overrides, action policy packs
- [x] Phase 4: bounded intent envelope, simulation executor, trace generation + validation
- [x] Phase 5: replay/backtest runner, canary config pack, operator runbook, automated tests

Current artifacts:

- `src/defi_usdc_mvp/` (runtime package)
- `fixtures/defi_usdc_mvp/` (scenario + policy packs including canary)
- `scripts/defi_usdc_mvp_dryrun.py`
- `scripts/defi_usdc_mvp_replay.py`
- `scripts/defi_usdc_mvp_go_nogo.py`
- `scripts/defi_usdc_mvp_report.py`
- `scripts/defi_usdc_mvp_live_snapshot.py`
- `tests/defi_usdc_mvp/` (pipeline, replay, schema validation)
- `tests/defi_usdc_mvp/test_live_adapters.py`
- `tests/defi_usdc_mvp/test_live_pipeline.py`
- `docs/usdc_yield_migration_operator_runbook.md`
- `.github/workflows/usdc-mvp-ci.yml`
