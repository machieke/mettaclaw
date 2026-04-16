#!/usr/bin/env python3
"""Run replay and produce a go/no-go readiness decision."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from defi_usdc_mvp.go_nogo import evaluate_go_nogo  # noqa: E402
from defi_usdc_mvp.replay import run_replay  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="USDC MVP go/no-go evaluator")
    parser.add_argument(
        "--fixtures-dir",
        default=str(REPO_ROOT / "fixtures" / "defi_usdc_mvp"),
        help="directory containing scenario_*.json fixtures",
    )
    parser.add_argument(
        "--config",
        default=str(REPO_ROOT / "fixtures" / "defi_usdc_mvp" / "policy_config.json"),
        help="config path",
    )
    parser.add_argument("--pretty", action="store_true", help="pretty print output")
    args = parser.parse_args()

    fixtures_dir = Path(args.fixtures_dir)
    fixtures = sorted([str(path) for path in fixtures_dir.glob("scenario_*.json") if path.is_file()])
    replay_out = run_replay(fixtures, config_path=args.config)
    go_nogo = evaluate_go_nogo(replay_out)

    out = {
        "go_nogo": go_nogo,
        "replay_summary": replay_out.get("summary", {}),
    }

    if args.pretty:
        print(json.dumps(out, indent=2, sort_keys=True))
    else:
        print(json.dumps(out, separators=(",", ":"), sort_keys=True))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
