import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from apps.worker.execution_worker import ExecutionQueueWorker
from omegaclaw_aaas.config import AppConfig
from omegaclaw_aaas.errors import DomainError
from omegaclaw_aaas.service import OmegaClawService


class OperatingModesTest(unittest.TestCase):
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
        self.worker = ExecutionQueueWorker(service=self.service, retry_delay_seconds=2)

    def tearDown(self):
        self.worker.close()
        self.service.close()

    def _wallet(self, suffix):
        return "0x" + str(suffix).rjust(40, "0")

    def _connect_and_subscribe(self, suffix, plan_id):
        conn = self.service.connect_wallet(self._wallet(suffix))
        session = conn["session"]
        self.service.record_subscription(
            wallet_address=session["wallet_address"],
            plan_id=plan_id,
            tx_hash="0x" + str(suffix).rjust(64, "e"),
            event_type="purchase",
        )
        return session

    def _signal(self):
        self.service.ingest_and_generate_signal("mock_perp", "ETH-USD", 100.0, timestamp=1000)
        signal = self.service.ingest_and_generate_signal("mock_perp", "ETH-USD", 102.0, timestamp=1001)
        self.assertIsNotNone(signal)
        return signal

    def test_signals_only_mode_blocks_new_execution_intents(self):
        admin = self._connect_and_subscribe("51", "premium-monthly")
        self.service.grant_admin_from_session(admin["session_id"], role="owner")

        user = self._connect_and_subscribe("52", "pro-monthly")
        signal = self._signal()

        self.service.set_signals_only_mode(admin["session_id"], True)
        feed = self.service.signal_feed(user["session_id"], now_ts=2000)
        self.assertGreaterEqual(len(feed["signals"]), 1)

        with self.assertRaises(DomainError) as ctx:
            self.service.create_execution_intent(
                session_id=user["session_id"],
                signal_id=signal["signal_id"],
                venue_key="mock_perp",
                notional_wei="1000000000000000000",
                leverage_x=2,
            )
        self.assertEqual("signals_only_mode", ctx.exception.code)

        self.service.set_signals_only_mode(admin["session_id"], False)
        intent = self.service.create_execution_intent(
            session_id=user["session_id"],
            signal_id=signal["signal_id"],
            venue_key="mock_perp",
            notional_wei="1000000000000000000",
            leverage_x=2,
        )
        self.assertEqual("ready", intent["status"])

    def test_queue_paused_mode_skips_processing(self):
        admin = self._connect_and_subscribe("53", "premium-monthly")
        self.service.grant_admin_from_session(admin["session_id"], role="owner")

        user = self._connect_and_subscribe("54", "pro-monthly")
        signal = self._signal()
        intent = self.service.create_execution_intent(
            session_id=user["session_id"],
            signal_id=signal["signal_id"],
            venue_key="mock_perp",
            notional_wei="1000000000000000000",
            leverage_x=2,
        )
        self.worker.enqueue(user["session_id"], intent["intent_id"], approved=True, now_ts=2000)

        self.service.set_queue_paused_mode(admin["session_id"], True)
        paused = self.worker.process_once(now_ts=2000, limit=20)
        self.assertEqual(1, paused["paused"])

        self.service.set_queue_paused_mode(admin["session_id"], False)
        out = self.worker.process_once(now_ts=2000, limit=20)
        self.assertGreaterEqual(out["succeeded"], 1)

    def test_adapter_isolation_defers_queue_jobs(self):
        admin = self._connect_and_subscribe("55", "premium-monthly")
        self.service.grant_admin_from_session(admin["session_id"], role="owner")

        user = self._connect_and_subscribe("56", "pro-monthly")
        signal = self._signal()
        intent = self.service.create_execution_intent(
            session_id=user["session_id"],
            signal_id=signal["signal_id"],
            venue_key="mock_perp",
            notional_wei="1000000000000000000",
            leverage_x=2,
        )
        job = self.worker.enqueue(user["session_id"], intent["intent_id"], approved=True, now_ts=3000)

        self.service.set_adapter_isolation(admin["session_id"], "mock_perp", True)
        isolated = self.worker.process_once(now_ts=3000, limit=20)
        self.assertGreaterEqual(isolated["isolated"], 1)
        state = self.worker.get_job(job["job_id"])
        self.assertEqual("pending", state["status"])

        self.service.set_adapter_isolation(admin["session_id"], "mock_perp", False)
        out = self.worker.process_once(now_ts=3003, limit=20)
        self.assertGreaterEqual(out["succeeded"], 1)


if __name__ == "__main__":
    unittest.main()
