import json
import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from apps.api.server import OmegaApiApp
from omegaclaw_aaas.config import AppConfig
from omegaclaw_aaas.service import OmegaClawService


class OmegaApiAppTest(unittest.TestCase):
    def setUp(self):
        self.app = OmegaApiApp()

    def tearDown(self):
        self.app.close()

    def _post(self, path, payload):
        status, _, raw = self.app.dispatch("POST", path, json.dumps(payload).encode("utf-8"))
        return status, json.loads(raw.decode("utf-8"))

    def _get(self, path):
        status, _, raw = self.app.dispatch("GET", path, b"")
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except Exception:
            parsed = None
        return status, parsed, raw

    def test_health_and_root_page(self):
        status, payload, _ = self._get("/health")
        self.assertEqual(200, status)
        self.assertTrue(payload["ok"])

        status, payload, raw = self._get("/")
        self.assertEqual(200, status)
        self.assertIsNone(payload)
        self.assertIn(b"OmegaClaw AaaS Console", raw)

    def test_subscription_status_without_entitlement(self):
        status, wallet = self._post(
            "/wallet/connect",
            {"wallet_address": "0x000000000000000000000000000000000000001c"},
        )
        self.assertEqual(200, status)
        session_id = wallet["data"]["session"]["session_id"]

        status, sub_status, _ = self._get("/subscription/status?session_id={}".format(session_id))
        self.assertEqual(200, status)
        self.assertTrue(sub_status["ok"])
        self.assertIsNone(sub_status["data"]["entitlement"])
        self.assertIsNone(sub_status["data"]["plan"])

    def test_end_to_end_http_flow(self):
        status, wallet = self._post(
            "/wallet/connect",
            {"wallet_address": "0x00000000000000000000000000000000000000bb"},
        )
        self.assertEqual(200, status)
        self.assertTrue(wallet["ok"])
        session_id = wallet["data"]["session"]["session_id"]
        wallet_address = wallet["data"]["session"]["wallet_address"]

        status, sub = self._post(
            "/subscription/record",
            {
                "wallet_address": wallet_address,
                "plan_id": "pro-monthly",
                "tx_hash": "0x" + "a" * 64,
                "event_type": "purchase",
            },
        )
        self.assertEqual(200, status)
        self.assertTrue(sub["ok"])

        status, sub_status, _ = self._get("/subscription/status?session_id={}".format(session_id))
        self.assertEqual(200, status)
        self.assertTrue(sub_status["ok"])
        self.assertEqual("active", sub_status["data"]["entitlement"]["status"])
        self.assertEqual("pro", sub_status["data"]["entitlement"]["tier"])

        status, grant = self._post(
            "/admin/grant",
            {
                "session_id": session_id,
                "role": "owner",
            },
        )
        self.assertEqual(200, status)
        self.assertTrue(grant["ok"])

        status, reg = self._post(
            "/admin/register-evm-adapter",
            {
                "session_id": session_id,
                "protocol": "gmx",
                "collateral_symbol": "USDC",
                "default_slippage_bps": 50,
                "enabled": True,
            },
        )
        self.assertEqual(200, status)
        self.assertTrue(reg["ok"])
        self.assertEqual("evm_perp", reg["data"]["venue_key"])

        self._post(
            "/signals/ingest",
            {
                "venue": "mock_perp",
                "instrument": "ETH-USD",
                "price": 100,
                "timestamp": 1000,
            },
        )
        status, signal = self._post(
            "/signals/ingest",
            {
                "venue": "mock_perp",
                "instrument": "ETH-USD",
                "price": 102,
                "timestamp": 1001,
            },
        )
        self.assertEqual(200, status)
        self.assertTrue(signal["ok"])
        signal_id = signal["data"]["signal_id"]

        status, feed, _ = self._get("/signals/feed?session_id={}&limit=5".format(session_id))
        self.assertEqual(200, status)
        self.assertTrue(feed["ok"])
        self.assertGreaterEqual(len(feed["data"]["signals"]), 1)

        status, detail, _ = self._get(
            "/signals/detail?session_id={}&signal_id={}".format(session_id, signal_id)
        )
        self.assertEqual(200, status)
        self.assertTrue(detail["ok"])
        self.assertEqual(signal_id, detail["data"]["signal"]["signal_id"])

        status, synced = self._post(
            "/positions/sync",
            {
                "session_id": session_id,
                "venue_key": "mock_perp",
            },
        )
        self.assertEqual(200, status)
        self.assertTrue(synced["ok"])
        self.assertEqual("mock_perp", synced["data"]["venues"][0]["venue_key"])

        status, positions, _ = self._get("/positions?session_id={}&venue_key=mock_perp&limit=10".format(session_id))
        self.assertEqual(200, status)
        self.assertTrue(positions["ok"])
        self.assertEqual([], positions["data"])

        status, acct, _ = self._get("/account/state?session_id={}&venue_key=mock_perp".format(session_id))
        self.assertEqual(200, status)
        self.assertTrue(acct["ok"])
        self.assertEqual("mock_perp", acct["data"]["states"][0]["venue_key"])
        self.assertIn("equity_usd", acct["data"]["states"][0]["account_state"])

        status, intent = self._post(
            "/execution/intents",
            {
                "session_id": session_id,
                "signal_id": signal_id,
                "venue_key": "mock_perp",
                "notional_wei": "1000000000000000000",
                "leverage_x": 2,
            },
        )
        self.assertEqual(200, status)
        self.assertTrue(intent["ok"])
        intent_id = intent["data"]["intent_id"]

        status, queued = self._post(
            "/execution/enqueue",
            {
                "session_id": session_id,
                "intent_id": intent_id,
                "approved": True,
                "max_attempts": 3,
            },
        )
        self.assertEqual(200, status)
        self.assertTrue(queued["ok"])

        status, processed = self._post("/worker/execution/process", {"limit": 10})
        self.assertEqual(200, status)
        self.assertTrue(processed["ok"])
        self.assertEqual(1, processed["data"]["succeeded"])

        status, jobs, _ = self._get("/worker/execution/jobs?limit=5")
        self.assertEqual(200, status)
        self.assertTrue(jobs["ok"])
        self.assertGreaterEqual(len(jobs["data"]), 1)
        self.assertEqual("succeeded", jobs["data"][0]["status"])

    def test_automation_policy_flow(self):
        status, admin = self._post(
            "/wallet/connect",
            {"wallet_address": "0x00000000000000000000000000000000000000cc"},
        )
        self.assertEqual(200, status)
        admin_session = admin["data"]["session"]["session_id"]
        admin_wallet = admin["data"]["session"]["wallet_address"]
        self._post(
            "/subscription/record",
            {
                "wallet_address": admin_wallet,
                "plan_id": "premium-monthly",
                "tx_hash": "0x" + "b" * 64,
                "event_type": "purchase",
            },
        )
        self._post("/admin/grant", {"session_id": admin_session, "role": "owner"})

        status, trader = self._post(
            "/wallet/connect",
            {"wallet_address": "0x00000000000000000000000000000000000000dd"},
        )
        self.assertEqual(200, status)
        trader_session = trader["data"]["session"]["session_id"]
        trader_user = trader["data"]["session"]["user_id"]
        trader_wallet = trader["data"]["session"]["wallet_address"]
        self._post(
            "/subscription/record",
            {
                "wallet_address": trader_wallet,
                "plan_id": "pro-monthly",
                "tx_hash": "0x" + "c" * 64,
                "event_type": "purchase",
            },
        )

        self._post(
            "/signals/ingest",
            {"venue": "mock_perp", "instrument": "ETH-USD", "price": 100, "timestamp": 3000},
        )
        self._post(
            "/signals/ingest",
            {"venue": "mock_perp", "instrument": "ETH-USD", "price": 102, "timestamp": 3001},
        )

        status, policy = self._post(
            "/automation/policies/upsert",
            {
                "session_id": admin_session,
                "target_user_id": trader_user,
                "target_session_id": trader_session,
                "enabled": True,
                "min_confidence": 0.6,
                "allowed_tiers": ["pro", "premium"],
                "venue_key": "mock_perp",
                "max_notional_wei": "1000000000000000000",
                "leverage_x": 2,
            },
        )
        self.assertEqual(200, status)
        self.assertTrue(policy["ok"])

        status, listed, _ = self._get("/automation/policies?session_id={}&limit=10".format(admin_session))
        self.assertEqual(200, status)
        self.assertTrue(listed["ok"])
        self.assertGreaterEqual(len(listed["data"]), 1)

        status, auto = self._post(
            "/automation/run-auto-enqueue",
            {
                "session_id": admin_session,
                "policy_limit": 10,
                "signals_per_policy": 10,
                "max_attempts": 3,
            },
        )
        self.assertEqual(200, status)
        self.assertTrue(auto["ok"])
        self.assertGreaterEqual(auto["data"]["queued_jobs"], 1)

    def test_idempotency_keys_for_intent_and_enqueue(self):
        status, wallet = self._post(
            "/wallet/connect",
            {"wallet_address": "0x00000000000000000000000000000000000000de"},
        )
        self.assertEqual(200, status)
        session_id = wallet["data"]["session"]["session_id"]
        wallet_address = wallet["data"]["session"]["wallet_address"]

        self._post(
            "/subscription/record",
            {
                "wallet_address": wallet_address,
                "plan_id": "pro-monthly",
                "tx_hash": "0x" + "d" * 64,
                "event_type": "purchase",
            },
        )

        self._post(
            "/signals/ingest",
            {"venue": "mock_perp", "instrument": "ETH-USD", "price": 100, "timestamp": 7100},
        )
        status, signal1 = self._post(
            "/signals/ingest",
            {"venue": "mock_perp", "instrument": "ETH-USD", "price": 102, "timestamp": 7101},
        )
        self.assertEqual(200, status)
        signal_1_id = signal1["data"]["signal_id"]

        self._post(
            "/signals/ingest",
            {"venue": "mock_perp", "instrument": "ETH-USD", "price": 103, "timestamp": 7200},
        )
        status, signal2 = self._post(
            "/signals/ingest",
            {"venue": "mock_perp", "instrument": "ETH-USD", "price": 105, "timestamp": 7201},
        )
        self.assertEqual(200, status)
        signal_2_id = signal2["data"]["signal_id"]

        payload = {
            "session_id": session_id,
            "signal_id": signal_1_id,
            "venue_key": "mock_perp",
            "notional_wei": "1000000000000000000",
            "leverage_x": 2,
            "idempotency_key": "api-intent-idem-1",
        }
        status, first_intent = self._post("/execution/intents", payload)
        self.assertEqual(200, status)
        status, second_intent = self._post("/execution/intents", payload)
        self.assertEqual(200, status)
        self.assertEqual(first_intent["data"]["intent_id"], second_intent["data"]["intent_id"])

        conflict_payload = dict(payload)
        conflict_payload["notional_wei"] = "2000000000000000000"
        status, conflict = self._post("/execution/intents", conflict_payload)
        self.assertEqual(409, status)
        self.assertEqual("idempotency_conflict", conflict["error"])

        intent_1_id = first_intent["data"]["intent_id"]
        status, intent_2 = self._post(
            "/execution/intents",
            {
                "session_id": session_id,
                "signal_id": signal_2_id,
                "venue_key": "mock_perp",
                "notional_wei": "1000000000000000000",
                "leverage_x": 2,
            },
        )
        self.assertEqual(200, status)
        intent_2_id = intent_2["data"]["intent_id"]

        enqueue_payload = {
            "session_id": session_id,
            "intent_id": intent_1_id,
            "approved": True,
            "max_attempts": 3,
            "idempotency_key": "api-enqueue-idem-1",
        }
        status, first_job = self._post("/execution/enqueue", enqueue_payload)
        self.assertEqual(200, status)
        status, second_job = self._post("/execution/enqueue", enqueue_payload)
        self.assertEqual(200, status)
        self.assertEqual(first_job["data"]["job_id"], second_job["data"]["job_id"])

        enqueue_conflict = dict(enqueue_payload)
        enqueue_conflict["intent_id"] = intent_2_id
        status, enqueue_conflict_out = self._post("/execution/enqueue", enqueue_conflict)
        self.assertEqual(409, status)
        self.assertEqual("idempotency_conflict", enqueue_conflict_out["error"])

    def test_execution_intent_rate_limit_returns_429(self):
        self.app.close()
        service = OmegaClawService(
            AppConfig(
                database_path=":memory:",
                session_ttl_seconds=3600,
                challenge_ttl_seconds=300,
                default_subscription_days=30,
                entitlement_grace_seconds=3600,
                execution_intent_ttl_seconds=120,
                execution_intent_rate_limit_count=1,
                execution_intent_rate_limit_window_seconds=60,
                execution_enqueue_rate_limit_count=50,
                execution_enqueue_rate_limit_window_seconds=60,
            )
        )
        self.app = OmegaApiApp(service=service)

        status, wallet = self._post(
            "/wallet/connect",
            {"wallet_address": "0x00000000000000000000000000000000000000df"},
        )
        self.assertEqual(200, status)
        session_id = wallet["data"]["session"]["session_id"]
        wallet_address = wallet["data"]["session"]["wallet_address"]

        self._post(
            "/subscription/record",
            {
                "wallet_address": wallet_address,
                "plan_id": "pro-monthly",
                "tx_hash": "0x" + "7" * 64,
                "event_type": "purchase",
            },
        )

        self._post(
            "/signals/ingest",
            {"venue": "mock_perp", "instrument": "ETH-USD", "price": 100, "timestamp": 8100},
        )
        status, signal1 = self._post(
            "/signals/ingest",
            {"venue": "mock_perp", "instrument": "ETH-USD", "price": 102, "timestamp": 8101},
        )
        self.assertEqual(200, status)

        self._post(
            "/signals/ingest",
            {"venue": "mock_perp", "instrument": "ETH-USD", "price": 103, "timestamp": 8200},
        )
        status, signal2 = self._post(
            "/signals/ingest",
            {"venue": "mock_perp", "instrument": "ETH-USD", "price": 105, "timestamp": 8201},
        )
        self.assertEqual(200, status)

        status, first = self._post(
            "/execution/intents",
            {
                "session_id": session_id,
                "signal_id": signal1["data"]["signal_id"],
                "venue_key": "mock_perp",
                "notional_wei": "1000000000000000000",
                "leverage_x": 2,
            },
        )
        self.assertEqual(200, status)
        self.assertTrue(first["ok"])

        status, second = self._post(
            "/execution/intents",
            {
                "session_id": session_id,
                "signal_id": signal2["data"]["signal_id"],
                "venue_key": "mock_perp",
                "notional_wei": "1000000000000000000",
                "leverage_x": 2,
            },
        )
        self.assertEqual(429, status)
        self.assertEqual("rate_limited", second["error"])

    def test_wallet_connect_rate_limit_returns_429(self):
        self.app.close()
        service = OmegaClawService(
            AppConfig(
                database_path=":memory:",
                session_ttl_seconds=3600,
                challenge_ttl_seconds=300,
                default_subscription_days=30,
                entitlement_grace_seconds=3600,
                execution_intent_ttl_seconds=120,
                execution_intent_rate_limit_count=20,
                execution_intent_rate_limit_window_seconds=60,
                execution_enqueue_rate_limit_count=30,
                execution_enqueue_rate_limit_window_seconds=60,
                wallet_challenge_rate_limit_count=1,
                wallet_challenge_rate_limit_window_seconds=60,
            )
        )
        self.app = OmegaApiApp(service=service)

        payload = {"wallet_address": "0x0000000000000000000000000000000000000017"}
        status, first = self._post("/wallet/connect", payload)
        self.assertEqual(200, status)
        self.assertTrue(first["ok"])

        status, second = self._post("/wallet/connect", payload)
        self.assertEqual(429, status)
        self.assertEqual("rate_limited", second["error"])

    def test_risk_preset_api_flow(self):
        status, admin = self._post(
            "/wallet/connect",
            {"wallet_address": "0x00000000000000000000000000000000000000ee"},
        )
        self.assertEqual(200, status)
        admin_session = admin["data"]["session"]["session_id"]
        admin_wallet = admin["data"]["session"]["wallet_address"]
        self._post(
            "/subscription/record",
            {
                "wallet_address": admin_wallet,
                "plan_id": "premium-monthly",
                "tx_hash": "0x" + "e" * 64,
                "event_type": "purchase",
            },
        )
        self._post("/admin/grant", {"session_id": admin_session, "role": "owner"})

        status, user = self._post(
            "/wallet/connect",
            {"wallet_address": "0x00000000000000000000000000000000000000ff"},
        )
        self.assertEqual(200, status)
        user_session = user["data"]["session"]["session_id"]
        user_wallet = user["data"]["session"]["wallet_address"]
        user_id = user["data"]["session"]["user_id"]
        self._post(
            "/subscription/record",
            {
                "wallet_address": user_wallet,
                "plan_id": "pro-monthly",
                "tx_hash": "0x" + "f" * 64,
                "event_type": "purchase",
            },
        )

        status, preset = self._post(
            "/admin/risk-presets/upsert",
            {
                "session_id": admin_session,
                "preset_id": "safe-pro-api",
                "name": "Safe Pro API",
                "tier": "pro",
                "policy": {"max_leverage_x": 1},
                "enabled": True,
            },
        )
        self.assertEqual(200, status)
        self.assertTrue(preset["ok"])

        status, assign = self._post(
            "/admin/risk-presets/assign",
            {
                "session_id": admin_session,
                "target_user_id": user_id,
                "preset_id": "safe-pro-api",
            },
        )
        self.assertEqual(200, status)
        self.assertTrue(assign["ok"])

        status, active, _ = self._get("/risk/preset?session_id={}".format(user_session))
        self.assertEqual(200, status)
        self.assertTrue(active["ok"])
        self.assertEqual("safe-pro-api", active["data"]["preset_id"])

    def test_admin_subscription_plan_management_flow(self):
        status, admin = self._post(
            "/wallet/connect",
            {"wallet_address": "0x0000000000000000000000000000000000000011"},
        )
        self.assertEqual(200, status)
        admin_session = admin["data"]["session"]["session_id"]
        admin_wallet = admin["data"]["session"]["wallet_address"]
        self._post(
            "/subscription/record",
            {
                "wallet_address": admin_wallet,
                "plan_id": "premium-monthly",
                "tx_hash": "0x" + "1" * 64,
                "event_type": "purchase",
            },
        )
        self._post("/admin/grant", {"session_id": admin_session, "role": "owner"})

        status, plan = self._post(
            "/admin/subscription-plans/upsert",
            {
                "session_id": admin_session,
                "plan_id": "pro-weekly",
                "name": "Pro Weekly",
                "tier": "pro",
                "price_asi": "120",
                "period_days": 7,
                "signal_delay_seconds": 0,
                "features": ["signal_feed", "realtime_signals", "execution_assist"],
            },
        )
        self.assertEqual(200, status)
        self.assertTrue(plan["ok"])
        self.assertEqual("pro-weekly", plan["data"]["plan_id"])

        status, plans, _ = self._get("/admin/subscription-plans?session_id={}".format(admin_session))
        self.assertEqual(200, status)
        self.assertTrue(plans["ok"])
        plan_ids = {item["plan_id"] for item in plans["data"]}
        self.assertIn("pro-weekly", plan_ids)

    def test_admin_venue_and_strategy_toggle_flow(self):
        status, admin = self._post(
            "/wallet/connect",
            {"wallet_address": "0x0000000000000000000000000000000000000018"},
        )
        self.assertEqual(200, status)
        admin_session = admin["data"]["session"]["session_id"]
        admin_wallet = admin["data"]["session"]["wallet_address"]
        self._post(
            "/subscription/record",
            {
                "wallet_address": admin_wallet,
                "plan_id": "premium-monthly",
                "tx_hash": "0x" + "8" * 64,
                "event_type": "purchase",
            },
        )
        self._post("/admin/grant", {"session_id": admin_session, "role": "owner"})

        status, venues, _ = self._get("/admin/venues?session_id={}".format(admin_session))
        self.assertEqual(200, status)
        self.assertTrue(venues["ok"])
        venue_map = {row["venue_key"]: row for row in venues["data"]}
        self.assertIn("mock_perp", venue_map)
        self.assertTrue(venue_map["mock_perp"]["enabled"])

        status, toggled_venue = self._post(
            "/admin/venues/toggle",
            {
                "session_id": admin_session,
                "venue_key": "mock_perp",
                "enabled": False,
            },
        )
        self.assertEqual(200, status)
        self.assertTrue(toggled_venue["ok"])
        self.assertFalse(toggled_venue["data"]["enabled"])

        status, venues_after, _ = self._get("/admin/venues?session_id={}".format(admin_session))
        self.assertEqual(200, status)
        self.assertFalse({row["venue_key"]: row for row in venues_after["data"]}["mock_perp"]["enabled"])

        status, strategies, _ = self._get("/admin/strategies?session_id={}".format(admin_session))
        self.assertEqual(200, status)
        self.assertTrue(strategies["ok"])
        self.assertGreaterEqual(len(strategies["data"]), 1)
        strategy_id = strategies["data"][0]["strategy_id"]

        status, toggled_strategy = self._post(
            "/admin/strategies/toggle",
            {
                "session_id": admin_session,
                "strategy_id": strategy_id,
                "enabled": False,
            },
        )
        self.assertEqual(200, status)
        self.assertTrue(toggled_strategy["ok"])
        self.assertFalse(toggled_strategy["data"]["enabled"])

        status, strategies_after, _ = self._get("/admin/strategies?session_id={}".format(admin_session))
        self.assertEqual(200, status)
        strat_map = {row["strategy_id"]: row for row in strategies_after["data"]}
        self.assertFalse(strat_map[strategy_id]["enabled"])

    def test_admin_feature_flag_management_flow(self):
        status, admin = self._post(
            "/wallet/connect",
            {"wallet_address": "0x0000000000000000000000000000000000000019"},
        )
        self.assertEqual(200, status)
        admin_session = admin["data"]["session"]["session_id"]
        admin_wallet = admin["data"]["session"]["wallet_address"]
        self._post(
            "/subscription/record",
            {
                "wallet_address": admin_wallet,
                "plan_id": "premium-monthly",
                "tx_hash": "0x" + "9" * 64,
                "event_type": "purchase",
            },
        )
        self._post("/admin/grant", {"session_id": admin_session, "role": "owner"})

        status, set_flag = self._post(
            "/admin/feature-flags/set",
            {
                "session_id": admin_session,
                "key": "ops.test.flag",
                "enabled": True,
                "scope": "global",
                "description": "integration test flag",
            },
        )
        self.assertEqual(200, status)
        self.assertTrue(set_flag["ok"])
        self.assertEqual("ops.test.flag", set_flag["data"]["key"])
        self.assertTrue(set_flag["data"]["enabled"])

        status, flags, _ = self._get("/admin/feature-flags?session_id={}".format(admin_session))
        self.assertEqual(200, status)
        self.assertTrue(flags["ok"])
        flag_map = {row["key"]: row for row in flags["data"]}
        self.assertIn("ops.test.flag", flag_map)
        self.assertTrue(flag_map["ops.test.flag"]["enabled"])

    def test_admin_audit_inspection_flow(self):
        status, admin = self._post(
            "/wallet/connect",
            {"wallet_address": "0x000000000000000000000000000000000000001a"},
        )
        self.assertEqual(200, status)
        admin_session = admin["data"]["session"]["session_id"]
        admin_wallet = admin["data"]["session"]["wallet_address"]
        self._post(
            "/subscription/record",
            {
                "wallet_address": admin_wallet,
                "plan_id": "premium-monthly",
                "tx_hash": "0x" + "a" * 64,
                "event_type": "purchase",
            },
        )
        self._post("/admin/grant", {"session_id": admin_session, "role": "owner"})

        trace_id = "audit-trace-test-1"
        self.app.service.connect_wallet("0x000000000000000000000000000000000000001b", trace_id=trace_id)

        status, recent, _ = self._get("/admin/audit/recent?session_id={}&limit=10".format(admin_session))
        self.assertEqual(200, status)
        self.assertTrue(recent["ok"])
        self.assertGreaterEqual(len(recent["data"]), 1)

        status, by_trace, _ = self._get(
            "/admin/audit/trace?session_id={}&trace_id={}".format(admin_session, trace_id)
        )
        self.assertEqual(200, status)
        self.assertTrue(by_trace["ok"])
        self.assertGreaterEqual(len(by_trace["data"]), 1)
        trace_ids = {row["trace_id"] for row in by_trace["data"]}
        self.assertEqual({trace_id}, trace_ids)

    def test_admin_observability_summary_flow(self):
        status, admin = self._post(
            "/wallet/connect",
            {"wallet_address": "0x0000000000000000000000000000000000000012"},
        )
        self.assertEqual(200, status)
        admin_session = admin["data"]["session"]["session_id"]
        admin_wallet = admin["data"]["session"]["wallet_address"]
        self._post(
            "/subscription/record",
            {
                "wallet_address": admin_wallet,
                "plan_id": "premium-monthly",
                "tx_hash": "0x" + "2" * 64,
                "event_type": "purchase",
            },
        )
        self._post("/admin/grant", {"session_id": admin_session, "role": "owner"})

        status, trader = self._post(
            "/wallet/connect",
            {"wallet_address": "0x0000000000000000000000000000000000000013"},
        )
        self.assertEqual(200, status)
        trader_session = trader["data"]["session"]["session_id"]
        trader_wallet = trader["data"]["session"]["wallet_address"]
        self._post(
            "/subscription/record",
            {
                "wallet_address": trader_wallet,
                "plan_id": "pro-monthly",
                "tx_hash": "0x" + "3" * 64,
                "event_type": "purchase",
            },
        )

        self._post("/signals/ingest", {"venue": "mock_perp", "instrument": "ETH-USD", "price": 100})
        status, signal = self._post("/signals/ingest", {"venue": "mock_perp", "instrument": "ETH-USD", "price": 102})
        self.assertEqual(200, status)
        signal_id = signal["data"]["signal_id"]

        status, intent = self._post(
            "/execution/intents",
            {
                "session_id": trader_session,
                "signal_id": signal_id,
                "venue_key": "mock_perp",
                "notional_wei": "1000000000000000000",
                "leverage_x": 2,
            },
        )
        self.assertEqual(200, status)
        intent_id = intent["data"]["intent_id"]

        self._post(
            "/execution/enqueue",
            {
                "session_id": trader_session,
                "intent_id": intent_id,
                "approved": True,
                "max_attempts": 3,
            },
        )
        self._post("/worker/execution/process", {"limit": 10})

        status, summary, _ = self._get("/admin/observability/summary?session_id={}".format(admin_session))
        self.assertEqual(200, status)
        self.assertTrue(summary["ok"])
        data = summary["data"]
        self.assertGreaterEqual(data["users_total"], 2)
        self.assertGreaterEqual(data["active_entitlements"], 2)
        self.assertGreaterEqual(data["signals_24h"], 1)
        self.assertGreaterEqual(data["execution_intents_24h"], 1)
        self.assertGreaterEqual(data["attempts_executed_24h"], 1)

    def test_admin_shared_secret_hardening(self):
        self.app.close()
        service = OmegaClawService(
            AppConfig(
                database_path=":memory:",
                session_ttl_seconds=3600,
                challenge_ttl_seconds=300,
                default_subscription_days=30,
                entitlement_grace_seconds=3600,
                execution_intent_ttl_seconds=120,
                execution_intent_rate_limit_count=20,
                execution_intent_rate_limit_window_seconds=60,
                execution_enqueue_rate_limit_count=30,
                execution_enqueue_rate_limit_window_seconds=60,
                admin_shared_secret="secret-ops",
            )
        )
        self.app = OmegaApiApp(service=service)

        status, admin = self._post(
            "/wallet/connect",
            {"wallet_address": "0x0000000000000000000000000000000000000014"},
        )
        self.assertEqual(200, status)
        admin_session = admin["data"]["session"]["session_id"]
        admin_wallet = admin["data"]["session"]["wallet_address"]
        self._post(
            "/subscription/record",
            {
                "wallet_address": admin_wallet,
                "plan_id": "premium-monthly",
                "tx_hash": "0x" + "4" * 64,
                "event_type": "purchase",
            },
        )

        status, denied = self._post(
            "/admin/grant",
            {"session_id": admin_session, "role": "owner"},
        )
        self.assertEqual(401, status)
        self.assertEqual("admin_auth_failed", denied["error"])

        status, granted = self._post(
            "/admin/grant",
            {"session_id": admin_session, "role": "owner", "admin_token": "secret-ops"},
        )
        self.assertEqual(200, status)
        self.assertTrue(granted["ok"])

        status, blocked, _ = self._get("/admin/modes?session_id={}".format(admin_session))
        self.assertEqual(401, status)
        self.assertEqual("admin_auth_failed", blocked["error"])

        status, allowed, _ = self._get(
            "/admin/modes?session_id={}&admin_token=secret-ops".format(admin_session)
        )
        self.assertEqual(200, status)
        self.assertTrue(allowed["ok"])

    def test_admin_maintenance_cleanup_flow(self):
        status, admin = self._post(
            "/wallet/connect",
            {"wallet_address": "0x0000000000000000000000000000000000000015"},
        )
        self.assertEqual(200, status)
        admin_session = admin["data"]["session"]["session_id"]
        admin_wallet = admin["data"]["session"]["wallet_address"]
        self._post(
            "/subscription/record",
            {
                "wallet_address": admin_wallet,
                "plan_id": "premium-monthly",
                "tx_hash": "0x" + "5" * 64,
                "event_type": "purchase",
            },
        )
        self._post("/admin/grant", {"session_id": admin_session, "role": "owner"})

        db = self.app.service.db
        db.execute(
            """
            INSERT INTO idempotency_keys(operation,owner_id,idempotency_key,request_hash,response_json,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?)
            """,
            ("execution.intent.create", "u-old", "k-old", "h-old", "{\"ok\":true}", 100, 100),
        )
        db.execute(
            """
            INSERT INTO idempotency_keys(operation,owner_id,idempotency_key,request_hash,response_json,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?)
            """,
            ("execution.intent.create", "u-new", "k-new", "h-new", "{\"ok\":true}", 990000, 990000),
        )
        db.execute(
            """
            INSERT INTO rate_limit_counters(scope,actor_id,window_start,count,updated_at)
            VALUES(?,?,?,?,?)
            """,
            ("execution.intent.create", "a-old", 0, 1, 100),
        )
        db.execute(
            """
            INSERT INTO rate_limit_counters(scope,actor_id,window_start,count,updated_at)
            VALUES(?,?,?,?,?)
            """,
            ("execution.intent.create", "a-new", 0, 1, 990000),
        )
        db.execute(
            """
            INSERT INTO execution_jobs(
                job_id,session_id,intent_id,approved,status,attempts,max_attempts,next_run_at,last_error,created_at,updated_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
            """,
            ("job-old", "s-old", "i-old", 1, "dead", 1, 1, 100, "err", 100, 100),
        )
        db.execute(
            """
            INSERT INTO execution_jobs(
                job_id,session_id,intent_id,approved,status,attempts,max_attempts,next_run_at,last_error,created_at,updated_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
            """,
            ("job-new", "s-new", "i-new", 1, "dead", 1, 1, 990000, "err", 990000, 990000),
        )
        db.execute(
            """
            INSERT INTO execution_dead_letters(dead_id,job_id,session_id,intent_id,error_message,payload_json,created_at)
            VALUES(?,?,?,?,?,?,?)
            """,
            ("dead-old", "job-old", "s-old", "i-old", "old", "{\"x\":1}", 100),
        )
        db.execute(
            """
            INSERT INTO execution_dead_letters(dead_id,job_id,session_id,intent_id,error_message,payload_json,created_at)
            VALUES(?,?,?,?,?,?,?)
            """,
            ("dead-new", "job-new", "s-new", "i-new", "new", "{\"x\":1}", 990000),
        )

        status, cleaned = self._post(
            "/admin/maintenance/cleanup",
            {
                "session_id": admin_session,
                "now_ts": 1000000,
                "retention_days": 1,
            },
        )
        self.assertEqual(200, status)
        self.assertTrue(cleaned["ok"])
        self.assertEqual(1, cleaned["data"]["deleted_idempotency_keys"])
        self.assertEqual(1, cleaned["data"]["deleted_rate_limit_counters"])
        self.assertEqual(1, cleaned["data"]["deleted_dead_letters"])

        self.assertIsNone(
            db.query_one(
                "SELECT 1 FROM idempotency_keys WHERE owner_id = ? AND idempotency_key = ?",
                ("u-old", "k-old"),
            )
        )
        self.assertIsNotNone(
            db.query_one(
                "SELECT 1 FROM idempotency_keys WHERE owner_id = ? AND idempotency_key = ?",
                ("u-new", "k-new"),
            )
        )
        self.assertIsNone(db.query_one("SELECT 1 FROM execution_dead_letters WHERE dead_id = ?", ("dead-old",)))
        self.assertIsNotNone(db.query_one("SELECT 1 FROM execution_dead_letters WHERE dead_id = ?", ("dead-new",)))

    def test_admin_security_posture_flow(self):
        status, admin = self._post(
            "/wallet/connect",
            {"wallet_address": "0x0000000000000000000000000000000000000016"},
        )
        self.assertEqual(200, status)
        admin_session = admin["data"]["session"]["session_id"]
        admin_wallet = admin["data"]["session"]["wallet_address"]
        self._post(
            "/subscription/record",
            {
                "wallet_address": admin_wallet,
                "plan_id": "premium-monthly",
                "tx_hash": "0x" + "6" * 64,
                "event_type": "purchase",
            },
        )
        self._post("/admin/grant", {"session_id": admin_session, "role": "owner"})

        status, posture, _ = self._get("/admin/security/posture?session_id={}".format(admin_session))
        self.assertEqual(200, status)
        self.assertTrue(posture["ok"])
        data = posture["data"]
        self.assertIn("admin_shared_secret_required", data)
        self.assertIn("execution_intent_rate_limit", data)
        self.assertIn("execution_enqueue_rate_limit", data)
        self.assertTrue(data["idempotency_enabled"])

    def test_operating_modes_api_flow(self):
        status, admin = self._post(
            "/wallet/connect",
            {"wallet_address": "0x0000000000000000000000000000000000000009"},
        )
        self.assertEqual(200, status)
        admin_session = admin["data"]["session"]["session_id"]
        admin_wallet = admin["data"]["session"]["wallet_address"]
        self._post(
            "/subscription/record",
            {
                "wallet_address": admin_wallet,
                "plan_id": "premium-monthly",
                "tx_hash": "0x" + "9" * 64,
                "event_type": "purchase",
            },
        )
        self._post("/admin/grant", {"session_id": admin_session, "role": "owner"})

        status, sm = self._post(
            "/admin/modes/signals-only",
            {"session_id": admin_session, "enabled": True},
        )
        self.assertEqual(200, status)
        self.assertTrue(sm["ok"])
        self.assertTrue(sm["data"]["signals_only"])

        status, qm = self._post(
            "/admin/modes/queue-pause",
            {"session_id": admin_session, "enabled": True},
        )
        self.assertEqual(200, status)
        self.assertTrue(qm["ok"])
        self.assertTrue(qm["data"]["queue_paused"])

        status, ai = self._post(
            "/admin/modes/adapter-isolation",
            {"session_id": admin_session, "venue_key": "mock_perp", "enabled": True},
        )
        self.assertEqual(200, status)
        self.assertTrue(ai["ok"])
        self.assertIn("mock_perp", ai["data"]["isolated_adapters"])

        status, modes, _ = self._get("/admin/modes?session_id={}".format(admin_session))
        self.assertEqual(200, status)
        self.assertTrue(modes["ok"])
        self.assertTrue(modes["data"]["signals_only"])
        self.assertTrue(modes["data"]["queue_paused"])


if __name__ == "__main__":
    unittest.main()
