import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from apps.worker.execution_worker import ExecutionQueueWorker
from omegaclaw_aaas.config import AppConfig
from omegaclaw_aaas.service import OmegaClawService


class AutoEnqueuePolicyTest(unittest.TestCase):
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
            tx_hash="0x" + str(suffix).rjust(64, "c"),
            event_type="purchase",
        )
        return session

    def _generate_signal(self):
        self.service.ingest_and_generate_signal("mock_perp", "ETH-USD", 100.0, timestamp=1000)
        signal = self.service.ingest_and_generate_signal("mock_perp", "ETH-USD", 102.0, timestamp=1001)
        self.assertIsNotNone(signal)
        return signal

    def test_auto_enqueue_policy_queueing(self):
        admin = self._connect_and_subscribe("31", "premium-monthly")
        self.service.grant_admin_from_session(admin["session_id"], role="owner")

        trader = self._connect_and_subscribe("32", "pro-monthly")
        self._generate_signal()

        policy = self.worker.upsert_auto_policy(
            user_id=trader["user_id"],
            session_id=trader["session_id"],
            enabled=True,
            min_confidence=0.6,
            allowed_tiers=["pro", "premium"],
            venue_key="mock_perp",
            max_notional_wei="1000000000000000000",
            leverage_x=2,
            now_ts=2000,
        )
        self.assertTrue(policy["enabled"])

        first = self.worker.run_auto_enqueue(now_ts=2000, policy_limit=10, signals_per_policy=20, max_attempts=3)
        self.assertGreaterEqual(first["queued_jobs"], 1)

        queued_jobs = [j for j in self.worker.list_jobs(limit=20) if j["status"] == "pending"]
        self.assertGreaterEqual(len(queued_jobs), 1)

        proc = self.worker.process_once(now_ts=2000, limit=20)
        self.assertGreaterEqual(proc["succeeded"], 1)

        second = self.worker.run_auto_enqueue(now_ts=2001, policy_limit=10, signals_per_policy=20, max_attempts=3)
        self.assertEqual(0, second["queued_jobs"])


if __name__ == "__main__":
    unittest.main()
