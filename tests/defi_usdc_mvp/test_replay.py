import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from defi_usdc_mvp.replay import run_replay


FIXTURE_DIR = ROOT / "fixtures" / "defi_usdc_mvp"
CONFIG_PATH = FIXTURE_DIR / "policy_config.json"


class USDCMvpReplayTests(unittest.TestCase):
    def test_replay_summary_counts(self):
        fixtures = sorted([str(path) for path in FIXTURE_DIR.glob("scenario_*.json")])
        out = run_replay(fixtures, config_path=str(CONFIG_PATH))

        summary = out["summary"]
        self.assertEqual(summary["fixtures_total"], len(fixtures))
        self.assertEqual(summary["fixtures_executed"], len(fixtures))
        self.assertEqual(summary["fixtures_failed"], 0)

        counts = dict(summary["decision_counts"])
        self.assertIn("EMIT_INTENT_APPROVED", counts)
        self.assertGreaterEqual(counts["EMIT_INTENT_APPROVED"], 1)
        self.assertIn("DENY_POLICY_NOTIONAL_LIMIT", counts)
        self.assertIn("REQUIRE_MANUAL_APPROVAL", counts)
        self.assertIn("DENY_POLICY_BRIDGE_RISK", counts)


if __name__ == "__main__":
    unittest.main(verbosity=2)
