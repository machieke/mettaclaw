"""CLI entrypoint for python -m defi_usdc_mvp."""

from __future__ import annotations

import argparse
import json

from .pipeline import run_dry_run_from_fixture


def main() -> int:
    parser = argparse.ArgumentParser(description="USDC yield migration MVP dry-run")
    parser.add_argument("--fixture", required=True, help="path to fixture JSON")
    parser.add_argument("--config", default="", help="optional path to config JSON")
    parser.add_argument("--pretty", action="store_true", help="pretty-print output")
    args = parser.parse_args()

    out = run_dry_run_from_fixture(args.fixture, config_path=args.config or None)
    if args.pretty:
        print(json.dumps(out, indent=2, sort_keys=True))
    else:
        print(json.dumps(out, separators=(",", ":"), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
