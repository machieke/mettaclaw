import json
import os
import sys
import unittest


ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from channels import evmtrade  # noqa: E402


class EvmTradeTest(unittest.TestCase):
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
        os.environ["DYDX_MAX_NOTIONAL_USD"] = "10000"
        evmtrade._intents.clear()
        evmtrade._trade_timestamps.clear()

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._env_backup)
        evmtrade._intents.clear()
        evmtrade._trade_timestamps.clear()

    def _decode(self, payload):
        return json.loads(payload)

    def test_gmx_prepare_and_confirm_paper(self):
        prepared = self._decode(
            evmtrade.gmx_prepare_order("ETH-USD", "long", "USDC", "1000000", "5", "50")
        )
        self.assertTrue(prepared["ok"])
        intent_id = prepared["intent_id"]

        confirmed = self._decode(evmtrade.perp_confirm_intent(intent_id))
        self.assertTrue(confirmed["ok"])
        self.assertEqual("paper", confirmed["mode"])
        self.assertEqual("executed_paper_perp", confirmed["status"])

    def test_gains_prepare_rejects_excess_leverage(self):
        result = self._decode(
            evmtrade.gains_prepare_trade("ETHUSD", "long", "USDC", "1000000", "999", "50")
        )
        self.assertFalse(result["ok"])
        self.assertEqual("invalid_leverage", result["error"])

    def test_dydx_prepare_enforces_notional_limit(self):
        result = self._decode(evmtrade.dydx_prepare_order("BTC-USD", "buy", "2", "10000", "50"))
        self.assertFalse(result["ok"])
        self.assertEqual("max_notional_exceeded", result["error"])

    def test_perp_live_requires_adapter(self):
        prepared = self._decode(
            evmtrade.gmx_prepare_order("ETH-USD", "long", "USDC", "1000000", "5", "50")
        )
        self.assertTrue(prepared["ok"])
        os.environ["EVM_MODE"] = "live"
        result = self._decode(evmtrade.perp_confirm_intent(prepared["intent_id"]))
        self.assertFalse(result["ok"])
        self.assertEqual("live_confirm_failed", result["error"])


if __name__ == "__main__":
    unittest.main()
