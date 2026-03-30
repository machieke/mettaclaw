# Subscription Sync Failure

Symptoms:
- users report locked features after payment
- missing or stale entitlement rows

Procedure:
1. Check `subscription_events` for wallet and tx hash.
2. Verify plan exists in `subscription_plans`.
3. Re-run `sync_wallet_entitlement(wallet_address)`.
4. Inspect `audit_events` with `subscription.*` types.
5. If event ingestion failed upstream, replay event payload.
6. Confirm updated entitlement `status`, `tier`, and `ends_at`.
