#!/usr/bin/env python3
"""Run a USDC migration dry-run from fixture data."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from defi_usdc_mvp.pipeline import run_dry_run_from_fixture  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="USDC yield migration MVP dry-run")
    parser.add_argument(
        "--fixture",
        default=str(REPO_ROOT / "fixtures" / "defi_usdc_mvp" / "scenario_emit_migrate.json"),
        help="fixture JSON path",
    )
    parser.add_argument(
        "--config",
        default=str(REPO_ROOT / "fixtures" / "defi_usdc_mvp" / "policy_config.json"),
        help="optional config JSON path",
    )
    parser.add_argument("--pretty", action="store_true", help="pretty print")
    args = parser.parse_args()

    config_path = args.config if Path(args.config).exists() else None
    output = run_dry_run_from_fixture(args.fixture, config_path=config_path)

    if args.pretty:
        print(json.dumps(output, indent=2, sort_keys=True))
    else:
        print(json.dumps(output, separators=(",", ":"), sort_keys=True))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
