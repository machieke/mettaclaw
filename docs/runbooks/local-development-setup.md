# Local Development Setup

1. Use Python 3.8+.
2. From repo root run:
   - `python3 -m unittest tests.test_omegaclaw_aaas tests.test_evmtrade -q`
3. Optional env vars:
   - `OMEGACLAW_DB_PATH`
   - `OMEGACLAW_SESSION_TTL_SECONDS`
   - `OMEGACLAW_CHALLENGE_TTL_SECONDS`
   - `OMEGACLAW_DEFAULT_SUBSCRIPTION_DAYS`
   - `OMEGACLAW_ENTITLEMENT_GRACE_SECONDS`
   - `OMEGACLAW_EXECUTION_INTENT_TTL_SECONDS`
4. For interactive usage instantiate `OmegaClawService`, call `bootstrap()`, then run wallet/subscription/signal/execution methods.
