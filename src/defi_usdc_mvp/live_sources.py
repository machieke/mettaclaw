"""Live API source orchestration for canonical fact payloads."""

from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Any, Dict, List

from .adapters import APYAdapter, AdapterError, BridgeAdapter, GasAdapter, QuoteAdapter, RiskAdapter
from .adapters.http_client import HTTPClient
from .data_adapters import build_payload
from .schemas import validate_live_sources_payload


ADAPTER_REGISTRY = {
    "apy": APYAdapter,
    "gas": GasAdapter,
    "quote": QuoteAdapter,
    "risk": RiskAdapter,
    "bridge": BridgeAdapter,
}

DEFAULT_SOURCE_POLICY = {
    "fallback_data_stale_score": 1.0,
    "fallback_router_trust_score": 0.0,
    "fallback_approval_score": 1.0,
    "emit_router_fallback": True,
    "emit_approval_fallback": True,
}

ENV_VAR_PATTERN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


def _expand_env_string(value: str, *, source_name: str, field_path: str) -> str:
    raw = str(value or "")
    if raw.startswith("env:"):
        env_key = raw[len("env:") :].strip()
        if not env_key:
            raise ValueError(f"live sources {source_name!r} invalid env reference at {field_path!r}")
        env_value = os.environ.get(env_key)
        if env_value is None:
            raise ValueError(
                f"live sources {source_name!r} missing required environment variable {env_key!r}"
            )
        return env_value

    missing: List[str] = []

    def repl(match: re.Match[str]) -> str:
        key = match.group(1)
        env_value = os.environ.get(key)
        if env_value is None:
            missing.append(key)
            return ""
        return env_value

    expanded = ENV_VAR_PATTERN.sub(repl, raw)
    if missing:
        uniq = ", ".join(sorted(set(missing)))
        raise ValueError(
            f"live sources {source_name!r} missing required environment variable(s): {uniq}"
        )
    return expanded


