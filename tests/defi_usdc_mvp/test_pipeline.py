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


FIXTURE_DIR = ROOT / "fixtures" / "defi_usdc_mvp"
CONFIG_PATH = FIXTURE_DIR / "policy_config.json"


class USDCMvpPipelineTests(unittest.TestCase):
    def test_emit_fixture_emits_intent(self):
        out = run_dry_run_from_fixture(
            str(FIXTURE_DIR / "scenario_emit_migrate.json"),
            config_path=str(CONFIG_PATH),
        )
        self.assertTrue(out["trace_valid"])
        self.assertTrue(out["decision"]["allowed"])
        self.assertEqual(out["decision"]["decision_code"], "EMIT_INTENT_APPROVED")
        self.assertIsNotNone(out["execution"])
        self.assertEqual(out["execution"]["status"], "simulated")

    def test_notional_fixture_denies_policy(self):
        out = run_dry_run_from_fixture(
            str(FIXTURE_DIR / "scenario_deny_policy.json"),
            config_path=str(CONFIG_PATH),
        )
        self.assertTrue(out["trace_valid"])
        self.assertFalse(out["decision"]["allowed"])
        self.assertEqual(out["decision"]["decision_code"], "DENY_POLICY_NOTIONAL_LIMIT")
        self.assertIsNone(out["execution"])

    def test_manual_approval_fixture_requires_approval(self):
        out = run_dry_run_from_fixture(
            str(FIXTURE_DIR / "scenario_manual_approval.json"),
            config_path=str(CONFIG_PATH),
        )
        self.assertTrue(out["trace_valid"])
        self.assertFalse(out["decision"]["allowed"])
        self.assertEqual(out["decision"]["decision_code"], "REQUIRE_MANUAL_APPROVAL")
        self.assertTrue(out["decision"]["requires_manual_approval"])
        self.assertIsNone(out["execution"])

    def test_bridge_risk_fixture_denies_policy(self):
        out = run_dry_run_from_fixture(
            str(FIXTURE_DIR / "scenario_bridge_risk_deny.json"),
            config_path=str(CONFIG_PATH),
        )
        self.assertTrue(out["trace_valid"])
        self.assertFalse(out["decision"]["allowed"])
        self.assertEqual(out["decision"]["decision_code"], "DENY_POLICY_BRIDGE_RISK")
        self.assertFalse(out["decision"]["checks"]["bridge_risk_ok"])
        self.assertIsNone(out["execution"])

    def test_stale_facts_are_removed(self):
        fixture_path = FIXTURE_DIR / "scenario_emit_migrate.json"
        out = run_dry_run_from_fixture(str(fixture_path), config_path=str(CONFIG_PATH))
        self.assertEqual(out["metadata"]["fact_count_total"], 11)
        self.assertEqual(out["metadata"]["fact_count_active"], 11)

        # Change now far enough to force staleness and verify active facts drop.
        # This reuses the same fixture data and only moves runtime time reference.
        payload = json.loads(fixture_path.read_text(encoding="utf-8"))
        payload["now"] = int(payload["now"]) + 10_000
        temp_path = ROOT / "fixtures" / "defi_usdc_mvp" / "_tmp_stale_test.json"
        temp_path.write_text(json.dumps(payload), encoding="utf-8")
        try:
            stale_out = run_dry_run_from_fixture(str(temp_path), config_path=str(CONFIG_PATH))
            self.assertLess(stale_out["metadata"]["fact_count_active"], stale_out["metadata"]["fact_count_total"])
        finally:
            if temp_path.exists():
                temp_path.unlink()

    def test_ambiguous_belief_is_denied_when_other_thresholds_are_relaxed(self):
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        cfg["belief_thresholds"]["theta_rebalance"] = 0.50
        cfg["belief_thresholds"]["theta_yield"] = 0.40
        cfg["belief_thresholds"]["theta_edge_bps"] = -100.0

        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as handle:
            handle.write(json.dumps(cfg))
            temp_cfg_path = Path(handle.name)

        try:
            out = run_dry_run_from_fixture(
                str(FIXTURE_DIR / "scenario_ambiguous_belief.json"),
                config_path=str(temp_cfg_path),
            )
            self.assertFalse(out["decision"]["allowed"])
            self.assertEqual(out["decision"]["decision_code"], "DENY_BELIEF_CONTRADICTION_AMBIGUOUS")
            self.assertTrue(out["decision"]["checks"]["edge_threshold"])
            self.assertTrue(out["decision"]["checks"]["yield_threshold"])
            self.assertTrue(out["decision"]["checks"]["rebalance_threshold"])
            self.assertFalse(out["decision"]["checks"]["contradiction_clear"])
        finally:
            if temp_cfg_path.exists():
                temp_cfg_path.unlink()


if __name__ == "__main__":
    unittest.main(verbosity=2)
