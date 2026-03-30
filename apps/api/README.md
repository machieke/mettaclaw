# OmegaClaw API App

Run the API + dashboard server from repository root:

python3 apps/api/server.py --host 127.0.0.1 --port 8080

Then open:

http://127.0.0.1:8080/

Available endpoints:
- GET /health
- GET /status
- POST /wallet/connect
- POST /subscription/record
- POST /signals/ingest
- GET /signals/feed?session_id=...&limit=...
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
- POST /admin/risk-presets/upsert
- POST /admin/risk-presets/assign
- GET /admin/risk-presets?session_id=...&enabled_only=true|false
- GET /risk/preset?session_id=...
- POST /worker/execution/process
- GET /worker/execution/jobs?limit=...
- GET /worker/execution/deadletters?limit=...
- POST /automation/policies/upsert
- GET /automation/policies?limit=...
- POST /automation/run-auto-enqueue
