from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class SubscriptionTier(str, Enum):
    BASIC = "basic"
    PRO = "pro"
    PREMIUM = "premium"


class SignalDirection(str, Enum):
    LONG = "long"
    SHORT = "short"
    FLAT = "flat"


class EntitlementStatus(str, Enum):
    ACTIVE = "active"
    GRACE = "grace"
    EXPIRED = "expired"
    CANCELED = "canceled"


class IntentStatus(str, Enum):
    CREATED = "created"
    READY = "ready"
    REJECTED = "rejected"
    USER_REJECTED = "user_rejected"
    EXECUTED = "executed"
    FAILED = "failed"
    EXPIRED = "expired"


@dataclass(frozen=True)
class User:
    user_id: str
    created_at: int
    status: str = "active"


@dataclass(frozen=True)
class Wallet:
    wallet_id: str
    user_id: str
    address: str
    created_at: int
    verified_at: Optional[int] = None


@dataclass(frozen=True)
class SubscriptionPlan:
    plan_id: str
    name: str
    tier: SubscriptionTier
    price_asi: str
    period_days: int
    signal_delay_seconds: int
    features: List[str] = field(default_factory=list)


@dataclass(frozen=True)
class SubscriptionEntitlement:
    entitlement_id: str
    user_id: str
    plan_id: str
    tier: SubscriptionTier
    status: EntitlementStatus
    starts_at: int
    ends_at: int
    source_event_id: str


@dataclass(frozen=True)
class Strategy:
    strategy_id: str
    name: str
    description: str
    is_enabled: bool
    created_at: int


@dataclass(frozen=True)
class StrategyVersion:
    strategy_version_id: str
    strategy_id: str
    version: str
    config_json: Dict[str, Any]
    is_active: bool
    created_at: int


@dataclass(frozen=True)
class Signal:
    signal_id: str
    venue: str
    instrument: str
    timestamp: int
    direction: SignalDirection
    confidence: float
    entry_reference: float
    invalidation_level: float
    take_profit_targets: List[float]
    strategy_id: str
    strategy_version: str
    subscription_tier_visibility: SubscriptionTier


@dataclass(frozen=True)
class SignalDelivery:
    delivery_id: str
    signal_id: str
    user_id: str
    delivered_at: int
    delivery_latency_ms: int


@dataclass(frozen=True)
class Venue:
    venue_id: str
    venue_key: str
    name: str
    enabled: bool
    capabilities: Dict[str, bool]


@dataclass(frozen=True)
class ExecutionIntent:
    intent_id: str
    user_id: str
    signal_id: str
    venue_key: str
    instrument: str
    side: str
    notional_wei: str
    leverage_x: int
    status: IntentStatus
    payload_json: Dict[str, Any]
    created_at: int
    expires_at: int


@dataclass(frozen=True)
class ExecutionAttempt:
    attempt_id: str
    intent_id: str
    attempt_no: int
    status: str
    adapter: str
    request_payload: Dict[str, Any]
    response_payload: Dict[str, Any]
    error_code: str
    error_message: str
    created_at: int


@dataclass(frozen=True)
class PositionSnapshot:
    snapshot_id: str
    user_id: str
    venue_key: str
    instrument: str
    size: float
    entry_price: float
    unrealized_pnl: float
    timestamp: int


@dataclass(frozen=True)
class RiskProfile:
    profile_id: str
    user_id: str
    max_leverage_x: int
    max_notional_wei: str
    allowed_instruments: List[str]
    disallowed_venues: List[str]
    max_concurrent_positions: int
    cooldown_after_loss_seconds: int
    confidence_floor: float
    per_tier_restrictions: Dict[str, Any]
    updated_at: int


@dataclass(frozen=True)
class RiskDecision:
    allow: bool
    triggered_policy_ids: List[str]
    reason: str
    codes: List[str]


@dataclass(frozen=True)
class AuditEvent:
    event_id: str
    event_type: str
    actor_user_id: str
    trace_id: str
    payload: Dict[str, Any]
    created_at: int


@dataclass(frozen=True)
class FeatureFlag:
    flag_id: str
    key: str
    enabled: bool
    scope: str
    description: str
    updated_at: int


@dataclass(frozen=True)
class VenueCapability:
    venue_key: str
    supports_simulation: bool
    supports_positions: bool
    supports_account_state: bool
    supports_submit: bool
