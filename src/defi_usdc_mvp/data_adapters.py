"""Data adapter layer for USDC MVP snapshots.

This module provides a clean boundary between external data sources and
internal canonical fact atoms.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Iterable, List

from .facts import Fact, parse_facts


@dataclass(frozen=True)
class Snapshot:
    now: int
    context: Dict[str, Any]
    facts: List[Fact]


class AdapterError(RuntimeError):
    """Raised when adapter data cannot be normalized."""


def snapshot_from_payload(payload: Dict[str, Any]) -> Snapshot:
    if not isinstance(payload, dict):
        raise AdapterError("snapshot payload must be an object")
    now = int(payload.get("now", 0) or 0)
    context = dict(payload.get("context", {}) or {})
    facts_raw = list(payload.get("facts", []) or [])
    facts = parse_facts(facts_raw)
    return Snapshot(now=now, context=context, facts=facts)


def build_payload(
    *,
    now: int,
    context: Dict[str, Any],
    facts: Iterable[Dict[str, Any]],
) -> Dict[str, Any]:
    """Build a canonical fixture-like payload from adapter records."""
    return {
        "now": int(now),
        "context": dict(context or {}),
        "facts": list(facts or []),
    }
