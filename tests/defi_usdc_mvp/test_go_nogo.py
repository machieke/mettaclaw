import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from defi_usdc_mvp.go_nogo import evaluate_go_nogo
from defi_usdc_mvp.replay import run_replay


FIXTURE_DIR = ROOT / "fixtures" / "defi_usdc_mvp"
DEFAULT_CONFIG = FIXTURE_DIR / "policy_config.json"
CANARY_CONFIG = FIXTURE_DIR / "policy_config_canary.json"


class USDCMvpGoNoGoTests(unittest.TestCase):
    def test_default_config_is_ready(self):
        fixtures = sorted([str(path) for path in FIXTURE_DIR.glob("scenario_*.json") if path.is_file()])
        replay_out = run_replay(fixtures, config_path=str(DEFAULT_CONFIG))
        decision = evaluate_go_nogo(replay_out)

        self.assertTrue(decision["checks"]["no_failures"])
        self.assertTrue(decision["checks"]["all_traces_valid"])
        self.assertTrue(decision["checks"]["has_emit_path"])
        self.assertTrue(decision["checks"]["no_unknown_decision_codes"])
        self.assertTrue(decision["ready"])

    def test_canary_config_is_not_ready_due_to_no_emit(self):
        fixtures = sorted([str(path) for path in FIXTURE_DIR.glob("scenario_*.json") if path.is_file()])
        replay_out = run_replay(fixtures, config_path=str(CANARY_CONFIG))
        decision = evaluate_go_nogo(replay_out)

        self.assertTrue(decision["checks"]["no_failures"])
        self.assertFalse(decision["checks"]["has_emit_path"])
        self.assertFalse(decision["ready"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
