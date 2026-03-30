# Market Data Outage

Symptoms:
- signal feed stale
- `market_data_snapshots` not updating

Procedure:
1. Check latest snapshot timestamp per venue/instrument.
2. Use `MarketDataService.is_stale(...)` threshold checks.
3. Pause signal generation if staleness breaches policy.
4. Route fallback venue/data source if configured.
5. Publish incident update and track recovery timestamp.
