"""Explainability trace helpers."""

from __future__ import annotations

from typing import Any, Dict

from .intent import CandidateIntent
from .pln_engine import PLNOutput
from .policy import PolicyDecision


def build_trace(intent: CandidateIntent, output: PLNOutput, decision: PolicyDecision) -> Dict[str, Any]:
    beliefs = {
        key: {
            "score": belief.score,
            "support_fact_ids": list(belief.support_fact_ids),
        }
        for key, belief in sorted(output.beliefs.items())
    }

    return {
        "intent_id": intent.intent_id,
        "decision_code": decision.decision_code,
        "policy_checks": dict(decision.checks),
        "beliefs": beliefs,
        "metrics": dict(output.metrics),
    }
