"""Lightweight schema validation for config and fixture payloads."""

from __future__ import annotations

from typing import Any, Dict, List


def _is_number(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    return isinstance(value, (int, float))


def validate_config_payload(cfg: Dict[str, Any]) -> List[str]:
    errors: List[str] = []
    if not isinstance(cfg, dict):
        return ["config root must be an object"]

    policy = cfg.get("policy")
    beliefs = cfg.get("belief_thresholds")
    intent = cfg.get("intent")

    if not isinstance(policy, dict):
        errors.append("config.policy must be an object")
    if not isinstance(beliefs, dict):
        errors.append("config.belief_thresholds must be an object")
    if not isinstance(intent, dict):
        errors.append("config.intent must be an object")

    if isinstance(policy, dict):
        for key in ("allowed_protocols", "allowed_chains"):
            if not isinstance(policy.get(key), list):
                errors.append(f"config.policy.{key} must be a list")
        for key in (
            "max_notional_usd",
            "max_slippage_bps",
            "max_gas_to_notional_bps",
            "max_bridge_risk",
            "min_router_trust",
            "max_protocol_data_stale",
            "manual_approval_threshold",
        ):
            if not _is_number(policy.get(key)):
                errors.append(f"config.policy.{key} must be numeric")
        if "action_policies" in policy and not isinstance(policy.get("action_policies"), dict):
            errors.append("config.policy.action_policies must be an object")

    if isinstance(beliefs, dict):
        for key in (
            "theta_rebalance",
            "theta_yield",
            "theta_edge_bps",
            "contradiction_band_max_gap",
            "contradiction_min_total_evidence",
        ):
            if not _is_number(beliefs.get(key)):
                errors.append(f"config.belief_thresholds.{key} must be numeric")

    if isinstance(intent, dict):
        if not isinstance(intent.get("valid_for_seconds"), int):
            errors.append("config.intent.valid_for_seconds must be an integer")

    return errors


def validate_fixture_payload(payload: Dict[str, Any]) -> List[str]:
    errors: List[str] = []
    if not isinstance(payload, dict):
        return ["fixture root must be an object"]

    if "context" not in payload or not isinstance(payload.get("context"), dict):
        errors.append("fixture.context must be an object")
    if "facts" not in payload or not isinstance(payload.get("facts"), list):
        errors.append("fixture.facts must be a list")
    if "now" in payload and not isinstance(payload.get("now"), int):
        errors.append("fixture.now must be an integer unix timestamp")

    context = payload.get("context", {})
    if isinstance(context, dict):
        required_context = ("source_protocol", "target_protocol", "chain", "amount_usd", "route_id", "session_id")
        for key in required_context:
            if key not in context:
                errors.append(f"fixture.context missing {key}")
        if "amount_usd" in context and not _is_number(context.get("amount_usd")):
            errors.append("fixture.context.amount_usd must be numeric")

    facts = payload.get("facts", [])
    if isinstance(facts, list):
        for idx, item in enumerate(facts):
            if not isinstance(item, dict):
                errors.append(f"fixture.facts[{idx}] must be an object")
                continue
            for key in ("fact_id", "statement", "frequency", "confidence", "weight", "source", "asof_unix_s", "ttl_s"):
                if key not in item:
                    errors.append(f"fixture.facts[{idx}] missing {key}")
            statement = item.get("statement")
            if not isinstance(statement, dict):
                errors.append(f"fixture.facts[{idx}].statement must be an object")
            else:
                if "predicate" not in statement:
                    errors.append(f"fixture.facts[{idx}].statement missing predicate")
                if "args" not in statement or not isinstance(statement.get("args"), list):
                    errors.append(f"fixture.facts[{idx}].statement.args must be a list")
            for numeric in ("frequency", "confidence", "weight"):
                if numeric in item and not _is_number(item.get(numeric)):
                    errors.append(f"fixture.facts[{idx}].{numeric} must be numeric")
            for integer in ("asof_unix_s", "ttl_s"):
                if integer in item and not isinstance(item.get(integer), int):
                    errors.append(f"fixture.facts[{idx}].{integer} must be integer")

    return errors


def validate_live_sources_payload(payload: Dict[str, Any]) -> List[str]:
    errors: List[str] = []
    if not isinstance(payload, dict):
        return ["live sources root must be an object"]

    sources = payload.get("sources")
    if not isinstance(sources, dict) or not sources:
        errors.append("live sources payload.sources must be a non-empty object")
        return errors

    allowed_adapters = {"apy", "gas", "quote", "risk", "bridge"}
    numeric_keys = (
        "timeout_seconds",
        "retry_count",
        "source_reliability",
        "max_age_seconds",
        "ttl_s",
        "weight",
        "frequency",
        "gas_units",
        "native_token_price_usd",
        "base_risk",
        "circuit_breaker_failures",
        "circuit_breaker_cooldown_s",
    )

    for source_name, cfg in sources.items():
        if not isinstance(cfg, dict):
            errors.append(f"live sources {source_name!r} config must be an object")
            continue

        adapter = str(cfg.get("adapter", "") or "").strip().lower()
        provider = str(cfg.get("provider", "") or "").strip().lower()
        if not adapter:
            errors.append(f"live sources {source_name!r} missing adapter")
        elif adapter not in allowed_adapters:
            errors.append(
                f"live sources {source_name!r} adapter {adapter!r} is unsupported"
            )

        enabled = bool(cfg.get("enabled", True))
        composite_risk_provider = (
            adapter == "risk"
            and provider in {"composite_live", "dynamic_composite", "risk_fusion_v1"}
        )
        if enabled and not composite_risk_provider:
            url = str(cfg.get("url", "") or "").strip()
            if not url:
                errors.append(f"live sources {source_name!r} enabled source must define url")
        if enabled and composite_risk_provider:
            templ = str(cfg.get("protocol_meta_url_template", "") or "").strip()
            l2beat = str(cfg.get("l2beat_scaling_summary_url", "") or "").strip()
            if not templ:
                errors.append(
                    f"live sources {source_name!r} composite risk provider requires protocol_meta_url_template"
                )
            if not l2beat:
                errors.append(
                    f"live sources {source_name!r} composite risk provider requires l2beat_scaling_summary_url"
                )

        if "headers" in cfg and not isinstance(cfg.get("headers"), dict):
            errors.append(f"live sources {source_name!r}.headers must be an object")

        if "defaults" in cfg and not isinstance(cfg.get("defaults"), dict):
            errors.append(f"live sources {source_name!r}.defaults must be an object")

        for key in numeric_keys:
            if key in cfg and not _is_number(cfg.get(key)):
                errors.append(f"live sources {source_name!r}.{key} must be numeric")

    source_policy = payload.get("source_policy", {})
    if source_policy and not isinstance(source_policy, dict):
        errors.append("live sources source_policy must be an object")
    if isinstance(source_policy, dict):
        for key in (
            "fallback_data_stale_score",
            "fallback_router_trust_score",
            "fallback_approval_score",
        ):
            if key in source_policy and not _is_number(source_policy.get(key)):
                errors.append(f"live sources source_policy.{key} must be numeric")
        for key in ("emit_router_fallback", "emit_approval_fallback"):
            if key in source_policy and not isinstance(source_policy.get(key), bool):
                errors.append(f"live sources source_policy.{key} must be boolean")

    return errors
