# DeFi PLN MVP Spec

## 1) Purpose

Define a minimal, implementable architecture where:

- `BeliefState` estimates what is true and potentially beneficial
- `PolicyState` encodes what is allowed
- `ExecutableIntent` is emitted only when both states permit

This document is intentionally formal-ish: strict enough to code against, light enough to iterate quickly.

## 1.1) Reasoning Scope (Critical)

PLN in this MVP must not reason over raw tick-level market microstructure.

Instead, PLN reasons over DeFi-relevant latent state distilled upstream from raw data.

Operational rule:

- upstream analytics, indexers, and LLM extraction convert noisy raw streams into compact latent beliefs
- PLN consumes those latent beliefs to infer action desirability and safety

## 2) Core Objects

### 2.1 BeliefState

`BeliefState` is a set of weighted facts plus derived scores.

Fact shape:

```lisp
(fact <fact_id> <statement> <frequency> <confidence> <weight> <source> <asof_unix_s> <ttl_s>)
```

Field meanings:

- `frequency` in `[0, 1]`: estimated truth frequency
- `confidence` in `[0, 1]`: certainty in the estimate
- `weight` in `[0, 1]`: importance/relevance for intent evaluation
- `ttl_s`: staleness budget

Statement examples:

```lisp
(apy "aave-v3" "USDC" "base" 0.082)
(apy "compound-v3" "USDC" "base" 0.061)
(depeg_risk_24h "USDC" 0.015)
(pool_liquidity_usd "uniswap-v3:USDC/DAI:0.01%" 12500000)
(gas_cost_usd_estimate "base" 2.10)
```

Derived belief shape:

```lisp
(belief <belief_id> <intent_template> <benefit_score> <risk_score> <confidence_score> <supporting_fact_ids>)
```

### 2.1.1 Canonical Latent Belief Families

Belief atoms should be expressed in these families.

Protocol safety beliefs:

```lisp
(latent_belief (Safe "AaveV3Base") 0.91)
(latent_belief (BridgeLive "LayerZeroPathX") 0.74)
(latent_belief (WithdrawalRisk "VaultY") 0.42)
(latent_belief (OracleIntegrity "FeedZ") 0.88)
```

Market condition beliefs:

```lisp
(latent_belief (StableSpreadLikely "USDC" "USDT" "Base") 0.84)
(latent_belief (VolatilityElevated "WETH" "24h") 0.67)
(latent_belief (LiquiditySufficient "Pool123" amount) 0.71)
(latent_belief (GasAcceptable "Base" actionClass) 0.95)
```

Position health beliefs:

```lisp
(latent_belief (ExpectedNetYieldPositive "Position42" "7d") 0.76)
(latent_belief (ExitFeasible "Position42" size) 0.81)
(latent_belief (ImpermanentLossRiskHigh "Position42") 0.64)
(latent_belief (LiquidationBufferAdequate "AccountX") 0.89)
```

Strategy desirability beliefs:

```lisp
(latent_belief (RebalanceNow "Position42") 0.62)
(latent_belief (WaitForBetterEntry "Route7") 0.79)
(latent_belief (HarvestWorthIt "Vault3") 0.58)
(latent_belief (BridgeAndStake "ASI") 0.73)
```

Adversarial/failure beliefs:

```lisp
(latent_belief (RouterOutputTrusted "SessionS") 0.31)
(latent_belief (ProtocolDataStale "SourceK") 0.44)
(latent_belief (MEVRiskHigh "RouteR") 0.68)
(latent_belief (ExecutionShouldRequireApproval "ActionA") 0.92)
```

These latent beliefs are expected to be linked to lower-level `fact` atoms through provenance metadata, but PLN decision logic should operate primarily at this latent layer.

### 2.2 PolicyState

`PolicyState` is split into hard constraints and threshold rules.

Hard constraint shape:

```lisp
(hard_constraint <constraint_id> <predicate>)
```

Threshold shape:

```lisp
(threshold <threshold_id> <metric> <op> <value>)
```

Policy examples:

```lisp
(hard_constraint "allowed-protocols" (in_set protocol ("aave-v3" "compound-v3" "uniswap-v3")))
(hard_constraint "allowed-chains" (in_set chain ("base" "ethereum")))
(hard_constraint "deny-bridge" (not (== action "bridge")))

(threshold "min-belief-confidence" belief_confidence >= 0.72)
(threshold "max-notional-usd" amount_usd <= 15000)
(threshold "max-slippage-bps" slippage_bps <= 30)
(threshold "max-gas-frac-bps" gas_to_notional_bps <= 40)
```

### 2.3 ExecutableIntent

`ExecutableIntent` is a bounded action envelope, never an unbounded command.

Shape:

```lisp
(intent <intent_id>
  <action>
  <params>
  <bounds>
  <valid_from_unix_s>
  <valid_to_unix_s>
  <belief_id>
  <policy_version>)
```

Bounds must include at least:

- amount range
- slippage limit
- gas cost ceiling
- expiry window

## 3) Permission Logic

Given candidate intent `I`, belief state `B`, policy state `P`, and world snapshot `W`:

