# Signal Generation Degradation

Symptoms:
- reduced signal count
- low-confidence-only signals

Procedure:
1. Check strategy is enabled in `strategies`.
2. Verify active `strategy_versions` row exists.
3. Validate latest market snapshots per instrument.
4. Inspect audit events `signal.generated` and `market_data.ingested`.
5. If needed, disable strategy and fail over to baseline or manual mode.
