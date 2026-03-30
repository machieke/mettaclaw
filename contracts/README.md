# OmegaClaw Subscription Contracts

This folder provides a minimal contract artifact for ASI-token subscription lifecycle:

- `OmegaClawSubscription.sol`

## Design notes
- Keeps logic minimal: plan registry + purchase + cancel + entitlement lookup.
- Emits explicit events for off-chain entitlement reconstruction.
- Uses ERC-20 `transferFrom` for ASI payment to treasury.
- Non-custodial: no private key custody or vault behavior.

## Event replay for backend
Use fixture events with:

python3 scripts/replay_subscription_events.py --events-file contracts/fixtures/sample_subscription_events.json --base-time-now

The replay script maps payment-like events to backend `subscription_events` and `subscription_entitlements`.

## Assumptions
- ASI token decimals are handled off-chain by plan pricing decisions.
- Period unit is seconds (`periodSeconds`).
- Upgradeability is intentionally omitted for simplicity.