def _expand_env_refs(value: Any, *, source_name: str, field_path: str) -> Any:
    if isinstance(value, dict):
        return {
            key: _expand_env_refs(
                item,
                source_name=source_name,
                field_path=f"{field_path}.{key}",
            )
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [
            _expand_env_refs(
                item,
                source_name=source_name,
                field_path=f"{field_path}[{idx}]",
            )
            for idx, item in enumerate(value)
        ]
    if isinstance(value, str):
        return _expand_env_string(value, source_name=source_name, field_path=field_path)
    return value


def _resolve_file_url(url_value: str, *, cfg_path: Path) -> str:
    file_part = str(url_value[len("file://") :])
    file_path = Path(file_part)
    if file_path.is_absolute():
        return f"file://{file_path.resolve()}"

    from_cfg = (cfg_path.parent / file_path).resolve()
    if from_cfg.exists():
        return f"file://{from_cfg}"
    if file_path.exists():
        return f"file://{file_path.resolve()}"
    return f"file://{from_cfg}"


def load_live_sources_config(path: str) -> Dict[str, Any]:
    cfg_path = Path(path)
    payload = json.loads(cfg_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("live sources config root must be an object")
    errors = validate_live_sources_payload(payload)
    if errors:
        raise ValueError(f"live sources config validation failed: {errors}")

    # Expand environment references and resolve relative file:// URLs.
    sources = dict(payload.get("sources", {}) or {})
    for name, source_cfg in sources.items():
        if not isinstance(source_cfg, dict):
            continue
        source_cfg = dict(
            _expand_env_refs(
                source_cfg,
                source_name=str(name),
                field_path=f"sources.{name}",
            )
        )
        url_value = str(source_cfg.get("url", "") or "")
        if not url_value.startswith("file://"):
            sources[name] = source_cfg
            continue
        source_cfg["url"] = _resolve_file_url(url_value, cfg_path=cfg_path)
        sources[name] = source_cfg
    payload["sources"] = sources
    payload["source_policy"] = _expand_env_refs(
        payload.get("source_policy", {}),
        source_name="<source_policy>",
        field_path="source_policy",
    )

    errors = validate_live_sources_payload(payload)
    if errors:
        raise ValueError(f"live sources config validation failed: {errors}")

    return payload


def _adapter_for_name(name: str):
    key = str(name or "").strip().lower()
    factory = ADAPTER_REGISTRY.get(key)
    if not factory:
        raise AdapterError(f"unknown adapter: {name!r}")
    return factory()


def _make_fallback_facts(
    *,
    context: Dict[str, Any],
    now_unix_s: int,
    source_policy: Dict[str, Any],
    critical_failures: List[str],
) -> List[Dict[str, Any]]:
    session_id = str(context.get("session_id", "") or "")
    facts: List[Dict[str, Any]] = []

    stale_score = float(source_policy.get("fallback_data_stale_score", 1.0) or 1.0)
    facts.append(
        {
            "fact_id": f"live-fallback:stale:{now_unix_s}",
            "statement": {
                "predicate": "protocol_data_stale",
                "args": ["primary-source", max(0.0, min(1.0, stale_score))],
            },
            "frequency": 0.99,
            "confidence": 0.99,
            "weight": 0.50,
            "source": "live-fallback",
            "asof_unix_s": int(now_unix_s),
            "ttl_s": 180,
        }
    )

    if bool(source_policy.get("emit_router_fallback", True)) and session_id:
        router_score = float(source_policy.get("fallback_router_trust_score", 0.0) or 0.0)
        facts.append(
            {
                "fact_id": f"live-fallback:router:{session_id}:{now_unix_s}",
                "statement": {
                    "predicate": "router_output_trusted",
                    "args": [session_id, max(0.0, min(1.0, router_score))],
                },
                "frequency": 0.99,
                "confidence": 0.99,
                "weight": 0.50,
                "source": "live-fallback",
                "asof_unix_s": int(now_unix_s),
                "ttl_s": 180,
            }
        )

    if bool(source_policy.get("emit_approval_fallback", True)):
        approval_score = float(source_policy.get("fallback_approval_score", 1.0) or 1.0)
        facts.append(
            {
                "fact_id": f"live-fallback:approval:migrate-usdc-yield:{now_unix_s}",
                "statement": {
                    "predicate": "execution_should_require_approval",
                    "args": ["migrate-usdc-yield", max(0.0, min(1.0, approval_score))],
                },
                "frequency": 0.99,
                "confidence": 0.99,
                "weight": 0.40,
                "source": "live-fallback",
                "asof_unix_s": int(now_unix_s),
                "ttl_s": 300,
            }
        )

    facts.append(
        {
            "fact_id": f"live-fallback:critical:{now_unix_s}",
            "statement": {
                "predicate": "critical_source_failures",
                "args": [",".join(sorted(set(critical_failures)))],
            },
            "frequency": 1.0,
            "confidence": 1.0,
            "weight": 0.10,
            "source": "live-fallback",
            "asof_unix_s": int(now_unix_s),
            "ttl_s": 120,
        }
    )

    return facts


def collect_live_payload(
    *,
    context: Dict[str, Any],
    live_config: Dict[str, Any],
    now_unix_s: int | None = None,
    http_client: HTTPClient | Any | None = None,
    runtime_state: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    errors = validate_live_sources_payload(live_config)
    if errors:
        raise ValueError(f"live sources config validation failed: {errors}")

    now = int(now_unix_s or int(time.time()))
    client = http_client or HTTPClient()

    runtime: Dict[str, Any] = runtime_state if isinstance(runtime_state, dict) else {}
    source_states = runtime.setdefault("sources", {})

    source_policy = dict(DEFAULT_SOURCE_POLICY)
    source_policy.update(dict(live_config.get("source_policy", {}) or {}))

    sources = dict(live_config.get("sources", {}) or {})
    merged_facts: List[Dict[str, Any]] = []
    health: List[Dict[str, Any]] = []
    critical_failures: List[str] = []

    for source_name in sorted(sources.keys()):
        cfg = dict(sources[source_name] or {})
        if not bool(cfg.get("enabled", True)):
            health.append(
                {
                    "source": source_name,
                    "adapter": str(cfg.get("adapter", "") or ""),
                    "ok": True,
                    "enabled": False,
                    "fact_count": 0,
                    "latency_ms": 0,
                    "failure_count": 0,
                    "circuit_open": False,
                    "error": "",
                }
            )
            continue

        adapter = _adapter_for_name(str(cfg.get("adapter", "") or ""))
        source_state = source_states.setdefault(source_name, {"failures": 0, "circuit_open_until": 0})
        failures_before = int(source_state.get("failures", 0) or 0)
        open_until = int(source_state.get("circuit_open_until", 0) or 0)
        critical = bool(cfg.get("critical", False))

        if open_until > now:
            health.append(
                {
                    "source": source_name,
                    "adapter": adapter.name,
                    "ok": False,
                    "enabled": True,
                    "fact_count": 0,
                    "latency_ms": 0,
                    "failure_count": failures_before,
                    "circuit_open": True,
                    "error": "circuit-open",
                }
            )
            if critical:
                critical_failures.append(source_name)
            continue

        started = time.perf_counter()
        try:
            facts = adapter.collect(
                context=context,
                source_config=cfg,
                http_client=client,
                now_unix_s=now,
            )
            latency_ms = int((time.perf_counter() - started) * 1000)
            merged_facts.extend(list(facts or []))
            source_state["failures"] = 0
            source_state["circuit_open_until"] = 0
            health.append(
                {
                    "source": source_name,
                    "adapter": adapter.name,
                    "ok": True,
                    "enabled": True,
                    "fact_count": len(list(facts or [])),
                    "latency_ms": latency_ms,
                    "failure_count": 0,
                    "circuit_open": False,
                    "error": "",
                }
            )
        except Exception as exc:
            latency_ms = int((time.perf_counter() - started) * 1000)
            fail_count = failures_before + 1
            source_state["failures"] = fail_count
            threshold = max(1, int(cfg.get("circuit_breaker_failures", 3) or 3))
            cooldown_s = max(1, int(cfg.get("circuit_breaker_cooldown_s", 120) or 120))
            circuit_open = False
            if fail_count >= threshold:
                source_state["circuit_open_until"] = now + cooldown_s
                circuit_open = True

            health.append(
                {
                    "source": source_name,
                    "adapter": adapter.name,
                    "ok": False,
                    "enabled": True,
                    "fact_count": 0,
                    "latency_ms": latency_ms,
                    "failure_count": fail_count,
                    "circuit_open": circuit_open,
                    "error": str(exc),
                }
            )
            if critical:
                critical_failures.append(source_name)

    if critical_failures:
        merged_facts.extend(
            _make_fallback_facts(
                context=context,
                now_unix_s=now,
                source_policy=source_policy,
                critical_failures=critical_failures,
            )
        )

    payload = build_payload(now=now, context=context, facts=merged_facts)

    return {
        "payload": payload,
        "health": health,
        "critical_failures": sorted(set(critical_failures)),
        "runtime_state": runtime,
    }
