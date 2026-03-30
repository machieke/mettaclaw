import json
import time
import uuid
from typing import Dict, List, Optional

from .audit import AuditLog
from .db import Database
from .errors import DomainError
from .market_data import MarketDataService
from .strategy import StrategyService
from .subscriptions import SubscriptionService
from .tier_gating import normalize_tier, signal_delay_for_tier, tier_at_least


class SignalService:
    def __init__(
        self,
        db: Database,
        audit: AuditLog,
        market_data: MarketDataService,
        strategy: StrategyService,
        subscriptions: SubscriptionService,
    ):
        self.db = db
        self.audit = audit
        self.market_data = market_data
        self.strategy = strategy
        self.subscriptions = subscriptions

    def generate_signal(self, venue: str, instrument: str, trace_id: str = ""):
        active = self.strategy.active_strategy_version()
        if not active:
            raise DomainError("strategy_missing", "no active strategy version", 500)
        if not active["is_enabled"]:
            raise DomainError("strategy_disabled", "active strategy is disabled", 503)

        points = self.market_data.latest(venue, instrument, limit=2)
        if len(points) < 2:
            return None
        result = self.strategy.evaluate_momentum(points[0]["price"], points[1]["price"])
        if not result:
            return None

        signal_id = uuid.uuid4().hex
        now_ts = points[-1]["timestamp"]
        metadata = {
            "rationale": result["rationale"],
            "source_snapshot_ids": [p["snapshot_id"] for p in points],
        }
        self.db.execute(
            """
            INSERT INTO signals(
                signal_id,venue,instrument,timestamp,direction,confidence,
                entry_reference,invalidation_level,take_profit_targets_json,
                strategy_id,strategy_version,subscription_tier_visibility,status,metadata_json
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                signal_id,
                str(venue).strip().lower(),
                str(instrument).strip().upper(),
                now_ts,
                result["direction"],
                float(result["confidence"]),
                float(result["entry_reference"]),
                float(result["invalidation_level"]),
                json.dumps(result["take_profit_targets"], separators=(",", ":")),
                active["strategy_id"],
                active["strategy_version"],
                normalize_tier(result["subscription_tier_visibility"]),
                "active",
                json.dumps(metadata, separators=(",", ":")),
            ),
        )
        self.audit.write(
            "signal.generated",
            "system",
            trace_id,
            {
                "signal_id": signal_id,
                "venue": venue,
                "instrument": instrument,
                "direction": result["direction"],
                "confidence": result["confidence"],
                "tier_visibility": normalize_tier(result["subscription_tier_visibility"]),
                "strategy_id": active["strategy_id"],
                "strategy_version": active["strategy_version"],
            },
        )
        return self.get_signal(signal_id)

    def get_signal(self, signal_id: str):
        row = self.db.query_one("SELECT * FROM signals WHERE signal_id = ?", (signal_id,))
        if not row:
            return None
        return self._row_to_signal(row)

    def query_signals(
        self,
        strategy_id: Optional[str] = None,
        instrument: Optional[str] = None,
        start_ts: Optional[int] = None,
        end_ts: Optional[int] = None,
        limit: int = 100,
    ) -> List[Dict]:
        clauses = ["1=1"]
        params = []

        if strategy_id:
            clauses.append("strategy_id = ?")
            params.append(strategy_id)
        if instrument:
            clauses.append("instrument = ?")
            params.append(str(instrument).strip().upper())
        if start_ts is not None:
            clauses.append("timestamp >= ?")
            params.append(int(start_ts))
        if end_ts is not None:
            clauses.append("timestamp <= ?")
            params.append(int(end_ts))

        params.append(int(limit))
        rows = self.db.query_all(
            f"SELECT * FROM signals WHERE {' AND '.join(clauses)} ORDER BY timestamp DESC LIMIT ?",
            tuple(params),
        )
        return [self._row_to_signal(row) for row in rows]

    def feed_for_user(self, user_id: str, now_ts: Optional[int] = None, limit: int = 50):
        current_ts = int(time.time()) if now_ts is None else int(now_ts)
        entitlement = self.subscriptions.entitlement_for_user(user_id)
        if not entitlement or entitlement["status"] not in ("active", "grace"):
            raise DomainError("entitlement_required", "an active subscription is required", 403)

        user_tier = normalize_tier(entitlement["tier"])
        delay = signal_delay_for_tier(user_tier)
        visible_cutoff = current_ts - delay

        rows = self.db.query_all(
            """
            SELECT * FROM signals
            WHERE timestamp <= ?
            ORDER BY timestamp DESC
            LIMIT ?
            """,
            (visible_cutoff, int(limit) * 3),
        )
        allowed = []
        for row in rows:
            sig = self._row_to_signal(row)
            if tier_at_least(user_tier, sig["subscription_tier_visibility"]):
                allowed.append(sig)
                if len(allowed) >= int(limit):
                    break

        for sig in allowed:
            latency_ms = max(0, (current_ts - int(sig["timestamp"])) * 1000)
            self.db.execute(
                "INSERT INTO signal_deliveries(delivery_id,signal_id,user_id,delivered_at,delivery_latency_ms) VALUES(?,?,?,?,?)",
                (uuid.uuid4().hex, sig["signal_id"], user_id, current_ts, latency_ms),
            )

        self.audit.write(
            "signal.feed_requested",
            user_id,
            "",
            {
                "user_id": user_id,
                "entitlement_tier": user_tier,
                "delay_seconds": delay,
                "signals_returned": len(allowed),
            },
        )
        return {
            "tier": user_tier,
            "delay_seconds": delay,
            "signals": allowed,
        }

    def signal_for_user(self, user_id: str, signal_id: str, now_ts: Optional[int] = None):
        current_ts = int(time.time()) if now_ts is None else int(now_ts)
        entitlement = self.subscriptions.entitlement_for_user(user_id)
        if not entitlement or entitlement["status"] not in ("active", "grace"):
            raise DomainError("entitlement_required", "an active subscription is required", 403)

        sig = self.get_signal(signal_id)
        if not sig:
            raise DomainError("signal_not_found", "signal not found", 404)

        user_tier = normalize_tier(entitlement["tier"])
        delay = signal_delay_for_tier(user_tier)
        visible_cutoff = current_ts - delay

        if int(sig["timestamp"]) > visible_cutoff:
            raise DomainError(
                "signal_not_available_yet",
                "signal is not yet available for your tier latency profile",
                403,
                {
                    "signal_timestamp": int(sig["timestamp"]),
                    "visible_after": int(sig["timestamp"]) + delay,
                    "delay_seconds": delay,
                },
            )

        if not tier_at_least(user_tier, sig["subscription_tier_visibility"]):
            raise DomainError(
                "signal_locked",
                "signal tier visibility exceeds user entitlement",
                403,
                {
                    "signal_tier": sig["subscription_tier_visibility"],
                    "user_tier": user_tier,
                },
            )

        latency_ms = max(0, (current_ts - int(sig["timestamp"])) * 1000)
        self.db.execute(
            "INSERT INTO signal_deliveries(delivery_id,signal_id,user_id,delivered_at,delivery_latency_ms) VALUES(?,?,?,?,?)",
            (uuid.uuid4().hex, sig["signal_id"], user_id, current_ts, latency_ms),
        )
        self.audit.write(
            "signal.detail_requested",
            user_id,
            "",
            {
                "user_id": user_id,
                "signal_id": sig["signal_id"],
                "entitlement_tier": user_tier,
                "delay_seconds": delay,
            },
        )
        return {
            "tier": user_tier,
            "delay_seconds": delay,
            "signal": sig,
        }

    @staticmethod
    def _row_to_signal(row):
        return {
            "signal_id": row["signal_id"],
            "venue": row["venue"],
            "instrument": row["instrument"],
            "timestamp": int(row["timestamp"]),
            "direction": row["direction"],
            "confidence": float(row["confidence"]),
            "entry_reference": float(row["entry_reference"]),
            "invalidation_level": float(row["invalidation_level"]),
            "take_profit_targets": json.loads(row["take_profit_targets_json"]),
            "strategy_id": row["strategy_id"],
            "strategy_version": row["strategy_version"],
            "subscription_tier_visibility": row["subscription_tier_visibility"],
            "status": row["status"],
            "metadata": json.loads(row["metadata_json"]),
        }
