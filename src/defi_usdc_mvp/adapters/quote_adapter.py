"""Quote adapter for slippage and liquidity facts."""

from __future__ import annotations

from typing import Any, Dict, List

from .base import AdapterError, BaseAdapter


class QuoteAdapter(BaseAdapter):
    name = "quote"
    default_ttl_s = 120
    default_frequency = 0.95
    default_weight = 0.18
    default_source_reliability = 0.90

    def fetch(self, context: Dict[str, Any], source_config: Dict[str, Any], http_client) -> Any:
        url = str(source_config.get("url", "") or "").strip()
        if not url:
            raise AdapterError("quote source url is missing")
        headers = dict(source_config.get("headers", {}) or {})
        timeout = float(source_config.get("timeout_seconds", 5.0) or 5.0)
        retries = int(source_config.get("retry_count", 1) or 1)
        return http_client.get_json(url, headers=headers, timeout_seconds=timeout, retry_count=retries)

    def _extract_route_record(self, raw: Any, route_id: str) -> Dict[str, Any]:
        if not isinstance(raw, dict):
            raise AdapterError("quote payload must be an object")

        candidates: List[Dict[str, Any]] = []
        if isinstance(raw.get("quotes"), list):
            for item in raw["quotes"]:
                if isinstance(item, dict):
                    candidates.append(item)
        if isinstance(raw.get("routes"), list):
            for item in raw["routes"]:
                if isinstance(item, dict):
                    candidates.append(item)

        if candidates:
            for item in candidates:
                if str(item.get("route_id", "") or "") == route_id:
                    merged = dict(raw)
                    merged.update(item)
                    return merged
            merged = dict(raw)
            merged.update(candidates[0])
            return merged

        return dict(raw)

    def _required_float(self, record: Dict[str, Any], keys: List[str], field: str) -> float:
        for key in keys:
            if key in record:
                return self._coerce_float(record.get(key), field)
        raise AdapterError(f"quote payload missing {field}")

    def normalize(
        self,
        raw: Any,
        context: Dict[str, Any],
        now_unix_s: int,
        source_config: Dict[str, Any] | None = None,
    ) -> List[Dict[str, Any]]:
        route_id = str(context.get("route_id", "") or "")
        session_id = str(context.get("session_id", "") or "")
        if not route_id:
            raise AdapterError("context.route_id is required for quote adapter")

        source_cfg = dict(source_config or {})
        record = self._extract_route_record(raw, route_id=route_id)
        slippage_bps = self._required_float(
            record,
            ["slippage_bps_estimate", "slippage_bps", "estimated_slippage_bps"],
            "slippage_bps",
        )
        liquidity_usd = self._required_float(
            record,
            ["pool_liquidity_usd", "liquidity_usd", "route_liquidity_usd"],
            "liquidity_usd",
        )

        asof_unix_s = self._asof_unix_s(record, now_unix_s=now_unix_s)
        confidence = self._confidence(
            raw=record,
            source_config=source_cfg,
            now_unix_s=now_unix_s,
            asof_unix_s=asof_unix_s,
        )

        facts = [
            self._make_fact(
                fact_id=f"live-quote:slippage:{route_id}:{asof_unix_s}",
                predicate="slippage_bps_estimate",
                args=[route_id, float(slippage_bps)],
                confidence=confidence,
                source_config=source_cfg,
                asof_unix_s=asof_unix_s,
            ),
            self._make_fact(
                fact_id=f"live-quote:liquidity:{route_id}:{asof_unix_s}",
                predicate="pool_liquidity_usd",
                args=[route_id, float(liquidity_usd)],
                confidence=confidence,
                source_config=source_cfg,
                asof_unix_s=asof_unix_s,
            ),
        ]

        # Optional quote-side trust signal.
        if "router_output_trusted" in record and session_id:
            router_trust = self._coerce_float(record.get("router_output_trusted"), "router_output_trusted")
            facts.append(
                self._make_fact(
                    fact_id=f"live-quote:router-trust:{session_id}:{asof_unix_s}",
                    predicate="router_output_trusted",
                    args=[session_id, self._clamp01(router_trust)],
                    confidence=confidence,
                    source_config=source_cfg,
                    asof_unix_s=asof_unix_s,
                )
            )

        return facts
