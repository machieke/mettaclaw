"""Connector helpers for dynamic risk signal providers."""

from __future__ import annotations

import datetime as dt
from typing import Any, Dict


def _coerce_unix_seconds(value: Any) -> int | None:
    if value is None:
        return None
    try:
        ivalue = int(value)
        if ivalue <= 0:
            return None
        return ivalue
    except Exception:
        return None


def parse_iso8601_unix_s(value: str | None) -> int | None:
    raw = str(value or "").strip()
    if not raw:
        return None
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        parsed = dt.datetime.fromisoformat(raw)
    except Exception:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return int(parsed.timestamp())


def fetch_json_url(http_client, url: str, *, timeout_seconds: float, retry_count: int, headers: Dict[str, str]) -> Any:
    return http_client.get_json(
        str(url or ""),
        headers=dict(headers or {}),
        timeout_seconds=float(timeout_seconds),
        retry_count=int(retry_count),
    )


def extract_chain_tvl(protocol_meta: Dict[str, Any], chain_name: str) -> float:
    chain_tvls = protocol_meta.get("chainTvls")
    if not isinstance(chain_tvls, dict):
        return 0.0

    target_chain = str(chain_name or "").strip().lower()
    for key, series in chain_tvls.items():
        if "-borrowed" in str(key).lower():
            continue
        if str(key).strip().lower() != target_chain:
            continue
        if isinstance(series, dict):
            tvl_points = series.get("tvl")
            if isinstance(tvl_points, list) and tvl_points:
                last = tvl_points[-1]
                if isinstance(last, dict):
                    try:
                        return float(last.get("totalLiquidityUSD", 0.0) or 0.0)
                    except Exception:
                        return 0.0
        break
    return 0.0


def extract_protocol_asof_unix_s(protocol_meta: Dict[str, Any], chain_name: str) -> int | None:
    chain_tvls = protocol_meta.get("chainTvls")
    if not isinstance(chain_tvls, dict):
        return None

    target_chain = str(chain_name or "").strip().lower()
    for key, series in chain_tvls.items():
        if "-borrowed" in str(key).lower():
            continue
        if str(key).strip().lower() != target_chain:
            continue
        if isinstance(series, dict):
            tvl_points = series.get("tvl")
            if isinstance(tvl_points, list) and tvl_points:
                last = tvl_points[-1]
                if isinstance(last, dict):
                    return _coerce_unix_seconds(last.get("date"))
        break
    return None


def extract_l2beat_project(summary_payload: Dict[str, Any], slug: str) -> Dict[str, Any]:
    projects = summary_payload.get("projects")
    if isinstance(projects, dict):
        project = projects.get(slug)
        if isinstance(project, dict):
            return project
    return {}


def extract_l2beat_synced_unix_s(summary_payload: Dict[str, Any]) -> int | None:
    chart = summary_payload.get("chart")
    if isinstance(chart, dict):
        synced = chart.get("syncedUntil")
        return _coerce_unix_seconds(synced)
    return None


def extract_status_indicator(status_payload: Dict[str, Any]) -> str:
    status = status_payload.get("status")
    if not isinstance(status, dict):
        return ""
    return str(status.get("indicator", "") or "")


def extract_status_updated_unix_s(status_payload: Dict[str, Any]) -> int | None:
    page = status_payload.get("page")
    if isinstance(page, dict):
        return parse_iso8601_unix_s(page.get("updated_at"))
    return None
