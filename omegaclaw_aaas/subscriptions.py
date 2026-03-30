import json
import time
import uuid
from typing import Dict, List, Optional

from .audit import AuditLog
from .config import AppConfig
from .db import Database
from .errors import DomainError
from .tier_gating import normalize_tier, tier_at_least


class SubscriptionService:
    def __init__(self, db: Database, config: AppConfig, audit: AuditLog):
        self.db = db
        self.config = config
        self.audit = audit

    def upsert_plan(
        self,
        plan_id: str,
        name: str,
        tier: str,
        price_asi: str,
        period_days: int,
        signal_delay_seconds: int,
        features: List[str],
    ):
        tier_norm = normalize_tier(tier)
        now_ts = int(time.time())
        exists = self.db.query_one(
            "SELECT plan_id FROM subscription_plans WHERE plan_id = ?",
            (plan_id,),
        )
        if exists:
            self.db.execute(
                """
                UPDATE subscription_plans
                SET name=?,tier=?,price_asi=?,period_days=?,signal_delay_seconds=?,features_json=?,updated_at=?
                WHERE plan_id=?
                """,
                (
                    name,
                    tier_norm,
                    str(price_asi),
                    int(period_days),
                    int(signal_delay_seconds),
                    json.dumps(features, separators=(",", ":")),
                    now_ts,
                    plan_id,
                ),
            )
        else:
            self.db.execute(
                """
                INSERT INTO subscription_plans(plan_id,name,tier,price_asi,period_days,signal_delay_seconds,features_json,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?)
                """,
                (
                    plan_id,
                    name,
                    tier_norm,
                    str(price_asi),
                    int(period_days),
                    int(signal_delay_seconds),
                    json.dumps(features, separators=(",", ":")),
                    now_ts,
                    now_ts,
                ),
            )

    def list_plans(self):
        rows = self.db.query_all(
            """
            SELECT *
            FROM subscription_plans
            ORDER BY tier ASC, period_days ASC, plan_id ASC
            """
        )
        return [
            {
                "plan_id": row["plan_id"],
                "name": row["name"],
                "tier": row["tier"],
                "price_asi": row["price_asi"],
                "period_days": int(row["period_days"]),
                "signal_delay_seconds": int(row["signal_delay_seconds"]),
                "features": json.loads(row["features_json"]),
                "created_at": int(row["created_at"]),
                "updated_at": int(row["updated_at"]),
            }
            for row in rows
        ]

    def bootstrap_default_plans(self):
        self.upsert_plan(
            "basic-monthly",
            "Basic Monthly",
            "basic",
            "100",
            self.config.default_subscription_days,
            300,
            ["signal_feed", "baseline_strategy", "limited_instruments", "delayed_signals"],
        )
        self.upsert_plan(
            "pro-monthly",
            "Pro Monthly",
            "pro",
            "300",
            self.config.default_subscription_days,
            0,
            ["signal_feed", "multi_strategy", "multi_venue", "realtime_signals", "execution_assist"],
        )
        self.upsert_plan(
            "premium-monthly",
            "Premium Monthly",
            "premium",
            "900",
            self.config.default_subscription_days,
            0,
            [
                "signal_feed",
                "multi_strategy",
                "multi_venue",
                "realtime_signals",
                "execution_assist",
                "advanced_analytics",
                "risk_presets",
                "priority_access",
            ],
        )

    def record_subscription_event(
        self,
        wallet_address: str,
        plan_id: str,
        event_type: str,
        tx_hash: str,
        timestamp: Optional[int] = None,
        metadata: Optional[Dict] = None,
        trace_id: str = "",
    ):
        now_ts = int(time.time()) if timestamp is None else int(timestamp)
        plan = self.db.query_one("SELECT plan_id FROM subscription_plans WHERE plan_id = ?", (plan_id,))
        if not plan:
            raise DomainError("unknown_plan", f"unknown subscription plan: {plan_id}")
        event_id = uuid.uuid4().hex
        self.db.execute(
            """
            INSERT INTO subscription_events(event_id,wallet_address,plan_id,event_type,tx_hash,timestamp,metadata_json)
            VALUES(?,?,?,?,?,?,?)
            """,
            (
                event_id,
                wallet_address.lower(),
                plan_id,
                str(event_type or "").strip().lower(),
                tx_hash,
                now_ts,
                json.dumps(metadata or {}, separators=(",", ":")),
            ),
        )
        self.audit.write(
            "subscription.event_recorded",
            "system",
            trace_id,
            {
                "event_id": event_id,
                "wallet_address": wallet_address.lower(),
                "plan_id": plan_id,
                "event_type": event_type,
                "tx_hash": tx_hash,
            },
        )
        return event_id

    def sync_wallet_entitlement(self, wallet_address: str, trace_id: str = ""):
        wallet = self.db.query_one(
            "SELECT user_id, address FROM wallets WHERE address = ?",
            (wallet_address.lower(),),
        )
        if not wallet:
            raise DomainError("wallet_not_found", "wallet is not linked to a user", 404)

        event = self.db.query_one(
            "SELECT * FROM subscription_events WHERE wallet_address = ? ORDER BY timestamp DESC LIMIT 1",
            (wallet_address.lower(),),
        )
        if not event:
            raise DomainError("event_not_found", "no subscription events for wallet", 404)

        plan = self.db.query_one(
            "SELECT * FROM subscription_plans WHERE plan_id = ?",
            (event["plan_id"],),
        )
        if not plan:
            raise DomainError("plan_not_found", "event references missing plan", 500)

        now_ts = int(time.time())
        starts_at = int(event["timestamp"])
        ends_at = starts_at + int(plan["period_days"]) * 86400
        event_type = str(event["event_type"] or "").lower()

        if event_type == "cancel":
            status = "canceled"
            ends_at = min(ends_at, now_ts)
        elif now_ts <= ends_at:
            status = "active"
        elif now_ts <= ends_at + self.config.entitlement_grace_seconds:
            status = "grace"
        else:
            status = "expired"

        entitlement_id = uuid.uuid4().hex
        self.db.execute(
            """
            INSERT INTO subscription_entitlements(entitlement_id,user_id,wallet_address,plan_id,tier,status,starts_at,ends_at,source_event_id,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                entitlement_id,
                wallet["user_id"],
                wallet["address"],
                plan["plan_id"],
                plan["tier"],
                status,
                starts_at,
                ends_at,
                event["event_id"],
                now_ts,
                now_ts,
            ),
        )
        self.audit.write(
            "subscription.entitlement_synced",
            wallet["user_id"],
            trace_id,
            {
                "entitlement_id": entitlement_id,
                "wallet_address": wallet["address"],
                "plan_id": plan["plan_id"],
                "tier": plan["tier"],
                "status": status,
            },
        )
        return {
            "entitlement_id": entitlement_id,
            "user_id": wallet["user_id"],
            "wallet_address": wallet["address"],
            "plan_id": plan["plan_id"],
            "tier": plan["tier"],
            "status": status,
            "starts_at": starts_at,
            "ends_at": ends_at,
        }

    def active_entitlement_for_user(self, user_id: str):
        row = self.db.query_one(
            """
            SELECT * FROM subscription_entitlements
            WHERE user_id = ?
            ORDER BY updated_at DESC
            LIMIT 1
            """,
            (user_id,),
        )
        if not row:
            return None
        return {
            "entitlement_id": row["entitlement_id"],
            "user_id": row["user_id"],
            "wallet_address": row["wallet_address"],
            "plan_id": row["plan_id"],
            "tier": row["tier"],
            "status": row["status"],
            "starts_at": row["starts_at"],
            "ends_at": row["ends_at"],
        }

    def entitlement_for_user(self, user_id: str):
        ent = self.active_entitlement_for_user(user_id)
        if not ent:
            return None
        now_ts = int(time.time())
        if ent["status"] in ("canceled", "expired"):
            return ent
        if now_ts <= ent["ends_at"]:
            ent["status"] = "active"
            return ent
        if now_ts <= ent["ends_at"] + self.config.entitlement_grace_seconds:
            ent["status"] = "grace"
            return ent
        ent["status"] = "expired"
        return ent

    def tier_for_user(self, user_id: str):
        ent = self.entitlement_for_user(user_id)
        if not ent:
            return None
        if ent["status"] not in ("active", "grace"):
            return None
        return normalize_tier(ent["tier"])

    def require_tier(self, user_id: str, required_tier: str):
        user_tier = self.tier_for_user(user_id)
        if not user_tier:
            raise DomainError("no_entitlement", "active subscription entitlement is required", 403)
        if not tier_at_least(user_tier, required_tier):
            raise DomainError(
                "tier_locked",
                f"requires {normalize_tier(required_tier)} tier or higher",
                403,
                {"required_tier": normalize_tier(required_tier), "user_tier": user_tier},
            )
        return user_tier
