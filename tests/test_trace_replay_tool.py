import os
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from omegaclaw_aaas.config import AppConfig
from omegaclaw_aaas.service import OmegaClawService
from scripts.replay_trace_lineage import build_trace_report


class TraceReplayToolTest(unittest.TestCase):
    def setUp(self):
        fd, self.db_path = tempfile.mkstemp(prefix="omegaclaw-trace-", suffix=".db")
        os.close(fd)
        self.service = OmegaClawService(
            AppConfig(
                database_path=self.db_path,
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
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def test_build_trace_report_reconstructs_lineage(self):
        trace_id = "trace-replay-tool-1"
        conn = self.service.connect_wallet("0x" + "66".rjust(40, "0"), trace_id=trace_id)
        session = conn["session"]
        self.service.record_subscription(
            wallet_address=session["wallet_address"],
            plan_id="pro-monthly",
            tx_hash="0x" + "6" * 64,
            event_type="purchase",
            trace_id=trace_id,
        )
        self.service.ingest_and_generate_signal(
            venue="mock_perp",
            instrument="ETH-USD",
            price=100.0,
            trace_id=trace_id,
        )
        signal = self.service.ingest_and_generate_signal(
            venue="mock_perp",
            instrument="ETH-USD",
            price=102.0,
            trace_id=trace_id,
        )
        intent = self.service.create_execution_intent(
            session_id=session["session_id"],
            signal_id=signal["signal_id"],
            venue_key="mock_perp",
            notional_wei="1000000000000000000",
            leverage_x=2,
            trace_id=trace_id,
        )
        self.service.execute_intent(
            session_id=session["session_id"],
            intent_id=intent["intent_id"],
            approved=True,
            trace_id=trace_id,
        )

        report = build_trace_report(self.db_path, trace_id=trace_id)
        self.assertEqual(trace_id, report["trace_id"])
        self.assertGreaterEqual(report["event_count"], 1)
        self.assertEqual(1, report["intent_count"])
        self.assertGreaterEqual(report["signal_count"], 1)
        self.assertEqual(intent["intent_id"], report["intents"][0]["intent_id"])
        self.assertGreaterEqual(len(report["intents"][0]["attempts"]), 1)


if __name__ == "__main__":
    unittest.main()
