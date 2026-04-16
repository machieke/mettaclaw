"""Replay runner for fixture-based backtest-like validation."""

from __future__ import annotations

from collections import Counter
from typing import Any, Dict, Iterable, List

from .pipeline import run_dry_run_from_fixture


def run_replay(fixtures: Iterable[str], config_path: str | None = None) -> Dict[str, Any]:
    fixture_list = [str(item) for item in list(fixtures or [])]
    results: List[Dict[str, Any]] = []
    failures: List[Dict[str, Any]] = []
    decision_counts: Counter = Counter()

    edge_values: List[float] = []
    allowed_count = 0

    for fixture in fixture_list:
        try:
            out = run_dry_run_from_fixture(fixture, config_path=config_path)
        except Exception as exc:
            failures.append({"fixture": fixture, "error": str(exc)})
            continue

        decision_code = str(out["decision"]["decision_code"])
        decision_counts[decision_code] += 1
        if bool(out["decision"]["allowed"]):
            allowed_count += 1

        edge_values.append(float(out["trace"]["metrics"].get("edge_7d_bps", 0.0)))
        results.append(
            {
                "fixture": fixture,
                "decision_code": decision_code,
                "allowed": bool(out["decision"]["allowed"]),
                "trace_valid": bool(out.get("trace_valid", False)),
                "edge_7d_bps": float(out["trace"]["metrics"].get("edge_7d_bps", 0.0)),
            }
        )

    total = len(fixture_list)
    executed = len(results)
    avg_edge = sum(edge_values) / len(edge_values) if edge_values else 0.0
    allow_rate = (allowed_count / executed) if executed else 0.0

    return {
        "summary": {
            "fixtures_total": total,
            "fixtures_executed": executed,
            "fixtures_failed": len(failures),
            "allow_rate": allow_rate,
            "avg_edge_7d_bps": avg_edge,
            "decision_counts": dict(decision_counts),
        },
        "results": results,
        "failures": failures,
    }
