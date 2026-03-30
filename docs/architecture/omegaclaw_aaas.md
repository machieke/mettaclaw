# OmegaClaw AaaS Architecture (Python Implementation)

## Scope
This subsystem implements the OmegaClaw AaaS plan in a Python-first architecture that fits the existing repository.

## Core modules
- `omegaclaw_aaas/db.py`: SQLite migrations, schema, migration runner.
- `omegaclaw_aaas/types.py`: canonical domain entities and enums.
- `omegaclaw_aaas/auth.py`: wallet challenge + signature verification + sessions.
- `omegaclaw_aaas/subscriptions.py`: plan registry, payment event ingestion, entitlement sync.
- `omegaclaw_aaas/market_data.py`: normalized market snapshots.
- `omegaclaw_aaas/strategy.py`: baseline strategy engine with versioning.
- `omegaclaw_aaas/signals.py`: signal generation, persistence, tiered feed delivery.
- `omegaclaw_aaas/adapters/*`: venue adapter abstraction and mock adapter.
- `omegaclaw_aaas/risk.py`: centralized deterministic risk policy evaluation.
- `omegaclaw_aaas/execution.py`: execution intents, attempts, adapter orchestration.
- `omegaclaw_aaas/admin.py`: admin controls, feature flags, kill switch.
- `omegaclaw_aaas/audit.py`: append-only audit/event logging with trace IDs.
- `omegaclaw_aaas/service.py`: orchestration façade for end-to-end flow.

## Data model
The migration includes minimum plan tables:
- `users`, `wallets`
- `subscription_plans`, `subscription_entitlements`
- `strategies`, `strategy_versions`
- `signals`, `signal_deliveries`
- `venues`
- `execution_intents`, `execution_attempts`
- `position_snapshots`
- `risk_policies`
- `audit_events`
- `feature_flags`
- `admin_users`

Additional operational tables:
- `sessions`
- `wallet_challenges`
- `subscription_events`
- `market_data_snapshots`

## Execution model
1. Wallet challenge issued, signature verified, session created.
2. Subscription events are recorded and synced to entitlements.
3. Market ticks are ingested and normalized.
4. Strategy versions evaluate snapshots and emit signals.
5. Tiered feed gating enforces visibility and latency.
6. Assisted execution creates intent after risk + adapter precheck.
7. User approval triggers submit flow and attempt persistence.
8. Audit events capture signal/execution/entitlement/risk/admin actions.

## Non-custodial guarantees
- No private key persistence.
- Wallet ownership uses challenge-signature flow.
- Execution is intent-based and user-approval driven.

## Testing
- `tests/test_omegaclaw_aaas.py` exercises phase-based flow.
- `tests/test_evmtrade.py` remains green for existing EVM channel logic.
