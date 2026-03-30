# OmegaClaw API App

Run the API + dashboard server from repository root:

python3 apps/api/server.py --host 127.0.0.1 --port 8080

Then open:

http://127.0.0.1:8080/

Available endpoints:
- GET /health
- GET /status
- POST /wallet/connect
- GET /subscription/status?session_id=...
- POST /subscription/record
- POST /signals/ingest
- GET /signals/feed?session_id=...&limit=...
- GET /signals/detail?session_id=...&signal_id=...
- POST /positions/sync
- GET /positions?session_id=...&venue_key=...&limit=...
- GET /account/state?session_id=...&venue_key=...
- POST /execution/intents
- POST /execution/execute
- POST /execution/enqueue
- GET /execution/history?session_id=...
- POST /admin/grant
- POST /admin/execution-toggle
- POST /admin/register-evm-adapter
- POST /admin/modes/signals-only
- POST /admin/modes/queue-pause
- POST /admin/modes/adapter-isolation
- GET /admin/modes?session_id=...
- GET /admin/venues?session_id=...
- POST /admin/venues/toggle
- GET /admin/strategies?session_id=...
- POST /admin/strategies/toggle
- GET /admin/feature-flags?session_id=...
- POST /admin/feature-flags/set
- GET /admin/audit/recent?session_id=...&limit=...
- GET /admin/audit/trace?session_id=...&trace_id=...
- POST /admin/subscription-plans/upsert
- GET /admin/subscription-plans?session_id=...
- GET /admin/observability/summary?session_id=...&now_ts=...
- GET /admin/security/posture?session_id=...
- POST /admin/maintenance/cleanup
- POST /admin/risk-presets/upsert
- POST /admin/risk-presets/assign
- GET /admin/risk-presets?session_id=...&enabled_only=true|false
- GET /risk/preset?session_id=...
- POST /worker/execution/process
- GET /worker/execution/jobs?limit=...
- GET /worker/execution/deadletters?limit=...
- POST /automation/policies/upsert
- GET /automation/policies?session_id=...&limit=...
- POST /automation/run-auto-enqueue

Execution hardening options (env):
- OMEGACLAW_EXECUTION_INTENT_RATE_LIMIT_COUNT (default 20)
- OMEGACLAW_EXECUTION_INTENT_RATE_LIMIT_WINDOW_SECONDS (default 60)
- OMEGACLAW_EXECUTION_ENQUEUE_RATE_LIMIT_COUNT (default 30)
- OMEGACLAW_EXECUTION_ENQUEUE_RATE_LIMIT_WINDOW_SECONDS (default 60)
- OMEGACLAW_WALLET_CHALLENGE_RATE_LIMIT_COUNT (default 30)
- OMEGACLAW_WALLET_CHALLENGE_RATE_LIMIT_WINDOW_SECONDS (default 60)
- OMEGACLAW_ADMIN_SHARED_SECRET (optional; when set, admin endpoints require `admin_token`)
