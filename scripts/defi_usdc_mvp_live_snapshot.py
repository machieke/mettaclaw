#!/usr/bin/env python3
"""Run a live-source-backed USDC migration dry-run."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from defi_usdc_mvp.pipeline import run_dry_run_from_live_context  # noqa: E402


def _load_context(path: str) -> dict:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("context payload must be an object")
    if isinstance(payload.get("context"), dict):
        return dict(payload["context"])
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description="USDC live-source dry-run")
    parser.add_argument(
        "--context",
        default=str(REPO_ROOT / "fixtures" / "defi_usdc_mvp" / "live_context.json"),
        help="context JSON path (either context object or fixture-like object with context field)",
    )
    parser.add_argument(
        "--live-config",
        default=str(REPO_ROOT / "fixtures" / "defi_usdc_mvp" / "live_sources_config.example.json"),
        help="live source config JSON path",
    )
    parser.add_argument(
        "--config",
        default=str(REPO_ROOT / "fixtures" / "defi_usdc_mvp" / "policy_config.json"),
        help="policy config JSON path",
    )
    parser.add_argument("--now", type=int, default=0, help="optional unix timestamp override")
    parser.add_argument(
        "--out-snapshot",
        default="",
        help="optional path to write canonical snapshot payload used for the decision",
    )
    parser.add_argument("--pretty", action="store_true", help="pretty print")
    args = parser.parse_args()

    context = _load_context(args.context)
    output = run_dry_run_from_live_context(
        context,
        live_config_path=args.live_config,
        config_path=args.config,
        now_unix_s=(args.now or None),
    )

    if args.out_snapshot:
        out_path = Path(args.out_snapshot)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps(output.get("live", {}).get("snapshot_payload", {}), indent=2, sort_keys=True),
            encoding="utf-8",
        )

    if args.pretty:
        print(json.dumps(output, indent=2, sort_keys=True))
    else:
        print(json.dumps(output, separators=(",", ":"), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
