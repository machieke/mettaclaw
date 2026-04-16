import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from defi_usdc_mvp.go_nogo import evaluate_go_nogo
from defi_usdc_mvp.replay import run_replay
from defi_usdc_mvp.reporting import build_markdown_report


FIXTURE_DIR = ROOT / "fixtures" / "defi_usdc_mvp"
CONFIG_PATH = FIXTURE_DIR / "policy_config.json"


class USDCMvpReportingTests(unittest.TestCase):
    def test_markdown_report_contains_expected_sections(self):
        fixtures = sorted([str(path) for path in FIXTURE_DIR.glob("scenario_*.json") if path.is_file()])
        replay_out = run_replay(fixtures, config_path=str(CONFIG_PATH))
        go_nogo = evaluate_go_nogo(replay_out)
        report = build_markdown_report(replay_out, go_nogo)

        self.assertIn("# USDC Yield Migration MVP Report", report)
        self.assertIn("## Go/No-Go", report)
        self.assertIn("## Replay Summary", report)
        self.assertIn("### Decision Counts", report)
        self.assertIn("EMIT_INTENT_APPROVED", report)


if __name__ == "__main__":
    unittest.main(verbosity=2)
