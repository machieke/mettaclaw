# OmegaClaw Signal Worker

Run a single cycle:

python3 apps/worker/signal_worker.py --once

Run continuously:

python3 apps/worker/signal_worker.py --interval-seconds 15

Custom markets:

python3 apps/worker/signal_worker.py --markets mock_perp:ETH-USD,mock_perp:BTC-USD --interval-seconds 10
