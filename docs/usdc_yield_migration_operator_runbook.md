# USDC Yield Migration MVP Operator Runbook

## 1) Startup

1. Verify Python 3 is available.
2. Validate config and fixtures:
   - `python3 scripts/defi_usdc_mvp_dryrun.py --fixture fixtures/defi_usdc_mvp/scenario_emit_migrate.json --config fixtures/defi_usdc_mvp/policy_config.json --pretty`
3. Run replay sanity check:
   - `python3 scripts/defi_usdc_mvp_replay.py --fixtures-dir fixtures/defi_usdc_mvp --config fixtures/defi_usdc_mvp/policy_config.json --pretty`
4. Validate live-source adapter path using recorded API payloads:
   - `python3 scripts/defi_usdc_mvp_live_snapshot.py --context fixtures/defi_usdc_mvp/live_context.json --live-config fixtures/defi_usdc_mvp/live_sources_config.example.json --config fixtures/defi_usdc_mvp/policy_config.json --now 1712790050 --pretty`
5. Run real-provider canary snapshot (live APY + safe fixture-based risk feeds):
   - `python3 scripts/defi_usdc_mvp_live_snapshot.py --context fixtures/defi_usdc_mvp/live_context_canary.json --live-config fixtures/defi_usdc_mvp/live_sources_config.canary_real_apy.json --config fixtures/defi_usdc_mvp/policy_config_canary.json --pretty`
6. Run upgraded canary with dynamic risk sources:
   - `python3 scripts/defi_usdc_mvp_live_snapshot.py --context fixtures/defi_usdc_mvp/live_context_canary.json --live-config fixtures/defi_usdc_mvp/live_sources_config.canary_real_apy_risk.json --config fixtures/defi_usdc_mvp/policy_config_canary.json --pretty`

## 2) Shutdown

There is no long-running process in current MVP mode.

- Stop any external scheduler invoking dry-run/replay scripts.
- Archive latest output artifacts (decision traces and replay summaries).

## 3) Config Override Procedure

1. Copy baseline config:
   - `cp fixtures/defi_usdc_mvp/policy_config.json fixtures/defi_usdc_mvp/policy_config_override.json`
2. Edit thresholds/constraints in override file.
3. Validate by running both emit and deny fixtures against override.
4. Promote override only after replay pass.

## 4) Emergency Disable Procedure

Immediate kill switch options:

1. Set `manual_approval_threshold` to `0.0` in active config.
2. Set `max_notional_usd` to `0`.
3. Remove target protocol from `allowed_protocols`.

All three force non-execution paths.

## 5) Manual Approval Workflow

When decision code is `REQUIRE_MANUAL_APPROVAL`:

1. Inspect trace fields:
   - `trace.metrics`
   - `trace.beliefs`
   - `trace.policy_checks`
2. Verify no failed hard policy checks.
3. Approve/reject externally (current MVP has no built-in approval queue).
4. If approved, rerun with updated policy threshold for one-shot execution.

## 6) Incident Response

### 6.1 Stale Data

- Symptom: `DENY_ADVERSARIAL_DATA_STALE`
- Action:
  1. Verify source freshness.
  2. Refresh upstream data feed.
  3. Re-run dry-run after fresh snapshot.

### 6.2 Router Trust Failure

- Symptom: `DENY_ADVERSARIAL_ROUTER_UNTRUSTED`
- Action:
  1. Check routing source and quote quality.
  2. Use alternate route/session id.
  3. Re-run dry-run.

### 6.3 Bridge Risk Failure

- Symptom: `DENY_POLICY_BRIDGE_RISK`
- Action:
  1. Confirm `requires_bridge` is expected.
  2. Check `bridge_risk_score` source.
  3. Delay action or switch route.

### 6.4 Ambiguous Belief Failure

- Symptom: `DENY_BELIEF_CONTRADICTION_AMBIGUOUS`
- Action:
  1. Check support/oppose gap metrics.
  2. Wait for stronger evidence window.
  3. Re-run replay with fresh snapshots.

## 7) Live API Secrets Handling

- Keep API keys out of committed JSON files.
- In `live_sources` config, use:
  - `env:VAR_NAME` for entire URL/header values
  - `${VAR_NAME}` interpolation inside URL/header strings
- If required environment variables are missing, live config loading fails fast with an explicit error.
