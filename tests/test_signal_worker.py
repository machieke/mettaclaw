import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from apps.worker.signal_worker import SignalWorker, parse_markets
from omegaclaw_aaas.config import AppConfig
from omegaclaw_aaas.service import OmegaClawService


class SignalWorkerTest(unittest.TestCase):
    def setUp(self):
        self.service = OmegaClawService(
            AppConfig(
                database_path=":memory:",
                session_ttl_seconds=3600,
                challenge_ttl_seconds=300,
                default_subscription_days=30,
                entitlement_grace_seconds=3600,
                execution_intent_ttl_seconds=120,
            )
        )
        self.service.bootstrap()

    def tearDown(self):
        self.service.close()

    def test_parse_markets(self):
        parsed = parse_markets("mock_perp:ETH-USD,BTC-USD")
        self.assertEqual(2, len(parsed))
        self.assertEqual("mock_perp", parsed[0]["venue"])
        self.assertEqual("BTC-USD", parsed[1]["instrument"])

    def test_worker_cycle_generates_signals_after_second_tick(self):
        worker = SignalWorker(service=self.service, seed=123)
        markets = parse_markets("mock_perp:ETH-USD,mock_perp:BTC-USD")

        first = worker.run_cycle(markets, now_ts=1000)
        second = worker.run_cycle(markets, now_ts=1001)

        self.assertEqual(0, first["generated_count"])
        self.assertGreaterEqual(second["generated_count"], 1)
        self.assertGreaterEqual(len(second["generated_signals"]), 1)

        signals = self.service.signals.query_signals(limit=20)
        self.assertGreaterEqual(len(signals), 1)


if __name__ == "__main__":
    unittest.main()
