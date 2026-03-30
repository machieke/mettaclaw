import os
import sys
import time
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from omegaclaw_aaas.adapters.mock import MockVenueAdapter
from omegaclaw_aaas.config import AppConfig
from omegaclaw_aaas.errors import DomainError
from omegaclaw_aaas.service import OmegaClawService


class OmegaClawAaasTest(unittest.TestCase):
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

    def _wallet(self, suffix: str):
        return "0x" + suffix.rjust(40, "0")

    def _connect_and_subscribe(self, wallet_suffix: str, plan_id: str):
        conn = self.service.connect_wallet(self._wallet(wallet_suffix))
        session = conn["session"]
        sub = self.service.record_subscription(
            wallet_address=session["wallet_address"],
            plan_id=plan_id,
            tx_hash="0x" + wallet_suffix.rjust(64, "a"),
            event_type="purchase",
        )
        return session, sub

    def _generate_signal(self, venue="mock_perp", instrument="ETH-USD", p1=100.0, p2=102.0, ts=1000):
        self.service.ingest_and_generate_signal(venue, instrument, p1, timestamp=ts)
        signal = self.service.ingest_and_generate_signal(venue, instrument, p2, timestamp=ts + 1)
        self.assertIsNotNone(signal)
        return signal

    def test_phase1_wallet_auth_and_entitlement_sync(self):
        session, sub = self._connect_and_subscribe("1", "basic-monthly")
        self.assertTrue(session["session_id"])
        self.assertEqual("active", sub["entitlement"]["status"])
        self.assertEqual("basic", sub["entitlement"]["tier"])

    def test_phase2_signal_pipeline_and_queryable_history(self):
        session, _ = self._connect_and_subscribe("2", "pro-monthly")
        signal = self._generate_signal(p1=100.0, p2=101.0)
        self.assertIn(signal["direction"], ("long", "short", "flat"))
        self.assertIn("strategy_id", signal)

        feed = self.service.signal_feed(session["session_id"], now_ts=2000)
        self.assertGreaterEqual(len(feed["signals"]), 1)

        history = self.service.signals.query_signals(
            strategy_id=signal["strategy_id"],
            instrument="ETH-USD",
            start_ts=900,
            end_ts=2100,
        )
        self.assertGreaterEqual(len(history), 1)

    def test_phase3_tier_gating_enforced(self):
        basic_session, _ = self._connect_and_subscribe("3", "basic-monthly")
        pro_session, _ = self._connect_and_subscribe("4", "pro-monthly")

        signal = self._generate_signal(p1=100.0, p2=100.2, ts=2000)  # ~0.2% move => pro tier visibility
        self.assertEqual("pro", signal["subscription_tier_visibility"])

        basic_feed = self.service.signal_feed(basic_session["session_id"], now_ts=5000)
        pro_feed = self.service.signal_feed(pro_session["session_id"], now_ts=5000)

        basic_signal_ids = {item["signal_id"] for item in basic_feed["signals"]}
        pro_signal_ids = {item["signal_id"] for item in pro_feed["signals"]}

        self.assertNotIn(signal["signal_id"], basic_signal_ids)
        self.assertIn(signal["signal_id"], pro_signal_ids)

    def test_phase4_adapter_framework_and_normalized_failures(self):
        pro_session, _ = self._connect_and_subscribe("5", "pro-monthly")
        signal = self._generate_signal(ts=3000)

        failing = MockVenueAdapter("mock_fail", fail_on_submit=True)
        self.service.adapters.register(failing)
        self.service.execution.upsert_venue("mock_fail", "Mock Failing Venue", failing.capability_matrix(), enabled=True)

        intent = self.service.create_execution_intent(
            pro_session["session_id"],
            signal["signal_id"],
            "mock_fail",
            notional_wei="1000000000000000000",
            leverage_x=2,
        )
        self.assertEqual("ready", intent["status"])

        with self.assertRaises(DomainError) as ctx:
            self.service.execute_intent(pro_session["session_id"], intent["intent_id"], approved=True)
        self.assertEqual("adapter_error", ctx.exception.code)

    def test_phase5_assisted_execution_success_and_tracking(self):
        pro_session, _ = self._connect_and_subscribe("6", "pro-monthly")
        signal = self._generate_signal(ts=4000)

        intent = self.service.create_execution_intent(
            pro_session["session_id"],
            signal["signal_id"],
            "mock_perp",
            notional_wei="1000000000000000000",
            leverage_x=3,
        )
        executed = self.service.execute_intent(
            pro_session["session_id"],
            intent["intent_id"],
            approved=True,
        )
        self.assertEqual("executed", executed["status"])
        self.assertTrue(executed["execution_result"]["ok"])

        history = self.service.execution_history(pro_session["session_id"])
        self.assertGreaterEqual(len(history), 1)
        self.assertGreaterEqual(len(history[0]["attempts"]), 1)

    def test_phase6_risk_engine_denial(self):
        pro_session, _ = self._connect_and_subscribe("7", "pro-monthly")
        signal = self._generate_signal(ts=5000)

        self.service.risk.set_policy("policy-max-leverage", {"max_leverage_x": 1}, enabled=True)
        with self.assertRaises(DomainError) as ctx:
            self.service.create_execution_intent(
                pro_session["session_id"],
                signal["signal_id"],
                "mock_perp",
                notional_wei="1000000000000000000",
                leverage_x=5,
            )
        self.assertEqual("risk_denied", ctx.exception.code)
        self.assertIn("max_leverage_exceeded", ctx.exception.details["codes"])

    def test_phase8_audit_trace_lineage(self):
        trace_id = "trace-omega-1"
        pro_session, _ = self._connect_and_subscribe("8", "pro-monthly")
        signal = self._generate_signal(ts=6000)

        intent = self.service.create_execution_intent(
            pro_session["session_id"],
            signal["signal_id"],
            "mock_perp",
            notional_wei="1000000000000000000",
            leverage_x=2,
            trace_id=trace_id,
        )
        self.service.execute_intent(
            pro_session["session_id"],
            intent["intent_id"],
            approved=True,
            trace_id=trace_id,
        )

        events = self.service.trace_events(trace_id)
        event_types = [item["event_type"] for item in events]
        self.assertIn("execution.intent_created", event_types)
        self.assertIn("execution.attempt_completed", event_types)
        self.assertIn("risk.evaluated", event_types)

    def test_phase9_admin_kill_switch(self):
        admin_session, _ = self._connect_and_subscribe("9", "premium-monthly")
        self.service.grant_admin_from_session(admin_session["session_id"], role="owner")

        pro_session, _ = self._connect_and_subscribe("10", "pro-monthly")
        signal = self._generate_signal(ts=7000)

        self.service.set_execution_enabled(admin_session["session_id"], False)
        with self.assertRaises(DomainError) as ctx:
            self.service.create_execution_intent(
                pro_session["session_id"],
                signal["signal_id"],
                "mock_perp",
                notional_wei="1000000000000000000",
                leverage_x=2,
            )
        self.assertEqual("execution_disabled", ctx.exception.code)

        self.service.set_execution_enabled(admin_session["session_id"], True)
        intent = self.service.create_execution_intent(
            pro_session["session_id"],
            signal["signal_id"],
            "mock_perp",
            notional_wei="1000000000000000000",
            leverage_x=2,
        )
        self.assertEqual("ready", intent["status"])


if __name__ == "__main__":
    unittest.main()
