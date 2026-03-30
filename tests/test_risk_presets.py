import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from omegaclaw_aaas.config import AppConfig
from omegaclaw_aaas.errors import DomainError
from omegaclaw_aaas.service import OmegaClawService


class RiskPresetTest(unittest.TestCase):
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

    def _wallet(self, suffix):
        return "0x" + str(suffix).rjust(40, "0")

    def _connect_and_subscribe(self, suffix, plan_id):
        conn = self.service.connect_wallet(self._wallet(suffix))
        session = conn["session"]
        self.service.record_subscription(
            wallet_address=session["wallet_address"],
            plan_id=plan_id,
            tx_hash="0x" + str(suffix).rjust(64, "d"),
            event_type="purchase",
        )
        return session

    def _signal(self):
        self.service.ingest_and_generate_signal("mock_perp", "ETH-USD", 100.0, timestamp=1000)
        signal = self.service.ingest_and_generate_signal("mock_perp", "ETH-USD", 102.0, timestamp=1001)
        self.assertIsNotNone(signal)
        return signal

    def test_assigned_risk_preset_overrides_global_policy(self):
        admin = self._connect_and_subscribe("41", "premium-monthly")
        self.service.grant_admin_from_session(admin["session_id"], role="owner")

        user = self._connect_and_subscribe("42", "pro-monthly")
        signal = self._signal()

        self.service.upsert_risk_preset_from_session(
            session_id=admin["session_id"],
            preset_id="safe-pro",
            name="Safe Pro",
            tier="pro",
            policy={"max_leverage_x": 1, "confidence_floor": 0.6},
            enabled=True,
        )
        self.service.assign_risk_preset_from_session(
            session_id=admin["session_id"],
            target_user_id=user["user_id"],
            preset_id="safe-pro",
        )

        with self.assertRaises(DomainError) as ctx:
            self.service.create_execution_intent(
                session_id=user["session_id"],
                signal_id=signal["signal_id"],
                venue_key="mock_perp",
                notional_wei="1000000000000000000",
                leverage_x=2,
            )
        self.assertEqual("risk_denied", ctx.exception.code)
        self.assertIn("max_leverage_exceeded", ctx.exception.details["codes"])

        intent = self.service.create_execution_intent(
            session_id=user["session_id"],
            signal_id=signal["signal_id"],
            venue_key="mock_perp",
            notional_wei="1000000000000000000",
            leverage_x=1,
        )
        self.assertEqual("ready", intent["status"])


if __name__ == "__main__":
    unittest.main()
