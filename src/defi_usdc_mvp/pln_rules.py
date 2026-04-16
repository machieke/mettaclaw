"""Rule helper functions for USDC migration inference."""

from __future__ import annotations

from typing import Iterable, List, Sequence, Tuple

from .facts import Fact


def _args_match(args: Sequence[object], prefix: Sequence[object]) -> bool:
    if len(args) < len(prefix):
        return False
    for idx, token in enumerate(prefix):
        if str(args[idx]) != str(token):
            return False
    return True


def collect_matching(facts: Iterable[Fact], predicate: str, prefix: Sequence[object] = ()) -> List[Fact]:
    out: List[Fact] = []
    for fact in facts:
        if str(fact.predicate) != str(predicate):
            continue
        if _args_match(fact.args, prefix):
            out.append(fact)
    return out


def mean_numeric_value(
    facts: Iterable[Fact],
    predicate: str,
    prefix: Sequence[object] = (),
    default: float = 0.0,
) -> Tuple[float, List[str]]:
    matched = collect_matching(facts, predicate, prefix=prefix)
    values: List[float] = []
    fact_ids: List[str] = []
    idx = len(prefix)

    for fact in matched:
        if len(fact.args) <= idx:
            continue
        try:
            values.append(float(fact.args[idx]))
            fact_ids.append(fact.fact_id)
        except Exception:
            continue

    if not values:
        return float(default), fact_ids
    return float(sum(values) / len(values)), fact_ids


def weighted_confidence(facts: Iterable[Fact], fact_ids: Sequence[str], default: float = 0.5) -> float:
    ids = set([str(item) for item in fact_ids])
    if not ids:
        return float(default)

    numerator = 0.0
    denominator = 0.0
    for fact in facts:
        if fact.fact_id not in ids:
            continue
        contribution = float(fact.weight) * float(fact.confidence)
        numerator += contribution
        denominator += max(1e-9, float(fact.weight))

    if denominator <= 0.0:
        return float(default)
    return max(0.0, min(1.0, numerator / denominator))
