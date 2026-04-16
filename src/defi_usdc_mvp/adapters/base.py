"""Base adapter classes for live source ingestion."""

from __future__ import annotations

import inspect
from typing import Any, Dict, List


class AdapterError(RuntimeError):
    """Raised when an adapter cannot fetch or normalize data."""


class BaseAdapter:
    name = "base"
    default_ttl_s = 300
    default_frequency = 0.95
    default_weight = 0.20
    default_source_reliability = 0.90

    def fetch(self, context: Dict[str, Any], source_config: Dict[str, Any], http_client) -> Any:
        raise NotImplementedError

    def normalize(self, raw: Any, context: Dict[str, Any], now_unix_s: int) -> List[Dict[str, Any]]:
        raise NotImplementedError

    def collect(self, context: Dict[str, Any], source_config: Dict[str, Any], http_client, now_unix_s: int):
        raw = self.fetch(context=context, source_config=source_config, http_client=http_client)
        normalize_params = inspect.signature(self.normalize).parameters
        if "source_config" in normalize_params:
            facts = self.normalize(
                raw=raw,
                context=context,
                now_unix_s=now_unix_s,
                source_config=source_config,
            )
        else:
            facts = self.normalize(raw=raw, context=context, now_unix_s=now_unix_s)
        if not isinstance(facts, list):
            raise AdapterError(f"adapter '{self.name}' normalize() must return list")
        return facts

    @staticmethod
    def _clamp01(value: float) -> float:
        if value < 0.0:
            return 0.0
        if value > 1.0:
            return 1.0
        return float(value)

    @staticmethod
    def _coerce_float(value: Any, field_name: str) -> float:
        try:
            return float(value)
        except Exception as exc:
            raise AdapterError(f"invalid float for {field_name}: {value!r}") from exc

    def _asof_unix_s(self, raw: Any, now_unix_s: int) -> int:
        if isinstance(raw, dict):
            for key in ("asof_unix_s", "timestamp", "ts"):
                if key in raw:
                    try:
                        return int(raw.get(key))
                    except Exception:
                        continue
        return int(now_unix_s)

    def _freshness_factor(self, *, asof_unix_s: int, now_unix_s: int, max_age_seconds: int) -> float:
        if max_age_seconds <= 0:
            return 1.0
        age = max(0, int(now_unix_s) - int(asof_unix_s))
        return self._clamp01(1.0 - (float(age) / float(max_age_seconds)))

    def _confidence(
        self,
        *,
        raw: Any,
        source_config: Dict[str, Any],
        now_unix_s: int,
        asof_unix_s: int,
    ) -> float:
        if isinstance(raw, dict):
            explicit = raw.get("confidence")
            if explicit is not None:
                return self._clamp01(self._coerce_float(explicit, "confidence"))
            consistency_raw = raw.get("consistency_factor", raw.get("consistency", 1.0))
        else:
            consistency_raw = 1.0

        source_reliability = self._coerce_float(
            source_config.get("source_reliability", self.default_source_reliability),
            "source_reliability",
        )
        max_age_seconds = int(source_config.get("max_age_seconds", self.default_ttl_s) or self.default_ttl_s)
        freshness = self._freshness_factor(
            asof_unix_s=int(asof_unix_s),
            now_unix_s=int(now_unix_s),
            max_age_seconds=max(1, max_age_seconds),
        )
        consistency = self._clamp01(self._coerce_float(consistency_raw, "consistency_factor"))
        return self._clamp01(source_reliability * freshness * consistency)

    def _make_fact(
        self,
        *,
        fact_id: str,
        predicate: str,
        args: List[Any],
        confidence: float,
        source_config: Dict[str, Any],
        asof_unix_s: int,
        frequency: float | None = None,
        weight: float | None = None,
        source: str | None = None,
        ttl_s: int | None = None,
    ) -> Dict[str, Any]:
        fact_source = (
            str(source).strip()
            if source is not None
            else str(source_config.get("source_name", f"live-{self.name}") or f"live-{self.name}")
        )
        return {
            "fact_id": str(fact_id),
            "statement": {"predicate": str(predicate), "args": list(args)},
            "frequency": self._clamp01(
                self._coerce_float(
                    source_config.get("frequency", self.default_frequency) if frequency is None else frequency,
                    "frequency",
                )
            ),
            "confidence": self._clamp01(float(confidence)),
            "weight": self._clamp01(
                self._coerce_float(
                    source_config.get("weight", self.default_weight) if weight is None else weight,
                    "weight",
                )
            ),
            "source": fact_source,
            "asof_unix_s": int(asof_unix_s),
            "ttl_s": int(source_config.get("ttl_s", self.default_ttl_s) if ttl_s is None else ttl_s),
        }