```text
BeliefPermit(I, B) :=
  confidence_score(B, I.template) >= theta_conf(I.template)
  AND
  (benefit_score(B, I.template) - risk_score(B, I.template)) >= theta_edge(I.template)

PolicyPermit(I, P, W) :=
  FOR ALL hard_constraint h IN P: eval(h, I, W) = true
  AND
  FOR ALL threshold t IN P: eval_threshold(t, I, W) = true

Emit(I) iff BeliefPermit(I, B) AND PolicyPermit(I, P, W)
```

Mandatory override checks (recommended for MVP safety):

```text
If belief(ExecutionShouldRequireApproval(ActionClass(I))) >= theta_manual:
  require manual approval before emit

If belief(RouterOutputTrusted(Session(I))) < theta_router_trust:
  deny

If belief(ProtocolDataStale(Source(I))) >= theta_stale:
  deny
```

If `Emit(I)` is false, system must return explicit denial reasons:

```lisp
(deny <intent_id> <reason_code> <reason_text>)
```

## 4) Minimal Scoring Specification

For a given intent template, let `F+` be supporting facts and `F-` be opposing facts.

```text
support = Σ_{f in F+}(weight_f * confidence_f * frequency_f)
oppose  = Σ_{f in F-}(weight_f * confidence_f * frequency_f)
confidence_score = clamp01(support / (support + oppose + eps))
```

Benefit and risk are separate normalized scores in `[0, 1]`. They can be computed by linear models over selected facts.

## 5) Execution Cycle

1. Ingest and normalize DeFi observations into `fact` atoms.
2. Drop stale facts where `now - asof_unix_s > ttl_s`.
3. Build `belief` atoms per intent template.
4. Generate bounded candidate intents.
5. Evaluate permission logic.
6. Emit `intent` or `deny`.

## 6) Real-World-ish Examples in Spec Language

Assume current timestamp is `1712790000`.

### Example A: Yield Reallocation Allowed

Facts:

```lisp
(fact "f1" (apy "aave-v3" "USDC" "base" 0.082) 0.98 0.90 0.40 "defillama" 1712790000 900)
(fact "f2" (apy "compound-v3" "USDC" "base" 0.061) 0.98 0.88 0.30 "defillama" 1712790000 900)
(fact "f3" (gas_cost_usd_estimate "base" 2.10) 0.95 0.93 0.20 "rpc-estimator" 1712790000 120)
(fact "f4" (depeg_risk_24h "USDC" 0.010) 0.95 0.85 0.10 "risk-model" 1712790000 600)
```

Derived belief:

```lisp
(belief "b1" "reallocate-usdc-yield" 0.78 0.22 0.80 ("f1" "f2" "f3" "f4"))
```

Candidate intent:

```lisp
(intent "i1"
  (allocate "USDC" "aave-v3" "base")
  (from "wallet:treasury")
  (bounds (amount_usd 5000 7000) (slippage_bps 0 15) (max_gas_usd 8))
  1712790000
  1712790600
  "b1"
  "policy:v1")
```

Policy check result:

```lisp
(emit "i1")
```

### Example B: Positive Belief but Policy Denies by Notional Cap

Belief:

```lisp
(belief "b2" "reallocate-usdc-yield" 0.82 0.20 0.84 ("f1" "f2" "f3" "f4"))
```

Intent exceeds cap:

```lisp
(intent "i2"
  (allocate "USDC" "aave-v3" "base")
  (from "wallet:treasury")
  (bounds (amount_usd 45000 50000) (slippage_bps 0 15) (max_gas_usd 20))
  1712790000
  1712790600
  "b2"
  "policy:v1")
```

Policy result:

```lisp
(deny "i2" "threshold:max-notional-usd" "amount_usd exceeds policy cap 15000")
```

### Example C: Defensive Exit on Depeg Risk Spike

Facts:

```lisp
(fact "f10" (depeg_risk_24h "USDC" 0.180) 0.90 0.87 0.55 "risk-model" 1712790000 180)
(fact "f11" (pool_liquidity_usd "uniswap-v3:USDC/DAI:0.01%" 24000000) 0.98 0.92 0.25 "onchain-indexer" 1712790000 120)
(fact "f12" (price_impact_bps_estimate "USDC/DAI" 8) 0.94 0.90 0.20 "simulator" 1712790000 120)
```

Belief:

```lisp
(belief "b3" "defensive-exit-usdc-to-dai" 0.74 0.28 0.77 ("f10" "f11" "f12"))
```

Intent:

```lisp
(intent "i3"
  (swap "USDC" "DAI" "uniswap-v3" "ethereum")
  (from "wallet:operations")
  (bounds (amount_usd 8000 12000) (slippage_bps 0 20) (max_gas_usd 30))
  1712790000
  1712790300
  "b3"
  "policy:v1")
```

Policy result:

```lisp
(emit "i3")
```

## 7) LLM + PLN Division of Labor

Recommended rapid path:

- LLM side:
  - normalize unstructured DeFi information into canonical `fact` atoms
  - propose candidate intent templates and parameter ranges
- PLN side:
  - belief aggregation, contradiction handling, and confidence computation
  - strict policy evaluation
  - final `emit` vs `deny` decision

This keeps domain extraction flexible while keeping execution safety deterministic.

## 8) MVP Acceptance Criteria

An implementation satisfies this MVP if it can:

1. parse and store the atom forms above
2. compute `belief` from weighted `fact` sets
3. evaluate hard constraints and thresholds
4. emit bounded intents only when joint permit is true
5. return machine-readable denial reasons otherwise
