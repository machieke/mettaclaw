import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from apps.worker.execution_worker import ExecutionQueueWorker
from omegaclaw_aaas.adapters.mock import MockVenueAdapter
from omegaclaw_aaas.config import AppConfig
from omegaclaw_aaas.service import OmegaClawService


class ExecutionWorkerTest(unittest.TestCase):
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

    def _connect_and_subscribe(self, suffix, plan_id="pro-monthly"):
        conn = self.service.connect_wallet(self._wallet(suffix))
        session = conn["session"]
        self.service.record_subscription(
            wallet_address=session["wallet_address"],
            plan_id=plan_id,
            tx_hash="0x" + str(suffix).rjust(64, "b"),
            event_type="purchase",
        )
        return session

    def _signal(self):
        self.service.ingest_and_generate_signal("mock_perp", "ETH-USD", 100.0, timestamp=1000)
        signal = self.service.ingest_and_generate_signal("mock_perp", "ETH-USD", 102.0, timestamp=1001)
        self.assertIsNotNone(signal)
        return signal

    def test_queue_worker_executes_successfully(self):
        user = self._connect_and_subscribe("21")
        signal = self._signal()
        intent = self.service.create_execution_intent(
            session_id=user["session_id"],
            signal_id=signal["signal_id"],
            venue_key="mock_perp",
            notional_wei="1000000000000000000",
            leverage_x=2,
        )

        job = self.worker.enqueue(user["session_id"], intent["intent_id"], approved=True, max_attempts=3, now_ts=1100)
        out = self.worker.process_once(now_ts=1100, limit=10)

        self.assertEqual(1, out["picked"])
        self.assertEqual(1, out["succeeded"])
        stored = self.worker.get_job(job["job_id"])
        self.assertEqual("succeeded", stored["status"])

    def test_queue_worker_retries_then_deadletters(self):
        user = self._connect_and_subscribe("22")
        signal = self._signal()

        failing = MockVenueAdapter("mock_fail_queue", fail_on_submit=True)
        self.service.adapters.register(failing)
        self.service.execution.upsert_venue(
            "mock_fail_queue",
            "Mock Fail Queue",
            failing.capability_matrix(),
            enabled=True,
        )
        intent = self.service.create_execution_intent(
            session_id=user["session_id"],
            signal_id=signal["signal_id"],
            venue_key="mock_fail_queue",
            notional_wei="1000000000000000000",
            leverage_x=2,
        )

        job = self.worker.enqueue(user["session_id"], intent["intent_id"], approved=True, max_attempts=2, now_ts=1200)

        first = self.worker.process_once(now_ts=1200, limit=10)
        self.assertEqual(1, first["failed"])
        state1 = self.worker.get_job(job["job_id"])
        self.assertEqual("failed", state1["status"])

        second = self.worker.process_once(now_ts=1203, limit=10)
        self.assertEqual(1, second["dead"])
        state2 = self.worker.get_job(job["job_id"])
        self.assertEqual("dead", state2["status"])

        dead = self.worker.dead_letters(limit=10)
        self.assertGreaterEqual(len(dead), 1)


if __name__ == "__main__":
    unittest.main()
