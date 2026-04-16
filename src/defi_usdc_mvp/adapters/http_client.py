"""HTTP client utility for live adapters."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict

from .base import AdapterError


class HTTPClient:
    @staticmethod
    def _safe_url_for_error(url: str) -> str:
        value = str(url or "")
        if value.startswith("data:"):
            return "data:application/json,<redacted>"
        if value.startswith("file://"):
            return value
        parsed = urllib.parse.urlsplit(value)
        if not parsed.scheme:
            return value
        return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))

    def _read_local_json(self, file_url: str) -> Any:
        path_value = str(file_url[len("file://") :])
        path = Path(path_value)
        return json.loads(path.read_text(encoding="utf-8"))

    def get_json(
        self,
        url: str,
        *,
        headers: Dict[str, str] | None = None,
        timeout_seconds: float = 5.0,
        retry_count: int = 1,
    ) -> Any:
        last_error = None
        attempts = max(1, int(retry_count) + 1)
        req_headers = dict(headers or {})
        request_url = str(url or "")
        safe_url = self._safe_url_for_error(request_url)

        if request_url.startswith("file://"):
            try:
                return self._read_local_json(request_url)
            except Exception as exc:
                raise AdapterError(f"http get_json failed for file url={safe_url!r}: {exc}") from exc

        if request_url.startswith("data:application/json,"):
            try:
                encoded = request_url.split(",", 1)[1]
                return json.loads(urllib.parse.unquote(encoded))
            except Exception as exc:
                raise AdapterError(f"http get_json failed for data url={safe_url!r}: {exc}") from exc

        for attempt in range(attempts):
            try:
                request = urllib.request.Request(
                    request_url,
                    headers=req_headers,
                    method="GET",
                )
                with urllib.request.urlopen(request, timeout=float(timeout_seconds)) as response:
                    body = response.read().decode("utf-8", errors="replace")
                return json.loads(body or "{}")
            except (urllib.error.URLError, urllib.error.HTTPError, json.JSONDecodeError, TimeoutError) as exc:
                last_error = exc
                if attempt < attempts - 1:
                    time.sleep(0.25 * (attempt + 1))
                    continue
                break

        raise AdapterError(f"http get_json failed for url={safe_url!r}: {last_error}")
