import json
import time
import uuid
from typing import Any, Dict

from .db import Database


class AuditLog:
    def __init__(self, db: Database):
        self.db = db

    def write(self, event_type: str, actor_user_id: str, trace_id: str, payload: Dict[str, Any]):
        event_id = uuid.uuid4().hex
        now_ts = int(time.time())
        self.db.execute(
            """
            INSERT INTO audit_events(event_id,event_type,actor_user_id,trace_id,payload_json,created_at)
            VALUES(?,?,?,?,?,?)
            """,
            (
                event_id,
                event_type,
                actor_user_id or "system",
                trace_id or "",
                json.dumps(payload, separators=(",", ":")),
                now_ts,
            ),
        )
        return event_id

    def by_trace(self, trace_id: str):
        rows = self.db.query_all(
            "SELECT * FROM audit_events WHERE trace_id = ? ORDER BY created_at ASC",
            (trace_id,),
        )
        return [
            {
                "event_id": row["event_id"],
                "event_type": row["event_type"],
                "actor_user_id": row["actor_user_id"],
                "trace_id": row["trace_id"],
                "payload": json.loads(row["payload_json"]),
                "created_at": row["created_at"],
            }
            for row in rows
        ]
