# OmegaClaw Signal Worker

Run a single cycle:

python3 apps/worker/signal_worker.py --once

Run continuously:

python3 apps/worker/signal_worker.py --interval-seconds 15

Custom markets:

python3 apps/worker/signal_worker.py --markets mock_perp:ETH-USD,mock_perp:BTC-USD --interval-seconds 10

Execution queue worker:

python3 apps/worker/execution_worker.py --interval-seconds 3 --limit 20 --retry-delay-seconds 5

The execution worker also supports policy-driven auto-enqueue:
- store policy rows in `auto_execution_policies`
- run auto-queue through API endpoint `/automation/run-auto-enqueue`
- process queued jobs through `/worker/execution/process`
- honors incident modes:
  - queue pause (`/admin/modes/queue-pause`)
  - adapter isolation (`/admin/modes/adapter-isolation`)
