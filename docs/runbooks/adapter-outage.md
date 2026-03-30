# Adapter Outage

Symptoms:
- execution attempts failing for one venue
- high `adapter_error` rate in attempts

Procedure:
1. Identify affected `venue_key` from `execution_attempts`.
2. Disable venue via admin toggle `set_venue_enabled(..., False)`.
3. Keep signal mode active while execution is limited.
4. Validate adapter health endpoint/transport.
5. Re-enable venue after canary execution succeeds.
