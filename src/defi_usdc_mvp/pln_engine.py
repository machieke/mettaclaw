"""PLN-style inference engine for USDC yield migration MVP."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List

from .facts import Fact
from .latent import BeliefMap, make_belief
from . import pln_rules


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


@dataclass
class PLNOutput:
    beliefs: BeliefMap = field(default_factory=dict)
    metrics: Dict[str, float] = field(default_factory=dict)


def compute_beliefs(facts: List[Fact], config: Dict[str, Any], context: Dict[str, Any]) -> PLNOutput:
    source_protocol = str(context.get("source_protocol", "") or "")
    target_protocol = str(context.get("target_protocol", "") or "")
    chain = str(context.get("chain", "") or "")
    route_id = str(context.get("route_id", "") or "")
    session_id = str(context.get("session_id", "") or "")
    position_id = str(context.get("position_id", "position") or "position")
    amount_usd = float(context.get("amount_usd", 0.0) or 0.0)

    source_apy, source_apy_ids = pln_rules.mean_numeric_value(facts, "apy", [source_protocol, "USDC", chain], default=0.0)
    target_apy, target_apy_ids = pln_rules.mean_numeric_value(facts, "apy", [target_protocol, "USDC", chain], default=0.0)
    gas_usd, gas_ids = pln_rules.mean_numeric_value(facts, "gas_cost_usd_estimate", [chain], default=0.0)
    slippage_bps, slippage_ids = pln_rules.mean_numeric_value(facts, "slippage_bps_estimate", [route_id], default=0.0)
    liquidity_usd, liquidity_ids = pln_rules.mean_numeric_value(facts, "pool_liquidity_usd", [route_id], default=0.0)
    bridge_risk, bridge_ids = pln_rules.mean_numeric_value(facts, "bridge_risk_score", [route_id], default=0.0)
    safe_score, safe_ids = pln_rules.mean_numeric_value(facts, "protocol_safety_score", [target_protocol], default=0.5)
    exit_score, exit_ids = pln_rules.mean_numeric_value(facts, "exit_feasible_score", [position_id], default=0.5)
    router_trust, router_ids = pln_rules.mean_numeric_value(
        facts,
        "router_output_trusted",
        [session_id],
        default=0.5,
    )
    stale_score, stale_ids = pln_rules.mean_numeric_value(
        facts,
        "protocol_data_stale",
        ["primary-source"],
        default=0.0,
    )
    mev_risk, mev_ids = pln_rules.mean_numeric_value(facts, "mev_risk_high", [route_id], default=0.0)
    approval_need, approval_ids = pln_rules.mean_numeric_value(
        facts,
        "execution_should_require_approval",
        ["migrate-usdc-yield"],
        default=0.0,
    )

    gas_to_notional_bps = 0.0
    if amount_usd > 0.0:
        gas_to_notional_bps = (gas_usd / amount_usd) * 10000.0

    edge_annual_bps = (target_apy - source_apy) * 10000.0
    edge_7d_bps = (edge_annual_bps * (7.0 / 365.0)) - slippage_bps - gas_to_notional_bps

    expected_yield_score = _clamp01(0.5 + (edge_7d_bps / 100.0))
    yield_confidence = pln_rules.weighted_confidence(
        facts,
        source_apy_ids + target_apy_ids + gas_ids + slippage_ids,
        default=0.5,
    )

    support_strength = expected_yield_score * yield_confidence
    oppose_strength = (1.0 - expected_yield_score) * yield_confidence
    contradiction_gap = abs(support_strength - oppose_strength)
    contradiction_band_max_gap = float(config["belief_thresholds"]["contradiction_band_max_gap"])
    contradiction_min_total = float(config["belief_thresholds"]["contradiction_min_total_evidence"])
    contradiction_ambiguous = (
        contradiction_gap < contradiction_band_max_gap
        and (support_strength + oppose_strength) >= contradiction_min_total
    )

    liquidity_sufficient = _clamp01(liquidity_usd / max(1.0, amount_usd * 20.0))
    max_gas_bps = float(config["policy"]["max_gas_to_notional_bps"])
    gas_acceptable = _clamp01(1.0 - (gas_to_notional_bps / max(1e-9, max_gas_bps)))
    wait_for_better_entry = _clamp01(max(mev_risk, 1.0 - liquidity_sufficient))

    rebalance_score = _clamp01(
        0.45 * expected_yield_score
        + 0.20 * safe_score
        + 0.20 * exit_score
        + 0.15 * (1.0 - wait_for_better_entry)
    )

    beliefs = {}
    beliefs["Safe(target_protocol)"] = make_belief("Safe", [target_protocol], safe_score, safe_ids)
    beliefs["GasAcceptable(chain,action)"] = make_belief("GasAcceptable", [chain, "migrate"], gas_acceptable, gas_ids)
    beliefs["LiquiditySufficient(route,amount)"] = make_belief(
        "LiquiditySufficient",
        [route_id, str(int(amount_usd))],
        liquidity_sufficient,
        liquidity_ids,
    )
    beliefs["ExpectedNetYieldPositive(position,7d)"] = make_belief(
        "ExpectedNetYieldPositive",
        [position_id, "7d"],
        expected_yield_score,
        source_apy_ids + target_apy_ids + gas_ids + slippage_ids,
    )
    beliefs["ExitFeasible(position,size)"] = make_belief(
        "ExitFeasible",
        [position_id, str(int(amount_usd))],
        exit_score,
        exit_ids,
    )
    beliefs["WaitForBetterEntry(route)"] = make_belief(
        "WaitForBetterEntry",
        [route_id],
        wait_for_better_entry,
        mev_ids + liquidity_ids,
    )
    beliefs["RebalanceNow(position)"] = make_belief(
        "RebalanceNow",
        [position_id],
        rebalance_score,
        source_apy_ids + target_apy_ids + gas_ids + slippage_ids + safe_ids + exit_ids + mev_ids,
    )
    beliefs["RouterOutputTrusted(session)"] = make_belief(
        "RouterOutputTrusted",
        [session_id],
        router_trust,
        router_ids,
    )
    beliefs["ProtocolDataStale(source)"] = make_belief(
        "ProtocolDataStale",
        ["primary-source"],
        stale_score,
        stale_ids,
    )
    beliefs["MEVRiskHigh(route)"] = make_belief(
        "MEVRiskHigh",
        [route_id],
        mev_risk,
        mev_ids,
    )
    beliefs["BridgeRiskHigh(route)"] = make_belief(
        "BridgeRiskHigh",
        [route_id],
        bridge_risk,
        bridge_ids,
    )
    beliefs["ExecutionShouldRequireApproval(action)"] = make_belief(
        "ExecutionShouldRequireApproval",
        ["migrate-usdc-yield"],
        approval_need,
        approval_ids,
    )

    metrics: Dict[str, float] = {
        "source_apy": source_apy,
        "target_apy": target_apy,
        "gas_usd": gas_usd,
        "slippage_bps": slippage_bps,
        "bridge_risk_score": bridge_risk,
        "gas_to_notional_bps": gas_to_notional_bps,
        "edge_annual_bps": edge_annual_bps,
        "edge_7d_bps": edge_7d_bps,
        "yield_confidence": yield_confidence,
        "yield_support_strength": support_strength,
        "yield_oppose_strength": oppose_strength,
        "yield_contradiction_gap": contradiction_gap,
        "yield_contradiction_ambiguous": 1.0 if contradiction_ambiguous else 0.0,
    }

    return PLNOutput(beliefs=beliefs, metrics=metrics)
