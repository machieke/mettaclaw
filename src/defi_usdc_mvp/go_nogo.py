"""Go/No-Go evaluation based on replay output."""

from __future__ import annotations

from typing import Any, Dict, Iterable, Set

from . import decision_codes as codes


KNOWN_DECISION_CODES: Set[str] = {
    codes.DENY_POLICY_PROTOCOL_NOT_ALLOWED,
    codes.DENY_POLICY_CHAIN_NOT_ALLOWED,
    codes.DENY_POLICY_NOTIONAL_LIMIT,
    codes.DENY_POLICY_SLIPPAGE_LIMIT,
    codes.DENY_POLICY_GAS_LIMIT,
    codes.DENY_POLICY_BRIDGE_RISK,
    codes.DENY_BELIEF_CONFIDENCE_TOO_LOW,
    codes.DENY_BELIEF_EDGE_TOO_LOW,
    codes.DENY_BELIEF_CONTRADICTION_AMBIGUOUS,
    codes.DENY_ADVERSARIAL_ROUTER_UNTRUSTED,
    codes.DENY_ADVERSARIAL_DATA_STALE,
    codes.REQUIRE_MANUAL_APPROVAL,
    codes.EMIT_INTENT_APPROVED,
}


def evaluate_go_nogo(replay_output: Dict[str, Any]) -> Dict[str, Any]:
    summary = dict(replay_output.get("summary", {}) or {})
    results = list(replay_output.get("results", []) or [])
    failures = list(replay_output.get("failures", []) or [])

    trace_valid = all(bool(item.get("trace_valid", False)) for item in results)
    emits = sum(1 for item in results if str(item.get("decision_code", "")) == codes.EMIT_INTENT_APPROVED)
    unknown_codes = sorted(
        {
            str(item.get("decision_code", "")).strip()
            for item in results
            if str(item.get("decision_code", "")).strip() not in KNOWN_DECISION_CODES
        }
    )
    no_failures = len(failures) == 0
    has_emit_path = emits >= 1
    no_unknown_codes = len(unknown_codes) == 0

    checks = {
        "no_failures": no_failures,
        "all_traces_valid": trace_valid,
        "has_emit_path": has_emit_path,
        "no_unknown_decision_codes": no_unknown_codes,
    }
    ready = all(checks.values())

    return {
        "ready": ready,
        "checks": checks,
        "stats": {
            "fixtures_total": int(summary.get("fixtures_total", 0) or 0),
            "fixtures_executed": int(summary.get("fixtures_executed", 0) or 0),
            "allow_rate": float(summary.get("allow_rate", 0.0) or 0.0),
            "emit_count": emits,
            "unknown_decision_codes": unknown_codes,
        },
    }
