import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from defi_usdc_mvp.adapters import APYAdapter, BridgeAdapter, GasAdapter, QuoteAdapter, RiskAdapter


class FakeHTTPClient:
    def __init__(self, responses):
        self.responses = dict(responses)

    def get_json(self, url, **kwargs):
        payload = self.responses.get(url)
        if isinstance(payload, Exception):
            raise payload
        if payload is None:
            raise RuntimeError(f"no fake response for {url}")
        return payload


CONTEXT = {
    "source_protocol": "compound-v3",
    "target_protocol": "aave-v3",
    "chain": "base",
    "amount_usd": 7000,
    "route_id": "uniswap-v3:USDC/DAI:0.01%",
    "session_id": "session-live-test",
    "position_id": "position-42",
    "requires_bridge": False,
}


class LiveAdapterTests(unittest.TestCase):
    def test_apy_adapter_collects_source_and_target(self):
        client = FakeHTTPClient(
            {
                "https://test/apy": {
                    "pools": [
                        {"protocol": "compound-v3", "asset": "USDC", "chain": "base", "apy": 0.052},
                        {"protocol": "aave-v3", "asset": "USDC", "chain": "base", "apy": 0.20},
                        {"protocol": "other", "asset": "USDC", "chain": "base", "apy": 0.99},
                    ]
                }
            }
        )
        adapter = APYAdapter()
        facts = adapter.collect(
            context=CONTEXT,
            source_config={"url": "https://test/apy", "source_reliability": 0.9},
            http_client=client,
            now_unix_s=1712790000,
        )
        self.assertEqual(len(facts), 2)
        self.assertTrue(all(f["statement"]["predicate"] == "apy" for f in facts))

    def test_gas_adapter_uses_direct_usd(self):
        client = FakeHTTPClient({"https://test/gas": {"gas_cost_usd_estimate": 2.1}})
        adapter = GasAdapter()
        facts = adapter.collect(
            context=CONTEXT,
            source_config={"url": "https://test/gas"},
            http_client=client,
            now_unix_s=1712790000,
        )
        self.assertEqual(len(facts), 1)
        self.assertEqual(facts[0]["statement"]["predicate"], "gas_cost_usd_estimate")
        self.assertAlmostEqual(float(facts[0]["statement"]["args"][1]), 2.1, places=6)

    def test_gas_adapter_derives_usd_from_gwei(self):
        client = FakeHTTPClient(
            {
                "https://test/gas": {
                    "gas_gwei": 8.0,
                    "native_token_price_usd": 3500.0,
                }
            }
        )
        adapter = GasAdapter()
        facts = adapter.collect(
            context=CONTEXT,
            source_config={"url": "https://test/gas", "gas_units": 100_000},
            http_client=client,
            now_unix_s=1712790000,
        )
        self.assertAlmostEqual(float(facts[0]["statement"]["args"][1]), 2.8, places=6)

    def test_quote_adapter_emits_slippage_liquidity_and_router_trust(self):
        client = FakeHTTPClient(
            {
                "https://test/quote": {
                    "quotes": [
                        {
                            "route_id": CONTEXT["route_id"],
                            "slippage_bps": 5.0,
                            "pool_liquidity_usd": 18_000_000,
                            "router_output_trusted": 0.86,
                        }
                    ]
                }
            }
        )
        adapter = QuoteAdapter()
        facts = adapter.collect(
            context=CONTEXT,
            source_config={"url": "https://test/quote"},
            http_client=client,
            now_unix_s=1712790000,
        )
        predicates = sorted([f["statement"]["predicate"] for f in facts])
        self.assertEqual(predicates, ["pool_liquidity_usd", "router_output_trusted", "slippage_bps_estimate"])

    def test_risk_adapter_emits_required_adversarial_facts(self):
        client = FakeHTTPClient(
            {
                "https://test/risk": {
                    "protocol_scores": {"aave-v3": 0.91},
                    "positions": {"position-42": {"exit_feasible_score": 0.83}},
                    "protocol_data_stale": 0.12,
                    "router_output_trusted": 0.86,
                    "mev_risk_high": 0.20,
                    "execution_should_require_approval": 0.30,
                }
            }
        )
        adapter = RiskAdapter()
        facts = adapter.collect(
            context=CONTEXT,
            source_config={"url": "https://test/risk"},
            http_client=client,
            now_unix_s=1712790000,
        )
        predicates = sorted([f["statement"]["predicate"] for f in facts])
        self.assertEqual(
            predicates,
            [
                "execution_should_require_approval",
                "exit_feasible_score",
                "mev_risk_high",
                "protocol_data_stale",
                "protocol_safety_score",
                "router_output_trusted",
            ],
        )

    def test_risk_adapter_composite_live_provider_emits_dynamic_facts(self):
        client = FakeHTTPClient(
            {
                "https://api.llama.fi/protocol/aave-v3": {
                    "audits": 2,
                    "chainTvls": {
                        "Base": {
                            "tvl": [
                                {"date": 1712789900, "totalLiquidityUSD": 700_000_000},
                            ]
                        }
                    },
                },
                "https://api.llama.fi/protocol/compound-v3": {
                    "audits": 2,
                    "chainTvls": {
                        "Base": {
                            "tvl": [
                                {"date": 1712789900, "totalLiquidityUSD": 30_000_000},
                            ]
                        }
                    },
                },
                "https://l2beat.com/api/scaling/summary": {
                    "chart": {"syncedUntil": 1712789950},
                    "projects": {
                        "base": {
                            "stage": "Stage 1",
                            "risks": [
                                {"sentiment": "good"},
                                {"sentiment": "good"},
                                {"sentiment": "bad"},
                            ],
                        }
                    },
                },
                "https://status.circle.com/api/v2/status.json": {
                    "status": {"indicator": "none", "description": "All Systems Operational"},
                    "page": {"updated_at": "2024-04-10T20:00:00.000Z"},
                },
            }
        )
        adapter = RiskAdapter()
        facts = adapter.collect(
            context=CONTEXT,
            source_config={
                "provider": "composite_live",
                "protocol_meta_url_template": "https://api.llama.fi/protocol/{protocol_slug}",
                "protocol_slug_map": {
                    "aave-v3": "aave-v3",
                    "compound-v3": "compound-v3",
                },
                "l2beat_scaling_summary_url": "https://l2beat.com/api/scaling/summary",
                "status_page_url": "https://status.circle.com/api/v2/status.json",
                "max_age_seconds": 120000000,
                "source_reliability": 0.9,
            },
            http_client=client,
            now_unix_s=1712790000,
        )
        self.assertEqual(len(facts), 6)
        by_predicate = {fact["statement"]["predicate"]: float(fact["statement"]["args"][1]) for fact in facts}
        self.assertGreater(by_predicate["protocol_safety_score"], 0.6)
        self.assertGreater(by_predicate["exit_feasible_score"], 0.7)
        self.assertLess(by_predicate["protocol_data_stale"], 0.2)
        self.assertGreater(by_predicate["router_output_trusted"], 0.6)
        self.assertLess(by_predicate["mev_risk_high"], 0.6)
        self.assertGreaterEqual(by_predicate["execution_should_require_approval"], 0.0)
        self.assertLessEqual(by_predicate["execution_should_require_approval"], 1.0)

    def test_bridge_adapter_emits_bridge_risk(self):
        client = FakeHTTPClient(
            {
                "https://test/bridge": {
                    "routes": [
                        {
                            "route_id": CONTEXT["route_id"],
                            "bridge_risk_score": 0.20,
                        }
                    ]
                }
            }
        )
        adapter = BridgeAdapter()
        facts = adapter.collect(
            context=CONTEXT,
            source_config={"url": "https://test/bridge"},
            http_client=client,
            now_unix_s=1712790000,
        )
        self.assertEqual(len(facts), 1)
        self.assertEqual(facts[0]["statement"]["predicate"], "bridge_risk_score")
        self.assertAlmostEqual(float(facts[0]["statement"]["args"][1]), 0.20, places=6)

    def test_apy_adapter_defillama_mode_maps_percent_and_deduplicates(self):
        client = FakeHTTPClient(
            {
                "https://test/defillama/apy": {
                    "status": "success",
                    "data": [
                        {"project": "compound-v3", "symbol": "USDC", "chain": "Base", "apy": 2.9274},
                        {"project": "compound-v3", "symbol": "USDC", "chain": "Base", "apy": 0.0},
                        {"project": "aave-v3", "symbol": "USDC", "chain": "Base", "apy": 2.70149},
                        {"project": "aave-v3", "symbol": "SYRUPUSDC", "chain": "Base", "apy": 9.99},
                    ],
                }
            }
        )
        adapter = APYAdapter()
        facts = adapter.collect(
            context=CONTEXT,
            source_config={
                "url": "https://test/defillama/apy",
                "provider": "defillama_yields",
                "apy_is_percent": True,
            },
            http_client=client,
            now_unix_s=1712790000,
        )
        self.assertEqual(len(facts), 2)
        by_protocol = {fact["statement"]["args"][0]: float(fact["statement"]["args"][3]) for fact in facts}
        self.assertAlmostEqual(by_protocol["compound-v3"], 0.029274, places=6)
        self.assertAlmostEqual(by_protocol["aave-v3"], 0.0270149, places=6)


if __name__ == "__main__":
    unittest.main(verbosity=2)
