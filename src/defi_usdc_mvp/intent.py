"""Intent creation for USDC migration."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict


@dataclass(frozen=True)
class CandidateIntent:
    intent_id: str
    action_class: str
    source_protocol: str
    target_protocol: str
    chain: str
    route_id: str
    session_id: str
    position_id: str
    requires_bridge: bool
    amount_usd: float
    max_slippage_bps: float
    max_gas_usd: float
    valid_from: int
    valid_to: int

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def build_candidate_intent(context: Dict[str, Any], config: Dict[str, Any], now_unix_s: int) -> CandidateIntent:
    amount_usd = float(context.get("amount_usd", 0.0) or 0.0)
    source_protocol = str(context.get("source_protocol", "") or "")
    target_protocol = str(context.get("target_protocol", "") or "")
    chain = str(context.get("chain", "") or "")
    route_id = str(context.get("route_id", "") or "")
    session_id = str(context.get("session_id", "") or "")
    position_id = str(context.get("position_id", "position") or "position")
    requires_bridge = bool(context.get("requires_bridge", False))

    valid_for = int(config["intent"]["valid_for_seconds"])
    intent_id = f"intent:{position_id}:{source_protocol}->{target_protocol}:{now_unix_s}"

    return CandidateIntent(
        intent_id=intent_id,
        action_class="migrate-usdc-yield",
        source_protocol=source_protocol,
        target_protocol=target_protocol,
        chain=chain,
        route_id=route_id,
        session_id=session_id,
        position_id=position_id,
        requires_bridge=requires_bridge,
        amount_usd=amount_usd,
        max_slippage_bps=float(config["policy"]["max_slippage_bps"]),
        max_gas_usd=max(1.0, round(amount_usd * 0.004, 2)),
        valid_from=int(now_unix_s),
        valid_to=int(now_unix_s) + valid_for,
    )
