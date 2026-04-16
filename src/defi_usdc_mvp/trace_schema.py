"""Validation for decision trace payloads."""

from __future__ import annotations

from typing import Any, Dict, List


def _is_number(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    return isinstance(value, (int, float))


def validate_trace_payload(trace: Dict[str, Any]) -> List[str]:
    errors: List[str] = []
    if not isinstance(trace, dict):
        return ["trace payload must be an object"]

    required_top = ("intent_id", "decision_code", "policy_checks", "beliefs", "metrics")
    for key in required_top:
        if key not in trace:
            errors.append(f"missing trace field: {key}")

    if "intent_id" in trace and not isinstance(trace.get("intent_id"), str):
        errors.append("trace.intent_id must be a string")
    if "decision_code" in trace and not isinstance(trace.get("decision_code"), str):
        errors.append("trace.decision_code must be a string")
    if "policy_checks" in trace and not isinstance(trace.get("policy_checks"), dict):
        errors.append("trace.policy_checks must be an object")
    if "beliefs" in trace and not isinstance(trace.get("beliefs"), dict):
        errors.append("trace.beliefs must be an object")
    if "metrics" in trace and not isinstance(trace.get("metrics"), dict):
        errors.append("trace.metrics must be an object")

    beliefs = trace.get("beliefs")
    if isinstance(beliefs, dict):
        for belief_key, belief_payload in beliefs.items():
            if not isinstance(belief_key, str):
                errors.append("trace.beliefs keys must be strings")
                continue
            if not isinstance(belief_payload, dict):
                errors.append(f"trace.beliefs[{belief_key}] must be an object")
                continue
            if "score" not in belief_payload:
                errors.append(f"trace.beliefs[{belief_key}] missing score")
            elif not _is_number(belief_payload.get("score")):
                errors.append(f"trace.beliefs[{belief_key}].score must be numeric")

            support = belief_payload.get("support_fact_ids")
            if support is None:
                errors.append(f"trace.beliefs[{belief_key}] missing support_fact_ids")
            elif not isinstance(support, list):
                errors.append(f"trace.beliefs[{belief_key}].support_fact_ids must be a list")

    return errors
