from typing import Dict, List

from .types import SubscriptionTier


TIER_RANK = {
    SubscriptionTier.BASIC.value: 1,
    SubscriptionTier.PRO.value: 2,
    SubscriptionTier.PREMIUM.value: 3,
}


FEATURE_MATRIX: Dict[str, List[str]] = {
    SubscriptionTier.BASIC.value: [
        "signal_feed",
        "baseline_strategy",
        "limited_instruments",
        "delayed_signals",
    ],
    SubscriptionTier.PRO.value: [
        "signal_feed",
        "baseline_strategy",
        "multi_strategy",
        "multi_venue",
        "realtime_signals",
        "execution_assist",
    ],
    SubscriptionTier.PREMIUM.value: [
        "signal_feed",
        "baseline_strategy",
        "multi_strategy",
        "multi_venue",
        "realtime_signals",
        "execution_assist",
        "advanced_analytics",
        "risk_presets",
        "priority_access",
        "personalization_hooks",
    ],
}


SIGNAL_DELAY_SECONDS = {
    SubscriptionTier.BASIC.value: 300,
    SubscriptionTier.PRO.value: 0,
    SubscriptionTier.PREMIUM.value: 0,
}


def normalize_tier(tier: str) -> str:
    t = str(tier or "").strip().lower()
    if t in TIER_RANK:
        return t
    return SubscriptionTier.BASIC.value


def tier_at_least(have_tier: str, required_tier: str) -> bool:
    have = TIER_RANK.get(normalize_tier(have_tier), 0)
    required = TIER_RANK.get(normalize_tier(required_tier), 0)
    return have >= required


def can_access_feature(have_tier: str, feature_key: str) -> bool:
    t = normalize_tier(have_tier)
    if feature_key in FEATURE_MATRIX.get(t, []):
        return True
    if t == SubscriptionTier.PREMIUM.value:
        return True
    return False


def signal_delay_for_tier(tier: str) -> int:
    return SIGNAL_DELAY_SECONDS.get(normalize_tier(tier), SIGNAL_DELAY_SECONDS[SubscriptionTier.BASIC.value])
