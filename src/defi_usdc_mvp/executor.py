"""Simulation executor for MVP dry-run."""

from __future__ import annotations

import hashlib
from typing import Any, Dict

from .intent import CandidateIntent


def simulate_intent(intent: CandidateIntent) -> Dict[str, Any]:
    seed = intent.intent_id.encode("utf-8")
    tx = hashlib.sha256(seed).hexdigest()[:32]
    return {
        "status": "simulated",
        "tx_hash": f"0x{tx}",
        "action": intent.action_class,
        "amount_usd": intent.amount_usd,
    }
