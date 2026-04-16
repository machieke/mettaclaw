"""Bridge adapter for route bridge risk facts."""

from __future__ import annotations

from typing import Any, Dict, List

from .base import AdapterError, BaseAdapter


class BridgeAdapter(BaseAdapter):
    name = "bridge"
    default_ttl_s = 240
    default_frequency = 0.94
    default_weight = 0.20
    default_source_reliability = 0.86

    def fetch(self, context: Dict[str, Any], source_config: Dict[str, Any], http_client) -> Any:
        url = str(source_config.get("url", "") or "").strip()
        if not url:
            raise AdapterError("bridge source url is missing")
        headers = dict(source_config.get("headers", {}) or {})
        timeout = float(source_config.get("timeout_seconds", 5.0) or 5.0)
        retries = int(source_config.get("retry_count", 1) or 1)
        return http_client.get_json(url, headers=headers, timeout_seconds=timeout, retry_count=retries)

    def _extract_route_record(self, raw: Any, route_id: str) -> Dict[str, Any]:
        if not isinstance(raw, dict):
            raise AdapterError("bridge payload must be an object")

        routes = raw.get("routes")
        if isinstance(routes, dict) and isinstance(routes.get(route_id), dict):
            merged = dict(raw)
            merged.update(routes.get(route_id))
            return merged
        if isinstance(routes, list):
            for item in routes:
                if isinstance(item, dict) and str(item.get("route_id", "") or "") == route_id:
                    merged = dict(raw)
                    merged.update(item)
                    return merged

        return dict(raw)

    def _derive_bridge_risk(self, record: Dict[str, Any], source_cfg: Dict[str, Any]) -> float:
        if "bridge_risk_score" in record:
            return self._clamp01(self._coerce_float(record.get("bridge_risk_score"), "bridge_risk_score"))

        incidents = self._coerce_float(record.get("incidents_24h", 0.0), "incidents_24h")
        latency_ms = self._coerce_float(record.get("latency_ms", 0.0), "latency_ms")
        is_live = bool(record.get("bridge_live", record.get("is_live", True)))

        base_risk = self._coerce_float(source_cfg.get("base_risk", 0.15), "base_risk")
        incident_penalty = min(0.45, max(0.0, incidents) * 0.08)
        latency_penalty = min(0.20, max(0.0, latency_ms) / 5000.0)
        liveliness_penalty = 0.30 if not is_live else 0.0

        return self._clamp01(base_risk + incident_penalty + latency_penalty + liveliness_penalty)

    def normalize(
        self,
        raw: Any,
        context: Dict[str, Any],
        now_unix_s: int,
        source_config: Dict[str, Any] | None = None,
    ) -> List[Dict[str, Any]]:
        route_id = str(context.get("route_id", "") or "")
        if not route_id:
            raise AdapterError("context.route_id is required for bridge adapter")

        source_cfg = dict(source_config or {})
        record = self._extract_route_record(raw, route_id=route_id)
        asof_unix_s = self._asof_unix_s(record, now_unix_s=now_unix_s)
        confidence = self._confidence(
            raw=record,
            source_config=source_cfg,
            now_unix_s=now_unix_s,
            asof_unix_s=asof_unix_s,
        )
        risk_score = self._derive_bridge_risk(record, source_cfg=source_cfg)

        fact = self._make_fact(
            fact_id=f"live-bridge:risk:{route_id}:{asof_unix_s}",
            predicate="bridge_risk_score",
            args=[route_id, risk_score],
            confidence=confidence,
            source_config=source_cfg,
            asof_unix_s=asof_unix_s,
        )
        return [fact]
