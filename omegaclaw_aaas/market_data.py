import json
import time
import uuid
from typing import Dict, List, Optional

from .audit import AuditLog
from .db import Database


class MarketDataService:
    def __init__(self, db: Database, audit: AuditLog):
        self.db = db
        self.audit = audit

    def ingest_tick(
        self,
        venue: str,
        instrument: str,
        price: float,
        timestamp: Optional[int] = None,
        metadata: Optional[Dict] = None,
        trace_id: str = "",
    ):
        now_ts = int(time.time()) if timestamp is None else int(timestamp)
        snapshot_id = uuid.uuid4().hex
        self.db.execute(
            """
            INSERT INTO market_data_snapshots(snapshot_id,venue,instrument,price,timestamp,metadata_json)
            VALUES(?,?,?,?,?,?)
            """,
            (
                snapshot_id,
                str(venue).strip().lower(),
                str(instrument).strip().upper(),
                float(price),
                now_ts,
                json.dumps(metadata or {}, separators=(",", ":")),
            ),
        )
        self.audit.write(
            "market_data.ingested",
            "system",
            trace_id,
            {
                "snapshot_id": snapshot_id,
                "venue": venue,
                "instrument": instrument,
                "price": float(price),
                "timestamp": now_ts,
            },
        )
        return snapshot_id

    def latest(self, venue: str, instrument: str, limit: int = 2) -> List[Dict]:
        rows = self.db.query_all(
            """
            SELECT * FROM market_data_snapshots
            WHERE venue = ? AND instrument = ?
            ORDER BY timestamp DESC
            LIMIT ?
            """,
            (str(venue).strip().lower(), str(instrument).strip().upper(), int(limit)),
        )
        result = []
        for row in rows:
            result.append(
                {
                    "snapshot_id": row["snapshot_id"],
                    "venue": row["venue"],
                    "instrument": row["instrument"],
                    "price": float(row["price"]),
                    "timestamp": int(row["timestamp"]),
                    "metadata": json.loads(row["metadata_json"]),
                }
            )
        result.reverse()
        return result

    def is_stale(self, venue: str, instrument: str, max_age_seconds: int, now_ts: Optional[int] = None) -> bool:
        row = self.db.query_one(
            """
            SELECT timestamp FROM market_data_snapshots
            WHERE venue = ? AND instrument = ?
            ORDER BY timestamp DESC
            LIMIT 1
            """,
            (str(venue).strip().lower(), str(instrument).strip().upper()),
        )
        if not row:
            return True
        ts = int(row["timestamp"])
        current = int(time.time()) if now_ts is None else int(now_ts)
        return (current - ts) > int(max_age_seconds)
