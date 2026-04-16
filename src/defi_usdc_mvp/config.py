"""Config loading for the USDC yield migration MVP."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

from .schemas import validate_config_payload

DEFAULT_CONFIG: Dict[str, Any] = {
    "policy": {
        "allowed_protocols": ["aave-v3", "compound-v3", "morpho"],
        "allowed_chains": ["base", "ethereum"],
        "max_notional_usd": 15000.0,
        "max_slippage_bps": 30.0,
        "max_gas_to_notional_bps": 40.0,
        "max_bridge_risk": 0.35,
        "min_router_trust": 0.65,
        "max_protocol_data_stale": 0.40,
        "manual_approval_threshold": 0.80,
        "action_policies": {
            "migrate-usdc-yield": {}
        },
    },
    "belief_thresholds": {
        "theta_rebalance": 0.72,
        "theta_yield": 0.70,
        "theta_edge_bps": 20.0,
        "contradiction_band_max_gap": 0.10,
        "contradiction_min_total_evidence": 0.50,
    },
    "intent": {
        "valid_for_seconds": 600,
    },
}


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    merged: Dict[str, Any] = dict(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(dict(merged[key]), value)
        else:
            merged[key] = value
    return merged


def load_config(path: str | None = None) -> Dict[str, Any]:
    """Load config from JSON file and merge onto defaults."""
    if not path:
        cfg = dict(DEFAULT_CONFIG)
        errors = validate_config_payload(cfg)
        if errors:
            raise ValueError(f"default config is invalid: {errors}")
        return cfg

    cfg_path = Path(path)
    payload = json.loads(cfg_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("config root must be a JSON object")
    merged = _deep_merge(dict(DEFAULT_CONFIG), payload)
    errors = validate_config_payload(merged)
    if errors:
        raise ValueError(f"config validation failed: {errors}")
    return merged
