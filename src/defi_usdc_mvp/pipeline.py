"""Dry-run pipeline for the USDC yield migration MVP."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Dict

from .config import load_config
from .data_adapters import snapshot_from_payload
from .executor import simulate_intent
from .facts import filter_stale_facts
from .intent import build_candidate_intent
from .live_sources import collect_live_payload, load_live_sources_config
from .pln_engine import compute_beliefs
from .policy import evaluate_policy
from .schemas import validate_fixture_payload
from .trace import build_trace
from .trace_schema import validate_trace_payload


def _run_from_payload(
    payload: Dict[str, Any],
    *,
    config_path: str | None = None,
    metadata_overrides: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("payload root must be a JSON object")
    fixture_errors = validate_fixture_payload(payload)
    if fixture_errors:
        raise ValueError(f"payload schema validation failed: {fixture_errors}")

    config = load_config(config_path)

    snapshot = snapshot_from_payload(payload)
    now_unix_s = int(snapshot.now or int(time.time()))
    context = dict(snapshot.context or {})
    facts = list(snapshot.facts or [])
    active_facts = filter_stale_facts(facts, now_unix_s=now_unix_s)

    pln_output = compute_beliefs(active_facts, config=config, context=context)
    candidate = build_candidate_intent(context, config=config, now_unix_s=now_unix_s)
    decision = evaluate_policy(candidate, pln_output, config=config)

    execution = None
    if decision.allowed:
        execution = simulate_intent(candidate)

    trace = build_trace(candidate, pln_output, decision)
    trace_errors = validate_trace_payload(trace)
    if trace_errors:
        raise ValueError(f"trace schema validation failed: {trace_errors}")

    metadata = {
        "now_unix_s": now_unix_s,
        "fact_count_total": len(facts),
        "fact_count_active": len(active_facts),
        "config": str(config_path or "<default>"),
    }
    if metadata_overrides:
        metadata.update(dict(metadata_overrides))

    return {
        "decision": decision.to_dict(),
        "intent": candidate.to_dict(),
        "execution": execution,
        "trace": trace,
        "trace_valid": True,
        "metadata": metadata,
    }


def run_dry_run_from_fixture(fixture_path: str, config_path: str | None = None) -> Dict[str, Any]:
    payload = json.loads(Path(fixture_path).read_text(encoding="utf-8"))
    return _run_from_payload(
        payload,
        config_path=config_path,
        metadata_overrides={
            "mode": "fixture",
            "fixture": str(fixture_path),
        },
    )


def run_dry_run_from_live_context(
    context: Dict[str, Any],
    *,
    live_config_path: str,
    config_path: str | None = None,
    now_unix_s: int | None = None,
    http_client: Any | None = None,
    runtime_state: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    live_cfg = load_live_sources_config(live_config_path)
    live_result = collect_live_payload(
        context=dict(context or {}),
        live_config=live_cfg,
        now_unix_s=now_unix_s,
        http_client=http_client,
        runtime_state=runtime_state,
    )
    output = _run_from_payload(
        dict(live_result["payload"]),
        config_path=config_path,
        metadata_overrides={
            "mode": "live",
            "live_config": str(live_config_path),
            "critical_failures": len(list(live_result.get("critical_failures", []) or [])),
        },
    )
    output["live"] = {
        "health": list(live_result.get("health", []) or []),
        "critical_failures": list(live_result.get("critical_failures", []) or []),
        "snapshot_payload": dict(live_result.get("payload", {}) or {}),
    }
    return output
