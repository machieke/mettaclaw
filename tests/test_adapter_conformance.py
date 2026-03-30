import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from omegaclaw_aaas.adapters.evm_perp import EvmPerpAdapter
from omegaclaw_aaas.adapters.mock import MockVenueAdapter


class AdapterConformanceTest(unittest.TestCase):
    def _assert_capability_matrix(self, capabilities):
        for key in ("supports_simulation", "supports_positions", "supports_account_state", "supports_submit"):
            self.assertIn(key, capabilities)
            self.assertIsInstance(capabilities[key], bool)

    def _assert_common_adapter_contract(self, adapter):
        metadata = adapter.fetch_market_metadata("eth-usd")
        self.assertIsInstance(metadata, dict)
        self.assertIn("instrument", metadata)

        positions = adapter.fetch_open_positions("0xabc")
        self.assertIsInstance(positions, list)

        account_state = adapter.fetch_account_state("0xabc")
        self.assertIsInstance(account_state, dict)

        precheck = adapter.simulate_or_prevalidate_order(
            {
                "instrument": "ETH-USD",
                "side": "long",
                "notional_wei": "1000000000000000000",
                "leverage_x": 2,
            }
        )
        self.assertIsInstance(precheck, dict)
        self.assertIn("ok", precheck)

        execution_payload = adapter.create_execution_payload(
            {
                "instrument": "ETH-USD",
                "side": "long",
                "notional_wei": "1000000000000000000",
                "leverage_x": 2,
            }
        )
        self.assertIsInstance(execution_payload, dict)

        parsed = adapter.parse_execution_result({})
        self.assertIsInstance(parsed, dict)
        self.assertIn("ok", parsed)

        normalized = adapter.normalize_error(RuntimeError("boom"))
        self.assertIsInstance(normalized, dict)
        self.assertIn("error_code", normalized)
        self.assertIn("error_message", normalized)

        self._assert_capability_matrix(adapter.capability_matrix())
        return execution_payload

    def test_mock_adapter_conformance(self):
        adapter = MockVenueAdapter("mock_perp")
        execution_payload = self._assert_common_adapter_contract(adapter)

        submit_response = adapter.submit_order_or_signing_request(execution_payload)
        self.assertIsInstance(submit_response, dict)
        self.assertEqual("submitted", submit_response["status"])

        parsed = adapter.parse_execution_result(submit_response)
        self.assertTrue(parsed["ok"])
        self.assertEqual("executed", parsed["status"])

    def test_evm_adapter_conformance(self):
        adapter = EvmPerpAdapter(protocol="gmx", collateral_symbol="USDC", default_slippage_bps=50)
        self._assert_common_adapter_contract(adapter)

        parsed_ok = adapter.parse_execution_result(
            {
                "status": "submitted",
                "tx_hash": "0x" + "1" * 64,
                "mode": "paper",
            }
        )
        self.assertTrue(parsed_ok["ok"])
        self.assertEqual("executed", parsed_ok["status"])

        parsed_bad = adapter.parse_execution_result({"status": "submitted", "tx_hash": "bad"})
        self.assertFalse(parsed_bad["ok"])
        self.assertEqual("invalid_tx_hash", parsed_bad["error_code"])


if __name__ == "__main__":
    unittest.main()
