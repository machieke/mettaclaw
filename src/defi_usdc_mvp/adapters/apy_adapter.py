"""APY adapter for USDC strategy facts."""

from __future__ import annotations

from typing import Any, Dict, List

from .base import AdapterError, BaseAdapter


class APYAdapter(BaseAdapter):
    name = "apy"
    default_ttl_s = 900
    default_frequency = 0.98
    default_weight = 0.40
    default_source_reliability = 0.92

    def fetch(self, context: Dict[str, Any], source_config: Dict[str, Any], http_client) -> Any:
        url = str(source_config.get("url", "") or "").strip()
        if not url:
            raise AdapterError("apy source url is missing")
        headers = dict(source_config.get("headers", {}) or {})
        timeout = float(source_config.get("timeout_seconds", 5.0) or 5.0)
        retries = int(source_config.get("retry_count", 1) or 1)
        return http_client.get_json(url, headers=headers, timeout_seconds=timeout, retry_count=retries)

    def _extract_defillama_pools(
        self,
        raw: Any,
        *,
        context: Dict[str, Any],
        source_config: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        if not isinstance(raw, dict):
            raise AdapterError("defillama apy payload must be an object")
        data = raw.get("data")
        if not isinstance(data, list):
            raise AdapterError("defillama apy payload missing data list")

        chain = str(context.get("chain", "") or "").strip().lower()
        source_protocol = str(context.get("source_protocol", "") or "").strip().lower()
        target_protocol = str(context.get("target_protocol", "") or "").strip().lower()
        wanted_protocols = {p for p in (source_protocol, target_protocol) if p}
        apy_is_percent = bool(source_config.get("apy_is_percent", True))

        best_by_protocol: Dict[str, Dict[str, Any]] = {}
        for item in data:
            if not isinstance(item, dict):
                continue
            protocol = str(item.get("project", "") or "").strip().lower()
            if wanted_protocols and protocol not in wanted_protocols:
                continue
            symbol = str(item.get("symbol", "") or "").strip().upper()
            if symbol != "USDC":
                continue
            item_chain = str(item.get("chain", "") or "").strip().lower()
            if chain and item_chain and item_chain != chain:
                continue
            try:
                apy_value = float(item.get("apy"))
            except Exception:
                continue
            apy = (apy_value / 100.0) if apy_is_percent else apy_value

            picked = dict(item)
            picked["protocol"] = protocol
            picked["asset"] = "USDC"
            picked["chain"] = item_chain or chain
            picked["apy"] = apy

            prev = best_by_protocol.get(protocol)
            if prev is None or float(picked["apy"]) > float(prev.get("apy", 0.0)):
                best_by_protocol[protocol] = picked

        pools = list(best_by_protocol.values())
        if not pools:
            raise AdapterError("defillama apy adapter produced zero facts")
        return pools

    def normalize(
        self,
        raw: Any,
        context: Dict[str, Any],
        now_unix_s: int,
        source_config: Dict[str, Any] | None = None,
    ) -> List[Dict[str, Any]]:
        chain = str(context.get("chain", "") or "")
        source_protocol = str(context.get("source_protocol", "") or "")
        target_protocol = str(context.get("target_protocol", "") or "")
        wanted = {source_protocol, target_protocol}
        wanted_lower = {str(p).lower() for p in wanted if str(p)}
        source_cfg = dict(source_config or {})
        provider = str(source_cfg.get("provider", "") or "").strip().lower()

        if provider in {"defillama", "defillama_yields"}:
            pools = self._extract_defillama_pools(raw, context=context, source_config=source_cfg)
        elif isinstance(raw, dict):
            pools = raw.get("pools", [])
        elif isinstance(raw, list):
            pools = raw
        else:
            raise AdapterError("apy payload must be object/list")

        out: List[Dict[str, Any]] = []
        for item in list(pools or []):
            if not isinstance(item, dict):
                continue
            protocol = str(item.get("protocol", "") or "")
            asset = str(item.get("asset", "") or "")
            item_chain = str(item.get("chain", "") or "")
            if wanted and protocol not in wanted and str(protocol).lower() not in wanted_lower:
                continue
            if asset.upper() != "USDC":
                continue
            if chain and item_chain and str(item_chain).lower() != str(chain).lower():
                continue
            try:
                apy = float(item.get("apy"))
            except Exception:
                continue

            asof_unix_s = self._asof_unix_s(item, now_unix_s=now_unix_s)
            confidence = self._confidence(
                raw=item,
                source_config=source_cfg,
                now_unix_s=now_unix_s,
                asof_unix_s=asof_unix_s,
            )
            fact_id = f"live-apy:{protocol}:{asset}:{item_chain or chain}:{asof_unix_s}"
            out.append(
                self._make_fact(
                    fact_id=fact_id,
                    predicate="apy",
                    args=[protocol, asset, item_chain or chain, apy],
                    confidence=confidence,
                    source_config=source_cfg,
                    asof_unix_s=asof_unix_s,
                )
            )

        if not out:
            raise AdapterError("apy adapter produced zero facts")
        return out
