import json
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from defi_usdc_mvp.pipeline import run_dry_run_from_fixture
from defi_usdc_mvp.schemas import (
    validate_config_payload,
    validate_fixture_payload,
    validate_live_sources_payload,
)


FIXTURE_DIR = ROOT / "fixtures" / "defi_usdc_mvp"
CONFIG_PATH = FIXTURE_DIR / "policy_config.json"
LIVE_CONFIG_PATH = FIXTURE_DIR / "live_sources_config.example.json"
LIVE_CONFIG_CANARY_RISK_PATH = FIXTURE_DIR / "live_sources_config.canary_real_apy_risk.json"


class USDCMvpSchemaValidationTests(unittest.TestCase):
    def test_valid_config_passes(self):
        payload = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        errors = validate_config_payload(
            {
                "policy": {
                    "allowed_protocols": payload["policy"]["allowed_protocols"],
                    "allowed_chains": payload["policy"]["allowed_chains"],
                    "max_notional_usd": payload["policy"]["max_notional_usd"],
                    "max_slippage_bps": payload["policy"]["max_slippage_bps"],
                    "max_gas_to_notional_bps": payload["policy"]["max_gas_to_notional_bps"],
                    "max_bridge_risk": payload["policy"]["max_bridge_risk"],
                    "min_router_trust": payload["policy"]["min_router_trust"],
                    "max_protocol_data_stale": payload["policy"]["max_protocol_data_stale"],
                    "manual_approval_threshold": payload["policy"]["manual_approval_threshold"],
                    "action_policies": payload["policy"]["action_policies"],
                },
                "belief_thresholds": payload["belief_thresholds"],
                "intent": {"valid_for_seconds": 600},
            }
        )
        self.assertEqual(errors, [])

    def test_invalid_fixture_is_rejected(self):
        invalid_fixture = {"context": {}, "facts": [{}], "now": "bad-ts"}
        errors = validate_fixture_payload(invalid_fixture)
        self.assertTrue(errors)

        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as handle:
            handle.write(json.dumps(invalid_fixture))
            temp_path = Path(handle.name)

        try:
            with self.assertRaises(ValueError):
                run_dry_run_from_fixture(str(temp_path), config_path=str(CONFIG_PATH))
        finally:
            if temp_path.exists():
                temp_path.unlink()

    def test_valid_live_sources_config_passes(self):
        payload = json.loads(LIVE_CONFIG_PATH.read_text(encoding="utf-8"))
        errors = validate_live_sources_payload(payload)
        self.assertEqual(errors, [])

    def test_valid_live_sources_dynamic_risk_config_passes(self):
        payload = json.loads(LIVE_CONFIG_CANARY_RISK_PATH.read_text(encoding="utf-8"))
        errors = validate_live_sources_payload(payload)
        self.assertEqual(errors, [])

    def test_invalid_live_sources_config_is_rejected(self):
        invalid = {
            "sources": {
                "apy_primary": {
                    "adapter": "apy",
                    "enabled": True,
                    "url": "",
                }
            }
        }
        errors = validate_live_sources_payload(invalid)
        self.assertTrue(errors)

    def test_composite_risk_provider_schema_passes_without_url(self):
        payload = {
            "sources": {
                "risk_primary": {
                    "adapter": "risk",
                    "provider": "composite_live",
                    "enabled": True,
                    "protocol_meta_url_template": "https://api.llama.fi/protocol/{protocol_slug}",
                    "l2beat_scaling_summary_url": "https://l2beat.com/api/scaling/summary",
                }
            }
        }
        errors = validate_live_sources_payload(payload)
        self.assertEqual(errors, [])

    def test_composite_risk_provider_requires_templates(self):
        payload = {
            "sources": {
                "risk_primary": {
                    "adapter": "risk",
                    "provider": "composite_live",
                    "enabled": True,
                }
            }
        }
        errors = validate_live_sources_payload(payload)
        self.assertTrue(errors)


if __name__ == "__main__":
    unittest.main(verbosity=2)
