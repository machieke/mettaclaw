"""Policy evaluation for USDC migration intents."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List

from . import decision_codes as codes
from .intent import CandidateIntent
from .pln_engine import PLNOutput


@dataclass
class PolicyDecision:
    allowed: bool
    decision_code: str
    reasons: List[str] = field(default_factory=list)
    requires_manual_approval: bool = False
    checks: Dict[str, bool] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _belief_score(output: PLNOutput, key: str, default: float = 0.0) -> float:
    belief = output.beliefs.get(key)
    if belief is None:
        return float(default)
    return float(belief.score)


def _effective_policy(policy_cfg: Dict[str, Any], action_class: str) -> Dict[str, Any]:
    base = dict(policy_cfg)
    action_policies = dict(base.pop("action_policies", {}) or {})
    override = action_policies.get(str(action_class), {})
    if isinstance(override, dict):
        for key, value in override.items():
            base[key] = value
    return base


def evaluate_policy(intent: CandidateIntent, output: PLNOutput, config: Dict[str, Any]) -> PolicyDecision:
    policy_cfg = _effective_policy(config["policy"], action_class=intent.action_class)
    threshold_cfg = config["belief_thresholds"]

    rebalance = _belief_score(output, "RebalanceNow(position)", 0.0)
    expected_yield = _belief_score(output, "ExpectedNetYieldPositive(position,7d)", 0.0)
    router_trust = _belief_score(output, "RouterOutputTrusted(session)", 0.0)
    stale_score = _belief_score(output, "ProtocolDataStale(source)", 1.0)
    approval_need = _belief_score(output, "ExecutionShouldRequireApproval(action)", 0.0)
    bridge_risk = _belief_score(output, "BridgeRiskHigh(route)", 0.0)

    edge_7d_bps = float(output.metrics.get("edge_7d_bps", 0.0))
    gas_to_notional_bps = float(output.metrics.get("gas_to_notional_bps", 0.0))
    contradiction_ambiguous = float(output.metrics.get("yield_contradiction_ambiguous", 0.0)) >= 0.5

    checks: Dict[str, bool] = {
        "protocol_allowed": intent.target_protocol in set(policy_cfg["allowed_protocols"]),
        "chain_allowed": intent.chain in set(policy_cfg["allowed_chains"]),
        "notional_limit": intent.amount_usd <= float(policy_cfg["max_notional_usd"]),
        "slippage_limit": intent.max_slippage_bps <= float(policy_cfg["max_slippage_bps"]),
        "gas_ratio_limit": gas_to_notional_bps <= float(policy_cfg["max_gas_to_notional_bps"]),
        "rebalance_threshold": rebalance >= float(threshold_cfg["theta_rebalance"]),
        "yield_threshold": expected_yield >= float(threshold_cfg["theta_yield"]),
        "edge_threshold": edge_7d_bps >= float(threshold_cfg["theta_edge_bps"]),
        "router_trust": router_trust >= float(policy_cfg["min_router_trust"]),
        "data_fresh": stale_score < float(policy_cfg["max_protocol_data_stale"]),
        "bridge_risk_ok": (not intent.requires_bridge) or bridge_risk < float(policy_cfg["max_bridge_risk"]),
        "contradiction_clear": not contradiction_ambiguous,
    }

    reasons: List[str] = []
    if not checks["protocol_allowed"]:
        reasons.append(codes.DENY_POLICY_PROTOCOL_NOT_ALLOWED)
    if not checks["chain_allowed"]:
        reasons.append(codes.DENY_POLICY_CHAIN_NOT_ALLOWED)
    if not checks["notional_limit"]:
        reasons.append(codes.DENY_POLICY_NOTIONAL_LIMIT)
    if not checks["slippage_limit"]:
        reasons.append(codes.DENY_POLICY_SLIPPAGE_LIMIT)
    if not checks["gas_ratio_limit"]:
        reasons.append(codes.DENY_POLICY_GAS_LIMIT)
    if not checks["rebalance_threshold"]:
        reasons.append(codes.DENY_BELIEF_CONFIDENCE_TOO_LOW)
    if not checks["yield_threshold"]:
        reasons.append(codes.DENY_BELIEF_CONFIDENCE_TOO_LOW)
    if not checks["edge_threshold"]:
        reasons.append(codes.DENY_BELIEF_EDGE_TOO_LOW)
    if not checks["router_trust"]:
        reasons.append(codes.DENY_ADVERSARIAL_ROUTER_UNTRUSTED)
    if not checks["data_fresh"]:
        reasons.append(codes.DENY_ADVERSARIAL_DATA_STALE)
    if not checks["bridge_risk_ok"]:
        reasons.append(codes.DENY_POLICY_BRIDGE_RISK)
    if not checks["contradiction_clear"]:
        reasons.append(codes.DENY_BELIEF_CONTRADICTION_AMBIGUOUS)

    manual_threshold = float(policy_cfg["manual_approval_threshold"])
    requires_manual = approval_need >= manual_threshold
    if requires_manual:
        reasons.append(codes.REQUIRE_MANUAL_APPROVAL)

    unique_reasons = []
    seen = set()
    for reason in reasons:
        if reason in seen:
            continue
        seen.add(reason)
        unique_reasons.append(reason)

    if unique_reasons and unique_reasons != [codes.REQUIRE_MANUAL_APPROVAL]:
        return PolicyDecision(
            allowed=False,
            decision_code=unique_reasons[0],
            reasons=unique_reasons,
            requires_manual_approval=requires_manual,
            checks=checks,
        )

    if requires_manual:
        return PolicyDecision(
            allowed=False,
            decision_code=codes.REQUIRE_MANUAL_APPROVAL,
            reasons=[codes.REQUIRE_MANUAL_APPROVAL],
            requires_manual_approval=True,
            checks=checks,
        )

    return PolicyDecision(
        allowed=True,
        decision_code=codes.EMIT_INTENT_APPROVED,
        reasons=[],
        requires_manual_approval=False,
        checks=checks,
    )
