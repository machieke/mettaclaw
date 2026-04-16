"""Gas adapter for migration execution cost facts."""

from __future__ import annotations

from typing import Any, Dict, List

from .base import AdapterError, BaseAdapter


class GasAdapter(BaseAdapter):
    name = "gas"
    default_ttl_s = 180
    default_frequency = 0.95
    default_weight = 0.15
    default_source_reliability = 0.90

    def fetch(self, context: Dict[str, Any], source_config: Dict[str, Any], http_client) -> Any:
        url = str(source_config.get("url", "") or "").strip()
        if not url:
            raise AdapterError("gas source url is missing")
        headers = dict(source_config.get("headers", {}) or {})
        timeout = float(source_config.get("timeout_seconds", 5.0) or 5.0)
        retries = int(source_config.get("retry_count", 1) or 1)
        return http_client.get_json(url, headers=headers, timeout_seconds=timeout, retry_count=retries)

    def _extract_chain_record(self, raw: Any, chain: str) -> Dict[str, Any]:
        if not isinstance(raw, dict):
            raise AdapterError("gas payload must be an object")

        if "chains" in raw and isinstance(raw.get("chains"), dict):
            chain_record = raw["chains"].get(chain)
            if isinstance(chain_record, dict):
                merged = dict(raw)
                merged.update(chain_record)
                return merged
        return dict(raw)

    def _derive_gas_usd(self, record: Dict[str, Any], source_config: Dict[str, Any]) -> float:
        direct_keys = (
            "gas_cost_usd_estimate",
            "gas_cost_usd",
            "estimated_gas_usd",
            "gas_usd",
        )
        for key in direct_keys:
            if key in record:
                return self._coerce_float(record.get(key), key)

        gas_units = self._coerce_float(source_config.get("gas_units", 250_000), "gas_units")

        gwei = None
        for key in ("max_fee_gwei", "gas_gwei", "standard_gwei", "base_fee_gwei"):
            if key in record:
                gwei = self._coerce_float(record.get(key), key)
                break

        token_price_usd = None
        for key in ("native_token_price_usd", "eth_price_usd", "token_price_usd"):
            if key in record:
                token_price_usd = self._coerce_float(record.get(key), key)
                break
        if token_price_usd is None:
            token_price_usd = self._coerce_float(source_config.get("native_token_price_usd", 0.0), "native_token_price_usd")

        if gwei is None:
            raise AdapterError("gas payload missing gas USD and gwei fields")
        if token_price_usd <= 0.0:
            raise AdapterError("gas payload missing native token USD price")

        return float(gas_units) * float(gwei) * 1e-9 * float(token_price_usd)

    def normalize(
        self,
        raw: Any,
        context: Dict[str, Any],
        now_unix_s: int,
        source_config: Dict[str, Any] | None = None,
    ) -> List[Dict[str, Any]]:
        chain = str(context.get("chain", "") or "")
        if not chain:
            raise AdapterError("context.chain is required for gas adapter")

        source_cfg = dict(source_config or {})
        record = self._extract_chain_record(raw, chain=chain)
        gas_usd = self._derive_gas_usd(record, source_config=source_cfg)
        asof_unix_s = self._asof_unix_s(record, now_unix_s=now_unix_s)
        confidence = self._confidence(
            raw=record,
            source_config=source_cfg,
            now_unix_s=now_unix_s,
            asof_unix_s=asof_unix_s,
        )

        fact_id = f"live-gas:{chain}:{asof_unix_s}"
        return [
            self._make_fact(
                fact_id=fact_id,
                predicate="gas_cost_usd_estimate",
                args=[chain, float(gas_usd)],
                confidence=confidence,
                source_config=source_cfg,
                asof_unix_s=asof_unix_s,
            )
        ]
