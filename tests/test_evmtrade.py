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
        os.environ["LENDING_MAX_SUPPLY_WEI"] = "1000000000000000000"
        os.environ["LENDING_MAX_BORROW_WEI"] = "1000000000000000000"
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

    def test_aave_supply_prepare_and_confirm_paper(self):
        prepared = self._decode(evmtrade.aave_prepare_supply("USDC", "1000000"))
        self.assertTrue(prepared["ok"])
        self.assertEqual("aave_supply", prepared["intent_kind"])

        confirmed = self._decode(evmtrade.lending_confirm_intent(prepared["intent_id"]))
        self.assertTrue(confirmed["ok"])
        self.assertEqual("paper", confirmed["mode"])
        self.assertEqual("executed_paper_lending", confirmed["status"])

    def test_aave_borrow_rejects_invalid_rate_mode(self):
        result = self._decode(evmtrade.aave_prepare_borrow("USDC", "1000000", "foo"))
        self.assertFalse(result["ok"])
        self.assertEqual("invalid_rate_mode", result["error"])

    def test_morpho_supply_requires_market_id(self):
        result = self._decode(evmtrade.morpho_prepare_supply("USDC", "1000000", ""))
        self.assertFalse(result["ok"])
        self.assertEqual("invalid_market_id", result["error"])

    def test_morpho_borrow_enforces_limit(self):
        os.environ["LENDING_MAX_BORROW_WEI"] = "500"
        result = self._decode(evmtrade.morpho_prepare_borrow("USDC", "1000", "market-1", "250"))
        self.assertFalse(result["ok"])
        self.assertEqual("max_borrow_exceeded", result["error"])

    def test_lending_confirm_rejects_perp_intent(self):
        prepared = self._decode(
            evmtrade.gmx_prepare_order("ETH-USD", "long", "USDC", "1000000", "5", "50")
        )
        self.assertTrue(prepared["ok"])
        result = self._decode(evmtrade.lending_confirm_intent(prepared["intent_id"]))
        self.assertFalse(result["ok"])
        self.assertEqual("wrong_intent_kind", result["error"])

    def test_hyperliquid_prepare_and_confirm_paper(self):
        prepared = self._decode(
            evmtrade.hyperliquid_prepare_order("ETH-USD", "long", "USDC", "1000000", "5", "50")
        )
        self.assertTrue(prepared["ok"])
        self.assertEqual("hyperliquid_order", prepared["intent_kind"])

        confirmed = self._decode(evmtrade.perp_confirm_intent(prepared["intent_id"]))
        self.assertTrue(confirmed["ok"])
        self.assertEqual("paper", confirmed["mode"])
        self.assertEqual("executed_paper_perp", confirmed["status"])

    def test_aster_prepare_rejects_excess_leverage(self):
        result = self._decode(
            evmtrade.aster_prepare_order("ETH-USD", "long", "USDC", "1000000", "999", "50")
        )
        self.assertFalse(result["ok"])
        self.assertEqual("invalid_leverage", result["error"])

    def test_lighter_prepare_enforces_notional_limit(self):
        result = self._decode(evmtrade.lighter_prepare_order("BTC-USD", "buy", "2", "10000", "50"))
        self.assertFalse(result["ok"])
        self.assertEqual("max_notional_exceeded", result["error"])


if __name__ == "__main__":
    unittest.main()
