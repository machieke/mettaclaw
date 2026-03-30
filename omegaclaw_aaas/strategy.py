import json
import time
import uuid
from typing import Dict, Optional

from .audit import AuditLog
from .db import Database


class StrategyService:
    def __init__(self, db: Database, audit: AuditLog):
        self.db = db
        self.audit = audit

    def bootstrap_baseline(self):
        now_ts = int(time.time())
        strategy_id = "baseline-momentum"
        exists = self.db.query_one("SELECT strategy_id FROM strategies WHERE strategy_id = ?", (strategy_id,))
        if not exists:
            self.db.execute(
                "INSERT INTO strategies(strategy_id,name,description,is_enabled,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                (
                    strategy_id,
                    "Baseline Momentum",
                    "Simple two-point momentum with deterministic confidence scoring.",
                    1,
                    now_ts,
                    now_ts,
                ),
            )

        version = self.db.query_one(
            "SELECT strategy_version_id FROM strategy_versions WHERE strategy_id = ? AND is_active = 1",
            (strategy_id,),
        )
        if not version:
            strategy_version_id = uuid.uuid4().hex
            self.db.execute(
                """
                INSERT INTO strategy_versions(strategy_version_id,strategy_id,version,config_json,is_active,created_at)
                VALUES(?,?,?,?,?,?)
                """,
                (
                    strategy_version_id,
                    strategy_id,
                    "1.0.0",
                    json.dumps({"kind": "momentum", "min_move_pct": 0.001}, separators=(",", ":")),
                    1,
                    now_ts,
                ),
            )

    def active_strategy_version(self, strategy_id: str = "baseline-momentum"):
        row = self.db.query_one(
            """
            SELECT sv.strategy_version_id, sv.version, sv.config_json, s.strategy_id, s.is_enabled
            FROM strategy_versions sv
            JOIN strategies s ON s.strategy_id = sv.strategy_id
            WHERE sv.strategy_id = ? AND sv.is_active = 1
            LIMIT 1
            """,
            (strategy_id,),
        )
        if not row:
            return None
        return {
            "strategy_id": row["strategy_id"],
            "strategy_version_id": row["strategy_version_id"],
            "strategy_version": row["version"],
            "config": json.loads(row["config_json"]),
            "is_enabled": bool(row["is_enabled"]),
        }

    def evaluate_momentum(self, older_price: float, newer_price: float) -> Optional[Dict]:
        if older_price <= 0:
            return None
        move = (float(newer_price) - float(older_price)) / float(older_price)
        if abs(move) < 0.001:
            direction = "flat"
            confidence = 0.5
        elif move > 0:
            direction = "long"
            confidence = min(0.99, 0.55 + abs(move) * 50.0)
        else:
            direction = "short"
            confidence = min(0.99, 0.55 + abs(move) * 50.0)

        invalidation_multiplier = 0.997 if direction == "long" else 1.003
        invalidation = newer_price * invalidation_multiplier

        if direction == "long":
            targets = [newer_price * 1.004, newer_price * 1.008]
        elif direction == "short":
            targets = [newer_price * 0.996, newer_price * 0.992]
        else:
            targets = [newer_price]

        if confidence >= 0.8:
            tier = "basic"
        elif confidence >= 0.65:
            tier = "pro"
        else:
            tier = "premium"

        return {
            "direction": direction,
            "confidence": round(confidence, 4),
            "entry_reference": round(float(newer_price), 6),
            "invalidation_level": round(float(invalidation), 6),
            "take_profit_targets": [round(float(x), 6) for x in targets],
            "subscription_tier_visibility": tier,
            "rationale": {
                "older_price": float(older_price),
                "newer_price": float(newer_price),
                "move_pct": round(move * 100.0, 4),
            },
        }
