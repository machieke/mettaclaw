import time
from typing import Dict, Optional

from .db import Database
from .errors import DomainError


class RateLimiter:
    def __init__(self, db: Database):
        self.db = db

    @staticmethod
    def _window_start(now_ts: int, window_seconds: int) -> int:
        return int(now_ts // window_seconds) * int(window_seconds)

    def check_or_raise(
        self,
        scope: str,
        actor_id: str,
        limit: int,
        window_seconds: int,
        now_ts: Optional[int] = None,
    ) -> Dict[str, int]:
        max_count = int(limit)
        window = int(window_seconds)
        if max_count <= 0 or window <= 0:
            return {"count": 0, "limit": max_count, "window_seconds": window, "remaining": 0, "retry_after_seconds": 0}

        actor = str(actor_id).strip()
        if not actor:
            return {"count": 0, "limit": max_count, "window_seconds": window, "remaining": 0, "retry_after_seconds": 0}

        now = int(time.time()) if now_ts is None else int(now_ts)
        window_start = self._window_start(now, window)
        window_end = window_start + window

        self.db.execute(
            """
            INSERT INTO rate_limit_counters(scope, actor_id, window_start, count, updated_at)
            VALUES(?,?,?,?,?)
            ON CONFLICT(scope, actor_id, window_start)
            DO UPDATE SET count = count + 1, updated_at = excluded.updated_at
            """,
            (str(scope).strip().lower(), actor, window_start, 1, now),
        )
        row = self.db.query_one(
            """
            SELECT count
            FROM rate_limit_counters
            WHERE scope = ? AND actor_id = ? AND window_start = ?
            """,
            (str(scope).strip().lower(), actor, window_start),
        )
        used = int(row["count"]) if row else 1
        remaining = max(0, max_count - used)
        retry_after = max(0, window_end - now)

        if used > max_count:
            raise DomainError(
                "rate_limited",
                "request rate limit exceeded for this operation",
                429,
                {
                    "scope": str(scope).strip().lower(),
                    "limit": max_count,
                    "window_seconds": window,
                    "retry_after_seconds": retry_after,
                },
            )

        return {
            "count": used,
            "limit": max_count,
            "window_seconds": window,
            "remaining": remaining,
            "retry_after_seconds": retry_after,
        }
