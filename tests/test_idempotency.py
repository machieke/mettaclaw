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


class IdempotencyTest(unittest.TestCase):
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
            tx_hash="0x" + str(suffix).rjust(64, "d"),
            event_type="purchase",
        )
        return session

    def _signal(self, ts=1000):
        self.service.ingest_and_generate_signal("mock_perp", "ETH-USD", 100.0, timestamp=ts)
        signal = self.service.ingest_and_generate_signal("mock_perp", "ETH-USD", 102.0, timestamp=ts + 1)
        self.assertIsNotNone(signal)
        return signal

    def test_execution_intent_idempotent_replay_returns_same_intent(self):
        user = self._connect_and_subscribe("41")
        signal = self._signal(ts=1000)

        first = self.service.create_execution_intent(
            session_id=user["session_id"],
            signal_id=signal["signal_id"],
            venue_key="mock_perp",
            notional_wei="1000000000000000000",
            leverage_x=2,
            idempotency_key="intent-replay-1",
        )
        second = self.service.create_execution_intent(
            session_id=user["session_id"],
            signal_id=signal["signal_id"],
            venue_key="mock_perp",
            notional_wei="1000000000000000000",
            leverage_x=2,
            idempotency_key="intent-replay-1",
        )

        self.assertEqual(first["intent_id"], second["intent_id"])
        count = self.service.db.query_one(
            "SELECT COUNT(*) AS c FROM execution_intents WHERE user_id = ? AND signal_id = ?",
            (user["user_id"], signal["signal_id"]),
        )
        self.assertEqual(1, int(count["c"]))

    def test_execution_intent_idempotency_conflict(self):
        user = self._connect_and_subscribe("42")
        signal = self._signal(ts=2000)

        self.service.create_execution_intent(
            session_id=user["session_id"],
            signal_id=signal["signal_id"],
            venue_key="mock_perp",
            notional_wei="1000000000000000000",
            leverage_x=2,
            idempotency_key="intent-conflict-1",
        )
        with self.assertRaises(DomainError) as ctx:
            self.service.create_execution_intent(
                session_id=user["session_id"],
                signal_id=signal["signal_id"],
                venue_key="mock_perp",
                notional_wei="2000000000000000000",
                leverage_x=2,
                idempotency_key="intent-conflict-1",
            )
        self.assertEqual("idempotency_conflict", ctx.exception.code)

    def test_enqueue_idempotent_replay_returns_same_job(self):
        user = self._connect_and_subscribe("43")
        signal = self._signal(ts=3000)
        intent = self.service.create_execution_intent(
            session_id=user["session_id"],
            signal_id=signal["signal_id"],
            venue_key="mock_perp",
            notional_wei="1000000000000000000",
            leverage_x=2,
        )

        first = self.worker.enqueue(
            session_id=user["session_id"],
            intent_id=intent["intent_id"],
            approved=True,
            max_attempts=3,
            idempotency_key="enqueue-replay-1",
            now_ts=3100,
        )
        second = self.worker.enqueue(
            session_id=user["session_id"],
            intent_id=intent["intent_id"],
            approved=True,
            max_attempts=3,
            idempotency_key="enqueue-replay-1",
            now_ts=3105,
        )

        self.assertEqual(first["job_id"], second["job_id"])
        count = self.service.db.query_one(
            "SELECT COUNT(*) AS c FROM execution_jobs WHERE session_id = ? AND intent_id = ?",
            (user["session_id"], intent["intent_id"]),
        )
        self.assertEqual(1, int(count["c"]))

    def test_enqueue_idempotency_conflict(self):
        user = self._connect_and_subscribe("44")
        signal_a = self._signal(ts=4000)
        signal_b = self._signal(ts=5000)
        intent_a = self.service.create_execution_intent(
            session_id=user["session_id"],
            signal_id=signal_a["signal_id"],
            venue_key="mock_perp",
            notional_wei="1000000000000000000",
            leverage_x=2,
        )
        intent_b = self.service.create_execution_intent(
            session_id=user["session_id"],
            signal_id=signal_b["signal_id"],
            venue_key="mock_perp",
            notional_wei="1000000000000000000",
            leverage_x=2,
        )

        self.worker.enqueue(
            session_id=user["session_id"],
            intent_id=intent_a["intent_id"],
            approved=True,
            max_attempts=3,
            idempotency_key="enqueue-conflict-1",
            now_ts=5100,
        )
        with self.assertRaises(DomainError) as ctx:
            self.worker.enqueue(
                session_id=user["session_id"],
                intent_id=intent_b["intent_id"],
                approved=True,
                max_attempts=3,
                idempotency_key="enqueue-conflict-1",
                now_ts=5102,
            )
        self.assertEqual("idempotency_conflict", ctx.exception.code)


if __name__ == "__main__":
    unittest.main()
