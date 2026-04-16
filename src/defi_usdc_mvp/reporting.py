"""Reporting helpers for USDC MVP replay and go/no-go output."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict


def build_markdown_report(replay_output: Dict[str, Any], go_nogo_output: Dict[str, Any]) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    summary = dict(replay_output.get("summary", {}) or {})
    decision_counts = dict(summary.get("decision_counts", {}) or {})
    checks = dict(go_nogo_output.get("checks", {}) or {})
    ready = bool(go_nogo_output.get("ready", False))
    stats = dict(go_nogo_output.get("stats", {}) or {})

    lines = []
    lines.append("# USDC Yield Migration MVP Report")
    lines.append("")
    lines.append(f"Generated: {now}")
    lines.append("")
    lines.append("## Go/No-Go")
    lines.append("")
    lines.append(f"- Ready: `{str(ready).lower()}`")
    lines.append(f"- Allow rate: `{stats.get('allow_rate', 0.0):.3f}`")
    lines.append(f"- Emit count: `{int(stats.get('emit_count', 0) or 0)}`")
    lines.append("")
    lines.append("### Readiness Checks")
    lines.append("")
    for key in sorted(checks.keys()):
        value = bool(checks[key])
        marker = "PASS" if value else "FAIL"
        lines.append(f"- {key}: **{marker}**")

    lines.append("")
    lines.append("## Replay Summary")
    lines.append("")
    lines.append(f"- Fixtures total: `{int(summary.get('fixtures_total', 0) or 0)}`")
    lines.append(f"- Fixtures executed: `{int(summary.get('fixtures_executed', 0) or 0)}`")
    lines.append(f"- Fixtures failed: `{int(summary.get('fixtures_failed', 0) or 0)}`")
    lines.append(f"- Average edge (7d bps): `{float(summary.get('avg_edge_7d_bps', 0.0) or 0.0):.3f}`")
    lines.append("")
    lines.append("### Decision Counts")
    lines.append("")
    if decision_counts:
        lines.append("| Decision Code | Count |")
        lines.append("|---|---:|")
        for key in sorted(decision_counts.keys()):
            lines.append(f"| `{key}` | {int(decision_counts[key])} |")
    else:
        lines.append("- No decisions available.")

    lines.append("")
    lines.append("## Notes")
    lines.append("")
    lines.append("- This report is generated from fixture replay, not live trading.")
    lines.append("- Use alongside operator runbook and policy review before deployment.")
    lines.append("")
    return "\n".join(lines)


def write_markdown_report(path: str, replay_output: Dict[str, Any], go_nogo_output: Dict[str, Any]) -> str:
    report = build_markdown_report(replay_output, go_nogo_output)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(report, encoding="utf-8")
    return str(target)
