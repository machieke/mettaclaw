import json
import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from channels import evmtrade
from omegaclaw_aaas.config import AppConfig
from omegaclaw_aaas.service import OmegaClawService


class OmegaClawEvmAdapterTest(unittest.TestCase):
    def setUp(self):
        self._env_backup = dict(os.environ)
        os.environ["EVM_ALLOWLIST_JSON"] = json.dumps(
            {
                "USDC": "0x0000000000000000000000000000000000000001",
                "WETH": "0x0000000000000000000000000000000000000002",
            }
        )
        os.environ["EVM_WALLET_ADDRESS"] = "0x00000000000000000000000000000000000000aa"
        os.environ["EVM_MODE"] = "paper"
        os.environ["EVM_CHAIN_ID"] = "42161"
        os.environ["EVM_MAX_TRADE_WEI"] = "1000000000000000000"
        os.environ["EVM_MAX_LEVERAGE_X"] = "25"
        os.environ["GMX_MAX_LEVERAGE_X"] = "25"
        evmtrade._intents.clear()
        evmtrade._trade_timestamps.clear()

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
        evmtrade._intents.clear()
        evmtrade._trade_timestamps.clear()
        os.environ.clear()
        os.environ.update(self._env_backup)

    def _wallet(self, suffix):
        return "0x" + str(suffix).rjust(40, "0")

    def _connect_and_subscribe(self, suffix, plan_id):
        conn = self.service.connect_wallet(self._wallet(suffix))
        session = conn["session"]
        self.service.record_subscription(
            wallet_address=session["wallet_address"],
            plan_id=plan_id,
            tx_hash="0x" + str(suffix).rjust(64, "a"),
            event_type="purchase",
        )
        return session

    def _generate_signal(self):
        self.service.ingest_and_generate_signal("mock_perp", "ETH-USD", 100.0, timestamp=1000)
        signal = self.service.ingest_and_generate_signal("mock_perp", "ETH-USD", 102.0, timestamp=1001)
        self.assertIsNotNone(signal)
        return signal

    def test_real_evm_adapter_integration_with_execution_service(self):
        admin = self._connect_and_subscribe("11", "premium-monthly")
        self.service.grant_admin_from_session(admin["session_id"], role="owner")

        reg = self.service.register_evm_adapter_from_session(
            session_id=admin["session_id"],
            protocol="gmx",
            collateral_symbol="USDC",
            default_slippage_bps=50,
            enabled=True,
        )
        self.assertEqual("evm_perp", reg["venue_key"])

        user = self._connect_and_subscribe("12", "pro-monthly")
        signal = self._generate_signal()

        intent = self.service.create_execution_intent(
            session_id=user["session_id"],
            signal_id=signal["signal_id"],
            venue_key="evm_perp",
            notional_wei="1000000",
            leverage_x=2,
        )
        self.assertEqual("ready", intent["status"])

        executed = self.service.execute_intent(
            session_id=user["session_id"],
            intent_id=intent["intent_id"],
            approved=True,
        )
        self.assertEqual("executed", executed["status"])
        self.assertTrue(executed["execution_result"]["ok"])
        self.assertEqual("paper", executed["execution_result"]["mode"])


if __name__ == "__main__":
    unittest.main()
