# Staged Rollout Plan

## Goal
Roll out new OmegaClaw AaaS releases without degrading signal quality, risk controls, or execution reliability.

## Preconditions
1. Staging deployment checklist is complete.
2. Full automated test suite is green.
3. Rollback procedure is validated for the target release.
4. Kill switch operators are on-call for rollout window.

## Rollout Stages
1. Stage 0 (Dry Run)
   - Deploy release with execution disabled (`execution_enabled=false`).
   - Validate read-only paths: auth, entitlement, signal feed, audit events.

2. Stage 1 (Internal Admin Users Only)
   - Enable execution for admin/operator test accounts only.
   - Run controlled intent creation and queue execution with mock adapter and one approved live adapter.
   - Success gate:
     - no adapter error spike
     - no dead-letter growth trend
     - risk denies remain explainable and expected

3. Stage 2 (5% Eligible Pro/Premium Users)
   - Enable feature flag for small cohort.
   - Monitor for at least 30 minutes:
     - signal freshness
     - execution success/failed ratio
     - queue backlog and retries
     - rate-limited and admin-auth failures

4. Stage 3 (25% Eligible Users)
   - Expand cohort after Stage 2 passes.
   - Keep adapter isolation available for fast per-venue containment.

5. Stage 4 (100% Eligible Users)
   - Promote to full availability.
   - Keep elevated monitoring for 24 hours.

## Abort Criteria
Abort rollout and execute rollback if any of the following occur:
1. sustained execution failures > 10% over 10 minutes
2. queue dead-letter growth without recovery
3. risk policy evaluation errors
4. entitlement resolution failures
5. degraded signal generation cadence

## Immediate Containment Actions
1. Enable `signals-only` mode if execution quality degrades.
2. Enable `queue-paused` mode if worker queue destabilizes.
3. Isolate affected adapter(s) if venue-specific failures appear.
4. Trigger full rollback if issue is systemic.

## Post-Rollout Verification
1. Compare pre/post rollout metrics for 24h window.
2. Capture incident notes for anomalies.
3. Record final rollout status in release log.
