"""Deterministic scoring helpers for dynamic risk signal fusion."""

from __future__ import annotations

import math
from typing import Any, Dict, List


def clamp01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def stage_score(stage_value: str) -> float:
    stage = str(stage_value or "").strip().lower()
    if "stage 2" in stage:
        return 0.95
    if "stage 1" in stage:
        return 0.85
    if "stage 0" in stage:
        return 0.65
    return 0.50


def risk_sentiment_score(risks: List[Dict[str, Any]] | Any) -> float:
    if not isinstance(risks, list) or not risks:
        return 0.50
    good = 0
    bad = 0
    neutral = 0
    for risk in risks:
        if not isinstance(risk, dict):
            continue
        sentiment = str(risk.get("sentiment", "") or "").strip().lower()
        if sentiment == "good":
            good += 1
        elif sentiment == "bad":
            bad += 1
        else:
            neutral += 1
    total = good + bad + neutral
    if total <= 0:
        return 0.50
    weighted = (1.0 * good) + (0.5 * neutral) + (0.0 * bad)
    return clamp01(weighted / float(total))


def indicator_score(indicator: str) -> float:
    value = str(indicator or "").strip().lower()
    if value in {"none", "operational"}:
        return 1.0
    if value in {"minor", "minor-outage", "degraded"}:
        return 0.65
    if value in {"major", "major-outage"}:
        return 0.20
    if value in {"critical"}:
        return 0.0
    return 0.70


def tvl_score(tvl_usd: float) -> float:
    if tvl_usd <= 0.0:
        return 0.20
    # Maps ~10k => 0.44, ~10m => 0.78, ~1b => 1.0.
    return clamp01(math.log10(1.0 + float(tvl_usd)) / 9.0)


def protocol_safety_score(
    *,
    audits_count: int,
    chain_tvl_usd: float,
    stage_value: str,
    risks: List[Dict[str, Any]] | Any,
) -> float:
    audits_component = clamp01(float(max(0, int(audits_count))) / 3.0)
    tvl_component = tvl_score(float(chain_tvl_usd))
    stage_component = stage_score(stage_value)
    sentiment_component = risk_sentiment_score(risks)
    return clamp01(
        (0.35 * audits_component)
        + (0.30 * tvl_component)
        + (0.20 * stage_component)
        + (0.15 * sentiment_component)
    )


def exit_feasible_score(
    *,
    amount_usd: float,
    chain_tvl_usd: float,
    status_indicator: str,
) -> float:
    denom = max(1.0, float(amount_usd) * 200.0)
    liquidity_component = clamp01(float(chain_tvl_usd) / denom)
    status_component = indicator_score(status_indicator)
    return clamp01((0.80 * liquidity_component) + (0.20 * status_component))


def router_trust_score(
    *,
    stage_value: str,
    risks: List[Dict[str, Any]] | Any,
    status_indicator: str,
    base_trust: float = 0.85,
) -> float:
    trust = clamp01(base_trust)
    trust += 0.10 * (stage_score(stage_value) - 0.5)
    trust += 0.20 * (risk_sentiment_score(risks) - 0.5)
    trust += 0.20 * (indicator_score(status_indicator) - 0.5)
    return clamp01(trust)


def mev_risk_score(
    *,
    stage_value: str,
    risks: List[Dict[str, Any]] | Any,
    router_trust: float,
) -> float:
    stage_penalty = 1.0 - stage_score(stage_value)
    sentiment_penalty = 1.0 - risk_sentiment_score(risks)
    trust_penalty = 1.0 - clamp01(router_trust)
    return clamp01((0.25 * stage_penalty) + (0.45 * sentiment_penalty) + (0.30 * trust_penalty))


def stale_score(*, max_age_seconds: float, observed_age_seconds: float) -> float:
    max_age = max(1.0, float(max_age_seconds))
    age = max(0.0, float(observed_age_seconds))
    return clamp01(age / max_age)


def approval_need_score(
    *,
    protocol_safety: float,
    stale: float,
    router_trust: float,
    mev_risk: float,
) -> float:
    low_safety = 1.0 - clamp01(protocol_safety)
    untrusted = 1.0 - clamp01(router_trust)
    score = max(stale, untrusted, mev_risk, low_safety)
    return clamp01((0.15 + (0.85 * score)))
