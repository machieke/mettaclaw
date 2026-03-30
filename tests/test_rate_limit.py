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


class RateLimitTest(unittest.TestCase):
    def setUp(self):
        self.service = OmegaClawService(
            AppConfig(
                database_path=":memory:",
                session_ttl_seconds=3600,
                challenge_ttl_seconds=300,
                default_subscription_days=30,
                entitlement_grace_seconds=3600,
                execution_intent_ttl_seconds=120,
                execution_intent_rate_limit_count=2,
                execution_intent_rate_limit_window_seconds=60,
                execution_enqueue_rate_limit_count=1,
                execution_enqueue_rate_limit_window_seconds=60,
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
            tx_hash="0x" + str(suffix).rjust(64, "e"),
            event_type="purchase",
        )
        return session

    def _signal(self, ts):
        self.service.ingest_and_generate_signal("mock_perp", "ETH-USD", 100.0, timestamp=ts)
        signal = self.service.ingest_and_generate_signal("mock_perp", "ETH-USD", 102.0, timestamp=ts + 1)
        self.assertIsNotNone(signal)
        return signal

    def _intent(self, session_id, signal_id):
        return self.service.create_execution_intent(
            session_id=session_id,
            signal_id=signal_id,
            venue_key="mock_perp",
            notional_wei="1000000000000000000",
            leverage_x=2,
        )

    def test_intent_rate_limit_enforced(self):
        user = self._connect_and_subscribe("51")
        signal_1 = self._signal(1000)
        signal_2 = self._signal(2000)
        signal_3 = self._signal(3000)

        self._intent(user["session_id"], signal_1["signal_id"])
        self._intent(user["session_id"], signal_2["signal_id"])
        with self.assertRaises(DomainError) as ctx:
            self._intent(user["session_id"], signal_3["signal_id"])
        self.assertEqual("rate_limited", ctx.exception.code)
        self.assertEqual(429, ctx.exception.status_code)

    def test_intent_idempotent_replay_does_not_consume_extra_quota(self):
        user = self._connect_and_subscribe("52")
        signal_1 = self._signal(4000)
        signal_2 = self._signal(5000)

        first = self.service.create_execution_intent(
            session_id=user["session_id"],
            signal_id=signal_1["signal_id"],
            venue_key="mock_perp",
            notional_wei="1000000000000000000",
            leverage_x=2,
            idempotency_key="intent-rate-idem-1",
        )
        replay = self.service.create_execution_intent(
            session_id=user["session_id"],
            signal_id=signal_1["signal_id"],
            venue_key="mock_perp",
            notional_wei="1000000000000000000",
            leverage_x=2,
            idempotency_key="intent-rate-idem-1",
        )
        self.assertEqual(first["intent_id"], replay["intent_id"])

        self.service.create_execution_intent(
            session_id=user["session_id"],
            signal_id=signal_2["signal_id"],
            venue_key="mock_perp",
            notional_wei="1000000000000000000",
            leverage_x=2,
        )
        signal_3 = self._signal(6000)
        with self.assertRaises(DomainError) as ctx:
            self._intent(user["session_id"], signal_3["signal_id"])
        self.assertEqual("rate_limited", ctx.exception.code)

    def test_enqueue_rate_limit_enforced(self):
        user = self._connect_and_subscribe("53")
        signal_1 = self._signal(7000)
        signal_2 = self._signal(8000)
        intent_1 = self._intent(user["session_id"], signal_1["signal_id"])
        intent_2 = self._intent(user["session_id"], signal_2["signal_id"])

        self.worker.enqueue(user["session_id"], intent_1["intent_id"], approved=True, max_attempts=3, now_ts=9000)
        with self.assertRaises(DomainError) as ctx:
            self.worker.enqueue(user["session_id"], intent_2["intent_id"], approved=True, max_attempts=3, now_ts=9001)
        self.assertEqual("rate_limited", ctx.exception.code)
        self.assertEqual(429, ctx.exception.status_code)

    def test_enqueue_idempotent_replay_does_not_consume_extra_quota(self):
        user = self._connect_and_subscribe("54")
        signal_1 = self._signal(10000)
        signal_2 = self._signal(11000)
        intent_1 = self._intent(user["session_id"], signal_1["signal_id"])
        intent_2 = self._intent(user["session_id"], signal_2["signal_id"])

        first = self.worker.enqueue(
            user["session_id"],
            intent_1["intent_id"],
            approved=True,
            max_attempts=3,
            idempotency_key="enqueue-rate-idem-1",
            now_ts=12000,
        )
        replay = self.worker.enqueue(
            user["session_id"],
            intent_1["intent_id"],
            approved=True,
            max_attempts=3,
            idempotency_key="enqueue-rate-idem-1",
            now_ts=12001,
        )
        self.assertEqual(first["job_id"], replay["job_id"])

        with self.assertRaises(DomainError) as ctx:
            self.worker.enqueue(
                user["session_id"],
                intent_2["intent_id"],
                approved=True,
                max_attempts=3,
                now_ts=12002,
            )
        self.assertEqual("rate_limited", ctx.exception.code)


if __name__ == "__main__":
    unittest.main()
