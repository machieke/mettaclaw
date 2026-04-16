"""Fact schema and helpers."""

from __future__ import annotations

from dataclasses import dataclass
from math import exp
from typing import Any, Dict, Iterable, List, Sequence, Tuple


def clamp01(value: float) -> float:
    if value < 0.0:
        return 0.0
    if value > 1.0:
        return 1.0
    return float(value)


@dataclass(frozen=True)
class Fact:
    fact_id: str
    predicate: str
    args: Tuple[Any, ...]
    frequency: float
    confidence: float
    weight: float
    source: str
    asof_unix_s: int
    ttl_s: int

    def is_stale(self, now_unix_s: int) -> bool:
        return int(now_unix_s) - int(self.asof_unix_s) > int(self.ttl_s)

    def effective_confidence(self, now_unix_s: int, lambda_decay: float = 0.0002) -> float:
        age = max(0, int(now_unix_s) - int(self.asof_unix_s))
        return clamp01(self.confidence * exp(-float(lambda_decay) * float(age)))


def _parse_statement(raw: Any) -> Tuple[str, Tuple[Any, ...]]:
    if isinstance(raw, dict):
        predicate = str(raw.get("predicate", "") or "").strip()
        args = tuple(raw.get("args", []) or [])
    elif isinstance(raw, Sequence) and not isinstance(raw, (str, bytes)):
        items = list(raw)
        predicate = str(items[0] if items else "").strip()
        args = tuple(items[1:])
    else:
        raise ValueError("statement must be an object with predicate/args or a sequence")

    if not predicate:
        raise ValueError("statement predicate is required")
    return predicate, args


def _coerce_float(value: Any, field_name: str) -> float:
    try:
        return float(value)
    except Exception as exc:
        raise ValueError(f"invalid float for {field_name}: {value!r}") from exc


def _coerce_int(value: Any, field_name: str) -> int:
    try:
        return int(value)
    except Exception as exc:
        raise ValueError(f"invalid int for {field_name}: {value!r}") from exc


def parse_fact(raw: Dict[str, Any]) -> Fact:
    if not isinstance(raw, dict):
        raise ValueError("fact must be an object")

    fact_id = str(raw.get("fact_id", "") or "").strip()
    if not fact_id:
        raise ValueError("fact_id is required")

    predicate, args = _parse_statement(raw.get("statement"))
    frequency = clamp01(_coerce_float(raw.get("frequency", 0.0), "frequency"))
    confidence = clamp01(_coerce_float(raw.get("confidence", 0.0), "confidence"))
    weight = clamp01(_coerce_float(raw.get("weight", 0.0), "weight"))
    source = str(raw.get("source", "") or "").strip() or "unknown"
    asof_unix_s = _coerce_int(raw.get("asof_unix_s", 0), "asof_unix_s")
    ttl_s = _coerce_int(raw.get("ttl_s", 0), "ttl_s")
    if ttl_s <= 0:
        raise ValueError("ttl_s must be > 0")

    return Fact(
        fact_id=fact_id,
        predicate=predicate,
        args=args,
        frequency=frequency,
        confidence=confidence,
        weight=weight,
        source=source,
        asof_unix_s=asof_unix_s,
        ttl_s=ttl_s,
    )


def parse_facts(raw_list: Iterable[Dict[str, Any]]) -> List[Fact]:
    return [parse_fact(raw) for raw in list(raw_list or [])]


def filter_stale_facts(facts: Iterable[Fact], now_unix_s: int) -> List[Fact]:
    return [fact for fact in facts if not fact.is_stale(now_unix_s)]
