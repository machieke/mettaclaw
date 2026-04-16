"""Risk adapter for protocol and adversarial belief facts."""

from __future__ import annotations

import time
from typing import Any, Dict, List

from .base import AdapterError, BaseAdapter
from .risk_scoring import (
    approval_need_score,
    exit_feasible_score,
    mev_risk_score,
    protocol_safety_score,
    router_trust_score,
    stale_score,
)
from .risk_sources import (
    extract_chain_tvl,
    extract_l2beat_project,
    extract_l2beat_synced_unix_s,
    extract_protocol_asof_unix_s,
    extract_status_indicator,
    extract_status_updated_unix_s,
    fetch_json_url,
)


class RiskAdapter(BaseAdapter):
    name = "risk"
    default_ttl_s = 300
    default_frequency = 0.94
    default_weight = 0.24
    default_source_reliability = 0.88

    @staticmethod
    def _is_composite_provider(source_config: Dict[str, Any]) -> bool:
        provider = str(source_config.get("provider", "") or "").strip().lower()
        return provider in {"composite_live", "dynamic_composite", "risk_fusion_v1"}

    def fetch(self, context: Dict[str, Any], source_config: Dict[str, Any], http_client) -> Any:
        if self._is_composite_provider(source_config):
            return self._fetch_composite_live(
                context=context,
                source_config=source_config,
                http_client=http_client,
            )

        url = str(source_config.get("url", "") or "").strip()
        if not url:
            raise AdapterError("risk source url is missing")
        headers = dict(source_config.get("headers", {}) or {})
        timeout = float(source_config.get("timeout_seconds", 5.0) or 5.0)
        retries = int(source_config.get("retry_count", 1) or 1)
        return http_client.get_json(url, headers=headers, timeout_seconds=timeout, retry_count=retries)

    def _fetch_composite_live(self, context: Dict[str, Any], source_config: Dict[str, Any], http_client) -> Dict[str, Any]:
        target_protocol = str(context.get("target_protocol", "") or "").strip().lower()
        source_protocol = str(context.get("source_protocol", "") or "").strip().lower()
        chain = str(context.get("chain", "") or "").strip().lower()
        if not target_protocol:
            raise AdapterError("context.target_protocol is required for composite risk provider")
        if not chain:
            raise AdapterError("context.chain is required for composite risk provider")

        timeout = float(source_config.get("timeout_seconds", 10.0) or 10.0)
        retries = int(source_config.get("retry_count", 1) or 1)
        headers = dict(source_config.get("headers", {}) or {})
        headers.setdefault(
            "User-Agent",
            "mettaclaw-risk-adapter/1.0 (+https://github.com/asi-alliance/OmegaClaw-Core)",
        )

        slug_map = dict(source_config.get("protocol_slug_map", {}) or {})
        source_slug = str(slug_map.get(source_protocol, source_protocol) or source_protocol)
        target_slug = str(slug_map.get(target_protocol, target_protocol) or target_protocol)
        protocol_url_template = str(
            source_config.get("protocol_meta_url_template", "https://api.llama.fi/protocol/{protocol_slug}") or ""
        )
        if "{protocol_slug}" not in protocol_url_template:
            raise AdapterError("composite risk provider protocol_meta_url_template must include {protocol_slug}")

        l2beat_url = str(source_config.get("l2beat_scaling_summary_url", "https://l2beat.com/api/scaling/summary") or "")
        if not l2beat_url:
            raise AdapterError("composite risk provider l2beat_scaling_summary_url is required")

        status_url = str(source_config.get("status_page_url", "https://status.circle.com/api/v2/status.json") or "")

        target_protocol_meta = fetch_json_url(
            http_client,
            protocol_url_template.format(protocol_slug=target_slug),
            timeout_seconds=timeout,
            retry_count=retries,
            headers=headers,
        )

        source_protocol_meta = None
        if source_slug and source_slug != target_slug:
            try:
                source_protocol_meta = fetch_json_url(
                    http_client,
                    protocol_url_template.format(protocol_slug=source_slug),
                    timeout_seconds=timeout,
                    retry_count=retries,
                    headers=headers,
                )
            except Exception:
                source_protocol_meta = None

        l2beat_summary = fetch_json_url(
            http_client,
            l2beat_url,
            timeout_seconds=timeout,
            retry_count=retries,
            headers=headers,
        )

        status_payload = None
        if status_url:
            try:
                status_payload = fetch_json_url(
                    http_client,
                    status_url,
                    timeout_seconds=timeout,
                    retry_count=retries,
                    headers=headers,
                )
            except Exception:
                status_payload = None

        return {
            "provider": "composite_live",
            "fetched_unix_s": int(time.time()),
            "target_protocol_meta": target_protocol_meta,
            "source_protocol_meta": source_protocol_meta,
            "l2beat_scaling_summary": l2beat_summary,
            "status_page": status_payload,
        }

    def _pick_protocol_safety(self, raw: Dict[str, Any], target_protocol: str, source_cfg: Dict[str, Any]) -> float:
        protocol_scores = raw.get("protocol_scores")
        if isinstance(protocol_scores, dict) and target_protocol in protocol_scores:
            return self._coerce_float(protocol_scores.get(target_protocol), "protocol_scores")
        if "protocol_safety_score" in raw:
            return self._coerce_float(raw.get("protocol_safety_score"), "protocol_safety_score")
        defaults = source_cfg.get("defaults", {})
        if isinstance(defaults, dict) and "protocol_safety_score" in defaults:
            return self._coerce_float(defaults.get("protocol_safety_score"), "protocol_safety_score")
        return 0.5

    def _pick_exit_feasible(self, raw: Dict[str, Any], position_id: str, source_cfg: Dict[str, Any]) -> float:
        positions = raw.get("positions")
        if isinstance(positions, dict):
            rec = positions.get(position_id)
            if isinstance(rec, dict) and "exit_feasible_score" in rec:
                return self._coerce_float(rec.get("exit_feasible_score"), "exit_feasible_score")
        if "exit_feasible_score" in raw:
            return self._coerce_float(raw.get("exit_feasible_score"), "exit_feasible_score")
        defaults = source_cfg.get("defaults", {})
        if isinstance(defaults, dict) and "exit_feasible_score" in defaults:
            return self._coerce_float(defaults.get("exit_feasible_score"), "exit_feasible_score")
        return 0.5

    def _pick_stale_score(self, raw: Dict[str, Any], now_unix_s: int, asof_unix_s: int, source_cfg: Dict[str, Any]) -> float:
        if "protocol_data_stale" in raw:
            return self._clamp01(self._coerce_float(raw.get("protocol_data_stale"), "protocol_data_stale"))

        if "data_age_s" in raw:
            data_age_s = max(0.0, self._coerce_float(raw.get("data_age_s"), "data_age_s"))
        else:
            data_age_s = float(max(0, int(now_unix_s) - int(asof_unix_s)))

        max_age = float(source_cfg.get("max_age_seconds", self.default_ttl_s) or self.default_ttl_s)
        if max_age <= 0:
            return 1.0
        return self._clamp01(data_age_s / max_age)

    def _pick_or_default(
        self,
        raw: Dict[str, Any],
        key: str,
        source_cfg: Dict[str, Any],
        fallback: float,
    ) -> float:
        if key in raw:
            return self._clamp01(self._coerce_float(raw.get(key), key))
        defaults = source_cfg.get("defaults", {})
        if isinstance(defaults, dict) and key in defaults:
            return self._clamp01(self._coerce_float(defaults.get(key), key))
        return self._clamp01(float(fallback))

    def normalize(
        self,
        raw: Any,
        context: Dict[str, Any],
        now_unix_s: int,
        source_config: Dict[str, Any] | None = None,
    ) -> List[Dict[str, Any]]:
        source_cfg = dict(source_config or {})
        if self._is_composite_provider(source_cfg):
            return self._normalize_composite_live(
                raw=raw,
                context=context,
                now_unix_s=now_unix_s,
                source_config=source_cfg,
            )

        if not isinstance(raw, dict):
            raise AdapterError("risk payload must be an object")

        target_protocol = str(context.get("target_protocol", "") or "")
        position_id = str(context.get("position_id", "position") or "position")
        route_id = str(context.get("route_id", "") or "")
        session_id = str(context.get("session_id", "") or "")

        if not target_protocol:
            raise AdapterError("context.target_protocol is required for risk adapter")

        asof_unix_s = self._asof_unix_s(raw, now_unix_s=now_unix_s)
        confidence = self._confidence(
            raw=raw,
            source_config=source_cfg,
            now_unix_s=now_unix_s,
            asof_unix_s=asof_unix_s,
        )

        safety = self._clamp01(self._pick_protocol_safety(raw, target_protocol=target_protocol, source_cfg=source_cfg))
        exit_feasible = self._clamp01(self._pick_exit_feasible(raw, position_id=position_id, source_cfg=source_cfg))
        stale = self._pick_stale_score(raw, now_unix_s=now_unix_s, asof_unix_s=asof_unix_s, source_cfg=source_cfg)
        router_trust = self._pick_or_default(raw, "router_output_trusted", source_cfg=source_cfg, fallback=0.5)
        mev_risk = self._pick_or_default(raw, "mev_risk_high", source_cfg=source_cfg, fallback=0.0)
        approval_need = self._pick_or_default(
            raw,
            "execution_should_require_approval",
            source_cfg=source_cfg,
            fallback=0.0,
        )

        facts = [
            self._make_fact(
                fact_id=f"live-risk:safety:{target_protocol}:{asof_unix_s}",
                predicate="protocol_safety_score",
                args=[target_protocol, safety],
                confidence=confidence,
                source_config=source_cfg,
                asof_unix_s=asof_unix_s,
            ),
            self._make_fact(
                fact_id=f"live-risk:exit:{position_id}:{asof_unix_s}",
                predicate="exit_feasible_score",
                args=[position_id, exit_feasible],
                confidence=confidence,
                source_config=source_cfg,
                asof_unix_s=asof_unix_s,
            ),
            self._make_fact(
                fact_id=f"live-risk:stale:primary-source:{asof_unix_s}",
                predicate="protocol_data_stale",
                args=["primary-source", stale],
                confidence=confidence,
                source_config=source_cfg,
                asof_unix_s=asof_unix_s,
            ),
            self._make_fact(
                fact_id=f"live-risk:router-trust:{session_id}:{asof_unix_s}",
                predicate="router_output_trusted",
                args=[session_id, router_trust],
                confidence=confidence,
                source_config=source_cfg,
                asof_unix_s=asof_unix_s,
            ),
            self._make_fact(
                fact_id=f"live-risk:mev:{route_id}:{asof_unix_s}",
                predicate="mev_risk_high",
                args=[route_id, mev_risk],
                confidence=confidence,
                source_config=source_cfg,
                asof_unix_s=asof_unix_s,
            ),
            self._make_fact(
                fact_id=f"live-risk:approval:migrate-usdc-yield:{asof_unix_s}",
                predicate="execution_should_require_approval",
                args=["migrate-usdc-yield", approval_need],
                confidence=confidence,
                source_config=source_cfg,
                asof_unix_s=asof_unix_s,
            ),
        ]
        return facts

    def _normalize_composite_live(
        self,
        *,
        raw: Any,
        context: Dict[str, Any],
        now_unix_s: int,
        source_config: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        if not isinstance(raw, dict):
            raise AdapterError("composite risk payload must be an object")

        target_protocol = str(context.get("target_protocol", "") or "").strip().lower()
        position_id = str(context.get("position_id", "position") or "position")
        route_id = str(context.get("route_id", "") or "")
        session_id = str(context.get("session_id", "") or "")
        chain = str(context.get("chain", "") or "").strip().lower()
        amount_usd = float(context.get("amount_usd", 0.0) or 0.0)
        if not target_protocol:
            raise AdapterError("context.target_protocol is required for risk adapter")
        if not chain:
            raise AdapterError("context.chain is required for risk adapter")

        target_protocol_meta = raw.get("target_protocol_meta")
        if not isinstance(target_protocol_meta, dict):
            raise AdapterError("composite risk payload missing target_protocol_meta")
        l2beat_summary = raw.get("l2beat_scaling_summary")
        if not isinstance(l2beat_summary, dict):
            raise AdapterError("composite risk payload missing l2beat_scaling_summary")
        status_payload = raw.get("status_page") if isinstance(raw.get("status_page"), dict) else {}

        chain_slug_map = dict(source_config.get("chain_l2beat_slug_map", {}) or {})
        chain_slug = str(chain_slug_map.get(chain, chain) or chain)
        l2beat_project = extract_l2beat_project(l2beat_summary, slug=chain_slug)
        stage_value = str(l2beat_project.get("stage", "") or "")
        risks = l2beat_project.get("risks", [])

        audits_count = int(target_protocol_meta.get("audits", 0) or 0)
        chain_tvl = float(extract_chain_tvl(target_protocol_meta, chain_name=chain))
        status_indicator = extract_status_indicator(status_payload)

        protocol_asof = extract_protocol_asof_unix_s(target_protocol_meta, chain_name=chain)
        l2beat_asof = extract_l2beat_synced_unix_s(l2beat_summary)
        status_asof = extract_status_updated_unix_s(status_payload) if status_payload else None
        asof_candidates = [v for v in (protocol_asof, l2beat_asof, status_asof) if isinstance(v, int) and v > 0]
        asof_unix_s = min(asof_candidates) if asof_candidates else int(raw.get("fetched_unix_s", now_unix_s) or now_unix_s)
        observed_age = max(0, int(now_unix_s) - int(asof_unix_s))

        safety = protocol_safety_score(
            audits_count=audits_count,
            chain_tvl_usd=chain_tvl,
            stage_value=stage_value,
            risks=risks,
        )
        exit_feasible = exit_feasible_score(
            amount_usd=amount_usd,
            chain_tvl_usd=chain_tvl,
            status_indicator=status_indicator,
        )
        stale = stale_score(
            max_age_seconds=float(source_config.get("max_age_seconds", 86_400) or 86_400),
            observed_age_seconds=float(observed_age),
        )
        router_trust = router_trust_score(
            stage_value=stage_value,
            risks=risks,
            status_indicator=status_indicator,
            base_trust=float(source_config.get("router_base_trust", 0.85) or 0.85),
        )
        mev_risk = mev_risk_score(
            stage_value=stage_value,
            risks=risks,
            router_trust=router_trust,
        )
        approval_need = approval_need_score(
            protocol_safety=safety,
            stale=stale,
            router_trust=router_trust,
            mev_risk=mev_risk,
        )

        confidence = self._confidence(
            raw={"consistency_factor": 1.0},
            source_config=source_config,
            now_unix_s=now_unix_s,
            asof_unix_s=asof_unix_s,
        )

        facts = [
            self._make_fact(
                fact_id=f"live-risk:safety:{target_protocol}:{asof_unix_s}",
                predicate="protocol_safety_score",
                args=[target_protocol, safety],
                confidence=confidence,
                source_config=source_config,
                asof_unix_s=asof_unix_s,
            ),
            self._make_fact(
                fact_id=f"live-risk:exit:{position_id}:{asof_unix_s}",
                predicate="exit_feasible_score",
                args=[position_id, exit_feasible],
                confidence=confidence,
                source_config=source_config,
                asof_unix_s=asof_unix_s,
            ),
            self._make_fact(
                fact_id=f"live-risk:stale:primary-source:{asof_unix_s}",
                predicate="protocol_data_stale",
                args=["primary-source", stale],
                confidence=confidence,
                source_config=source_config,
                asof_unix_s=asof_unix_s,
            ),
            self._make_fact(
                fact_id=f"live-risk:router-trust:{session_id}:{asof_unix_s}",
                predicate="router_output_trusted",
                args=[session_id, router_trust],
                confidence=confidence,
                source_config=source_config,
                asof_unix_s=asof_unix_s,
            ),
            self._make_fact(
                fact_id=f"live-risk:mev:{route_id}:{asof_unix_s}",
                predicate="mev_risk_high",
                args=[route_id, mev_risk],
                confidence=confidence,
                source_config=source_config,
                asof_unix_s=asof_unix_s,
            ),
            self._make_fact(
                fact_id=f"live-risk:approval:migrate-usdc-yield:{asof_unix_s}",
                predicate="execution_should_require_approval",
                args=["migrate-usdc-yield", approval_need],
                confidence=confidence,
                source_config=source_config,
                asof_unix_s=asof_unix_s,
            ),
        ]
        return facts
