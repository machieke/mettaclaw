import json
import os
import time
import uuid
from typing import Any, Callable, Dict, Optional

from .adapters import AdapterRegistry
from .adapters.evm_perp import EvmPerpAdapter
from .adapters.mock import MockVenueAdapter
from .admin import AdminService
from .audit import AuditLog
from .auth import AuthService
from .config import AppConfig
from .db import Database
from .errors import DomainError
from .execution import ExecutionService
from .idempotency import IdempotencyStore
from .market_data import MarketDataService
from .rate_limit import RateLimiter
from .responses import error, ok
from .risk import RiskEngine
from .signals import SignalService
from .strategy import StrategyService
from .subscriptions import SubscriptionService


class OmegaClawService:
    def __init__(self, config: Optional[AppConfig] = None):
        self.config = config or AppConfig.from_env()
        self.db = Database(self.config.database_path)
        self.db.run_migrations()

        self.audit = AuditLog(self.db)
        self.auth = AuthService(self.db, self.config, self.audit)
        self.subscriptions = SubscriptionService(self.db, self.config, self.audit)
        self.market_data = MarketDataService(self.db, self.audit)
        self.strategy = StrategyService(self.db, self.audit)
        self.signals = SignalService(self.db, self.audit, self.market_data, self.strategy, self.subscriptions)
        self.adapters = AdapterRegistry()
        self.risk = RiskEngine(self.db, self.audit)
        self.admin = AdminService(self.db, self.audit)
        self.idempotency = IdempotencyStore(self.db)
        self.rate_limiter = RateLimiter(self.db)
        self.execution = ExecutionService(
            self.db,
            self.config,
            self.audit,
            self.adapters,
            self.subscriptions,
            self.signals,
            self.risk,
            self.admin,
        )

    def bootstrap(self):
        self.subscriptions.bootstrap_default_plans()
        self.strategy.bootstrap_baseline()
        self.risk.bootstrap_default_policies()

        mock = MockVenueAdapter("mock_perp")
        self.adapters.register(mock)
        self.execution.upsert_venue("mock_perp", "Mock Perp Venue", mock.capability_matrix(), enabled=True)

        if os.getenv("OMEGACLAW_ENABLE_EVM_ADAPTER", "0").strip() == "1":
            protocol = os.getenv("OMEGACLAW_EVM_PROTOCOL", "gmx").strip().lower() or "gmx"
            collateral_symbol = os.getenv("OMEGACLAW_EVM_COLLATERAL_SYMBOL", "USDC").strip().upper() or "USDC"
            slippage_bps_raw = os.getenv("OMEGACLAW_EVM_MAX_SLIPPAGE_BPS", "50").strip()
            try:
                slippage_bps = int(slippage_bps_raw)
            except Exception:
                slippage_bps = 50
            self.register_evm_perp_adapter(
                protocol=protocol,
                collateral_symbol=collateral_symbol,
                default_slippage_bps=slippage_bps,
                enabled=True,
            )

    def close(self):
        self.db.close()

    def register_evm_perp_adapter(
        self,
        protocol: str = "gmx",
        collateral_symbol: str = "USDC",
        default_slippage_bps: int = 50,
        enabled: bool = True,
    ):
        adapter = EvmPerpAdapter(
            protocol=protocol,
            collateral_symbol=collateral_symbol,
            default_slippage_bps=int(default_slippage_bps),
        )
        self.adapters.register(adapter)
        venue_name = "EVM Perp ({})".format(adapter.protocol)
        self.execution.upsert_venue(
            adapter.venue_key,
            venue_name,
            adapter.capability_matrix(),
            enabled=enabled,
        )
        return {
            "venue_key": adapter.venue_key,
            "protocol": adapter.protocol,
            "collateral_symbol": adapter.collateral_symbol,
            "enabled": bool(enabled),
        }

    def connect_wallet(self, wallet_address: str, trace_id: str = ""):
        self._enforce_wallet_challenge_rate_limit(wallet_address)
        challenge = self.auth.issue_wallet_challenge(wallet_address, trace_id=trace_id)
        signature = self.auth.expected_signature(wallet_address, challenge["challenge"])
        session = self.auth.verify_wallet_signature(
            wallet_address,
            challenge["challenge_id"],
            signature,
            trace_id=trace_id,
        )
        return {"challenge": challenge, "session": session}

    def connect_wallet_with_signature(
        self,
        wallet_address: str,
        signer: Callable[[str, str], str],
        trace_id: str = "",
    ):
        self._enforce_wallet_challenge_rate_limit(wallet_address)
        challenge = self.auth.issue_wallet_challenge(wallet_address, trace_id=trace_id)
        signature = signer(wallet_address, challenge["challenge"])
        session = self.auth.verify_wallet_signature(
            wallet_address,
            challenge["challenge_id"],
            signature,
            trace_id=trace_id,
        )
        return {"challenge": challenge, "session": session}

    def user_from_session(self, session_id: str):
        return self.auth.user_from_session(session_id)

    def _enforce_wallet_challenge_rate_limit(self, wallet_address: str):
        wallet = str(wallet_address).strip().lower()
        self.rate_limiter.check_or_raise(
            scope="auth.wallet_challenge",
            actor_id=wallet,
            limit=self.config.wallet_challenge_rate_limit_count,
            window_seconds=self.config.wallet_challenge_rate_limit_window_seconds,
        )

    def record_subscription(
        self,
        wallet_address: str,
        plan_id: str,
        tx_hash: str,
        event_type: str = "purchase",
        timestamp: Optional[int] = None,
        trace_id: str = "",
    ):
        event_id = self.subscriptions.record_subscription_event(
            wallet_address=wallet_address,
            plan_id=plan_id,
            event_type=event_type,
            tx_hash=tx_hash,
            timestamp=timestamp,
            trace_id=trace_id,
        )
        entitlement = self.subscriptions.sync_wallet_entitlement(wallet_address, trace_id=trace_id)
        return {"event_id": event_id, "entitlement": entitlement}

    def subscription_status(self, session_id: str):
        user = self.auth.user_from_session(session_id)
        entitlement = self.subscriptions.entitlement_for_user(user["user_id"])
        if not entitlement:
            return {
                "user_id": user["user_id"],
                "wallet_address": user["wallet_address"],
                "entitlement": None,
                "plan": None,
            }
        plan = self.db.query_one(
            """
            SELECT plan_id, name, tier, price_asi, period_days, signal_delay_seconds, features_json
            FROM subscription_plans
            WHERE plan_id = ?
            """,
            (entitlement["plan_id"],),
        )
        plan_payload = None
        if plan:
            plan_payload = {
                "plan_id": plan["plan_id"],
                "name": plan["name"],
                "tier": plan["tier"],
                "price_asi": plan["price_asi"],
                "period_days": int(plan["period_days"]),
                "signal_delay_seconds": int(plan["signal_delay_seconds"]),
                "features": json.loads(plan["features_json"]),
            }
        return {
            "user_id": user["user_id"],
            "wallet_address": user["wallet_address"],
            "entitlement": entitlement,
            "plan": plan_payload,
        }

    def ingest_and_generate_signal(
        self,
        venue: str,
        instrument: str,
        price: float,
        timestamp: Optional[int] = None,
        trace_id: str = "",
    ):
        self.market_data.ingest_tick(
            venue=venue,
            instrument=instrument,
            price=float(price),
            timestamp=timestamp,
            trace_id=trace_id,
        )
        return self.signals.generate_signal(venue, instrument, trace_id=trace_id)

    def signal_feed(self, session_id: str, now_ts: Optional[int] = None, limit: int = 50):
        user = self.auth.user_from_session(session_id)
        return self.signals.feed_for_user(user["user_id"], now_ts=now_ts, limit=limit)

    def signal_detail(self, session_id: str, signal_id: str, now_ts: Optional[int] = None):
        user = self.auth.user_from_session(session_id)
        return self.signals.signal_for_user(user["user_id"], signal_id=signal_id, now_ts=now_ts)

    def create_execution_intent(
        self,
        session_id: str,
        signal_id: str,
        venue_key: str,
        notional_wei: str,
        leverage_x: int,
        side: Optional[str] = None,
        idempotency_key: Optional[str] = None,
        trace_id: str = "",
    ):
        user = self.auth.user_from_session(session_id)
        payload: Dict[str, Any] = {
            "signal_id": str(signal_id).strip(),
            "venue_key": str(venue_key).strip().lower(),
            "notional_wei": str(notional_wei).strip(),
            "leverage_x": int(leverage_x),
            "side": str(side).strip().lower() if side is not None else "",
        }

        def _create_intent():
            self.rate_limiter.check_or_raise(
                scope="execution.intent.create",
                actor_id=user["user_id"],
                limit=self.config.execution_intent_rate_limit_count,
                window_seconds=self.config.execution_intent_rate_limit_window_seconds,
            )
            return self.execution.create_intent(
                user_id=user["user_id"],
                signal_id=payload["signal_id"],
                venue_key=payload["venue_key"],
                notional_wei=payload["notional_wei"],
                leverage_x=payload["leverage_x"],
                side=payload["side"] or None,
                trace_id=trace_id,
            )

        return self.idempotency.execute(
            operation="execution.intent.create",
            owner_id=user["user_id"],
            idempotency_key=idempotency_key,
            request_payload=payload,
            producer=_create_intent,
        )

    def execute_intent(self, session_id: str, intent_id: str, approved: bool = True, trace_id: str = ""):
        user = self.auth.user_from_session(session_id)
        return self.execution.execute_intent(
            user_id=user["user_id"],
            intent_id=intent_id,
            user_approved=bool(approved),
            trace_id=trace_id,
        )

    def execution_history(self, session_id: str):
        user = self.auth.user_from_session(session_id)
        rows = self.db.query_all(
            "SELECT intent_id FROM execution_intents WHERE user_id = ? ORDER BY created_at DESC",
            (user["user_id"],),
        )
        history = []
        for row in rows:
            intent_id = row["intent_id"]
            history.append(
                {
                    "intent": self.execution.get_intent(intent_id),
                    "attempts": self.execution.attempts_for_intent(intent_id),
                }
            )
        return history

    def sync_positions(
        self,
        session_id: str,
        venue_key: Optional[str] = None,
        now_ts: Optional[int] = None,
        trace_id: str = "",
    ):
        user = self.auth.user_from_session(session_id)
        now = int(time.time()) if now_ts is None else int(now_ts)
        target_venues = [str(venue_key).strip().lower()] if venue_key else self._venues_with_capability("supports_positions")
        synced = []
        for key in target_venues:
            adapter = self._require_adapter_capability(key, "supports_positions")
            raw_positions = adapter.fetch_open_positions(user["wallet_address"]) or []
            normalized = [self._normalize_position_payload(key, row) for row in raw_positions]
            self._persist_position_snapshots(user["user_id"], key, normalized, now)
            self.audit.write(
                "positions.synced",
                user["user_id"],
                trace_id,
                {"venue_key": key, "position_count": len(normalized)},
            )
            synced.append({"venue_key": key, "positions": normalized, "count": len(normalized)})
        return {
            "synced_at": now,
            "venues": synced,
        }

    def positions(self, session_id: str, venue_key: Optional[str] = None, limit: int = 100):
        user = self.auth.user_from_session(session_id)
        key = str(venue_key).strip().lower() if venue_key else ""
        base_params = [user["user_id"]]
        subquery = """
            SELECT venue_key, instrument, MAX(timestamp) AS max_ts
            FROM position_snapshots
            WHERE user_id = ?
        """
        if key:
            subquery += " AND venue_key = ?"
            base_params.append(key)
        subquery += " GROUP BY venue_key, instrument"

        params = list(base_params)
        params.append(user["user_id"])
        if key:
            params.append(key)
        params.append(int(limit))

        rows = self.db.query_all(
            """
            SELECT ps.*
            FROM position_snapshots ps
            JOIN ({subquery}) latest
              ON ps.venue_key = latest.venue_key
             AND ps.instrument = latest.instrument
             AND ps.timestamp = latest.max_ts
            WHERE ps.user_id = ?
            {venue_filter}
              AND ABS(ps.size) > 0.0
            ORDER BY ps.timestamp DESC, ps.venue_key ASC, ps.instrument ASC
            LIMIT ?
            """.format(
                subquery=subquery,
                venue_filter="AND ps.venue_key = ?" if key else "",
            ),
            tuple(params),
        )
        return [
            {
                "snapshot_id": row["snapshot_id"],
                "venue_key": row["venue_key"],
                "instrument": row["instrument"],
                "size": float(row["size"]),
                "entry_price": float(row["entry_price"]),
                "unrealized_pnl": float(row["unrealized_pnl"]),
                "timestamp": int(row["timestamp"]),
                "metadata": json.loads(row["metadata_json"]),
            }
            for row in rows
        ]

    def account_state(self, session_id: str, venue_key: Optional[str] = None, trace_id: str = ""):
        user = self.auth.user_from_session(session_id)
        target_venues = (
            [str(venue_key).strip().lower()]
            if venue_key
            else self._venues_with_capability("supports_account_state")
        )
        states = []
        for key in target_venues:
            adapter = self._require_adapter_capability(key, "supports_account_state")
            state = adapter.fetch_account_state(user["wallet_address"])
            states.append({"venue_key": key, "account_state": state})
            self.audit.write(
                "account.state_fetched",
                user["user_id"],
                trace_id,
                {"venue_key": key},
            )
        return {"states": states}

    def _venues_with_capability(self, capability: str):
        rows = self.db.query_all("SELECT venue_key, capabilities_json FROM venues WHERE enabled = 1")
        out = []
        for row in rows:
            try:
                caps = json.loads(row["capabilities_json"])
            except Exception:
                caps = {}
            if bool(caps.get(capability)):
                out.append(row["venue_key"])
        return out

    def _require_adapter_capability(self, venue_key: str, capability: str):
        key = str(venue_key).strip().lower()
        venue = self.db.query_one(
            "SELECT enabled, capabilities_json FROM venues WHERE venue_key = ?",
            (key,),
        )
        if not venue:
            raise DomainError("venue_not_found", "venue not found", 404, {"venue_key": key})
        if not bool(venue["enabled"]):
            raise DomainError("venue_disabled", "venue is disabled by admin", 503, {"venue_key": key})
        try:
            caps = json.loads(venue["capabilities_json"])
        except Exception:
            caps = {}
        if not bool(caps.get(capability)):
            raise DomainError(
                "venue_capability_unsupported",
                "venue does not support requested capability",
                400,
                {"venue_key": key, "capability": capability},
            )
        adapter = self.adapters.get(key)
        if not adapter:
            raise DomainError("adapter_missing", "adapter for venue not configured", 500, {"venue_key": key})
        return adapter

    @staticmethod
    def _normalize_position_payload(venue_key: str, payload: Dict[str, Any]):
        instrument = str(payload.get("instrument") or payload.get("symbol") or "UNKNOWN").strip().upper()
        size = float(payload.get("size", payload.get("position_size", payload.get("qty", 0.0))))
        entry_price = float(
            payload.get(
                "entry_price",
                payload.get("avg_entry_price", payload.get("average_entry_price", payload.get("mark_price", 0.0))),
            )
        )
        unrealized_pnl = float(payload.get("unrealized_pnl", payload.get("pnl", 0.0)))
        return {
            "venue_key": str(venue_key).strip().lower(),
            "instrument": instrument,
            "size": size,
            "entry_price": entry_price,
            "unrealized_pnl": unrealized_pnl,
            "metadata": payload,
        }

    def _persist_position_snapshots(self, user_id: str, venue_key: str, positions: list, now_ts: int):
        latest_rows = self.db.query_all(
            """
            SELECT ps.instrument, ps.size, ps.entry_price, ps.unrealized_pnl, ps.metadata_json
            FROM position_snapshots ps
            JOIN (
                SELECT instrument, MAX(timestamp) AS max_ts
                FROM position_snapshots
                WHERE user_id = ? AND venue_key = ?
                GROUP BY instrument
            ) latest
              ON ps.instrument = latest.instrument
             AND ps.timestamp = latest.max_ts
            WHERE ps.user_id = ? AND ps.venue_key = ?
            """,
            (user_id, venue_key, user_id, venue_key),
        )
        latest_open = {
            row["instrument"]: {
                "entry_price": float(row["entry_price"]),
                "unrealized_pnl": float(row["unrealized_pnl"]),
                "metadata": json.loads(row["metadata_json"]),
            }
            for row in latest_rows
            if abs(float(row["size"])) > 0.0
        }
        incoming_by_instrument = {row["instrument"]: row for row in positions}

        for item in positions:
            self.db.execute(
                """
                INSERT INTO position_snapshots(
                    snapshot_id,user_id,venue_key,instrument,size,entry_price,unrealized_pnl,timestamp,metadata_json
                ) VALUES(?,?,?,?,?,?,?,?,?)
                """,
                (
                    uuid.uuid4().hex,
                    user_id,
                    venue_key,
                    item["instrument"],
                    float(item["size"]),
                    float(item["entry_price"]),
                    float(item["unrealized_pnl"]),
                    int(now_ts),
                    json.dumps(item.get("metadata", {}), separators=(",", ":")),
                ),
            )

        for instrument, prev in latest_open.items():
            if instrument in incoming_by_instrument:
                continue
            self.db.execute(
                """
                INSERT INTO position_snapshots(
                    snapshot_id,user_id,venue_key,instrument,size,entry_price,unrealized_pnl,timestamp,metadata_json
                ) VALUES(?,?,?,?,?,?,?,?,?)
                """,
                (
                    uuid.uuid4().hex,
                    user_id,
                    venue_key,
                    instrument,
                    0.0,
                    float(prev["entry_price"]),
                    float(prev["unrealized_pnl"]),
                    int(now_ts),
                    json.dumps({"closed_by_sync": True}, separators=(",", ":")),
                ),
            )

    def grant_admin_from_session(self, session_id: str, role: str = "operator", admin_token: Optional[str] = None):
        user = self.auth.user_from_session(session_id)
        self._require_admin_token(admin_token)
        self.admin.grant_admin(user["user_id"], role=role)
        return {"user_id": user["user_id"], "role": role}

    def upsert_subscription_plan_from_session(
        self,
        session_id: str,
        plan_id: str,
        name: str,
        tier: str,
        price_asi: str,
        period_days: int,
        signal_delay_seconds: int,
        features: Optional[list] = None,
        trace_id: str = "",
        admin_token: Optional[str] = None,
    ):
        user = self.auth.user_from_session(session_id)
        self._require_admin_guard(user["user_id"], admin_token=admin_token)
        pid = str(plan_id).strip().lower()
        feature_list = sorted({str(x).strip() for x in (features or []) if str(x).strip()})
        self.subscriptions.upsert_plan(
            plan_id=pid,
            name=str(name).strip(),
            tier=str(tier).strip().lower(),
            price_asi=str(price_asi).strip(),
            period_days=int(period_days),
            signal_delay_seconds=int(signal_delay_seconds),
            features=feature_list,
        )
        self.audit.write(
            "admin.subscription_plan_upserted",
            user["user_id"],
            trace_id,
            {"plan_id": pid, "tier": str(tier).strip().lower()},
        )
        plans = self.subscriptions.list_plans()
        for row in plans:
            if row["plan_id"] == pid:
                return row
        return {"plan_id": pid}

    def list_subscription_plans_from_session(self, session_id: str, admin_token: Optional[str] = None):
        user = self.auth.user_from_session(session_id)
        self._require_admin_guard(user["user_id"], admin_token=admin_token)
        return self.subscriptions.list_plans()

    def list_venues_from_session(self, session_id: str, admin_token: Optional[str] = None):
        user = self.auth.user_from_session(session_id)
        self._require_admin_guard(user["user_id"], admin_token=admin_token)
        return self.admin.venue_matrix()

    def list_strategies_from_session(self, session_id: str, admin_token: Optional[str] = None):
        user = self.auth.user_from_session(session_id)
        self._require_admin_guard(user["user_id"], admin_token=admin_token)
        strategies = self.db.query_all(
            """
            SELECT strategy_id, name, is_enabled, created_at, updated_at
            FROM strategies
            ORDER BY strategy_id ASC
            """
        )
        out = []
        for row in strategies:
            versions = self.db.query_all(
                """
                SELECT version, is_active, config_json, created_at
                FROM strategy_versions
                WHERE strategy_id = ?
                ORDER BY created_at DESC
                """,
                (row["strategy_id"],),
            )
            out.append(
                {
                    "strategy_id": row["strategy_id"],
                    "name": row["name"],
                    "enabled": bool(row["is_enabled"]),
                    "created_at": int(row["created_at"]),
                    "updated_at": int(row["updated_at"]),
                    "versions": [
                        {
                            "version": item["version"],
                            "is_active": bool(item["is_active"]),
                            "config": json.loads(item["config_json"]),
                            "created_at": int(item["created_at"]),
                        }
                        for item in versions
                    ],
                }
            )
        return out

    def set_feature_flag_from_session(
        self,
        session_id: str,
        key: str,
        enabled: bool,
        scope: str = "global",
        description: str = "",
        admin_token: Optional[str] = None,
    ):
        user = self.auth.user_from_session(session_id)
        self._require_admin_guard(user["user_id"], admin_token=admin_token)
        self.admin.set_feature_flag(
            key=str(key).strip(),
            enabled=bool(enabled),
            scope=str(scope).strip() or "global",
            description=str(description).strip(),
            actor_user_id=user["user_id"],
        )
        return {
            "key": str(key).strip(),
            "enabled": bool(enabled),
            "scope": str(scope).strip() or "global",
            "description": str(description).strip(),
        }

    def list_feature_flags_from_session(self, session_id: str, admin_token: Optional[str] = None):
        user = self.auth.user_from_session(session_id)
        self._require_admin_guard(user["user_id"], admin_token=admin_token)
        rows = self.db.query_all(
            """
            SELECT key, enabled, scope, description, updated_at
            FROM feature_flags
            ORDER BY key ASC
            """
        )
        return [
            {
                "key": row["key"],
                "enabled": bool(row["enabled"]),
                "scope": row["scope"],
                "description": row["description"],
                "updated_at": int(row["updated_at"]),
            }
            for row in rows
        ]

    def list_audit_events_from_session(
        self,
        session_id: str,
        limit: int = 100,
        event_type: str = "",
        admin_token: Optional[str] = None,
    ):
        user = self.auth.user_from_session(session_id)
        self._require_admin_guard(user["user_id"], admin_token=admin_token)
        ev = str(event_type or "").strip()
        if ev:
            rows = self.db.query_all(
                """
                SELECT *
                FROM audit_events
                WHERE event_type = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (ev, int(limit)),
            )
        else:
            rows = self.db.query_all(
                """
                SELECT *
                FROM audit_events
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (int(limit),),
            )
        return [
            {
                "event_id": row["event_id"],
                "event_type": row["event_type"],
                "actor_user_id": row["actor_user_id"],
                "trace_id": row["trace_id"],
                "payload": json.loads(row["payload_json"]),
                "created_at": int(row["created_at"]),
            }
            for row in rows
        ]

    def trace_events_from_session(
        self,
        session_id: str,
        trace_id: str,
        admin_token: Optional[str] = None,
    ):
        user = self.auth.user_from_session(session_id)
        self._require_admin_guard(user["user_id"], admin_token=admin_token)
        return self.audit.by_trace(trace_id)

    def observability_summary_from_session(
        self,
        session_id: str,
        now_ts: Optional[int] = None,
        admin_token: Optional[str] = None,
    ):
        user = self.auth.user_from_session(session_id)
        self._require_admin_guard(user["user_id"], admin_token=admin_token)
        now = int(time.time()) if now_ts is None else int(now_ts)
        since = now - 86400

        def _count(sql: str, params=()):  # noqa: B006
            row = self.db.query_one(sql, params)
            return int(row["c"]) if row else 0

        users_total = _count("SELECT COUNT(*) AS c FROM users")
        active_entitlements = _count(
            """
            SELECT COUNT(*) AS c
            FROM subscription_entitlements se
            JOIN (
                SELECT user_id, MAX(updated_at) AS max_updated
                FROM subscription_entitlements
                GROUP BY user_id
            ) latest
              ON se.user_id = latest.user_id
             AND se.updated_at = latest.max_updated
            WHERE se.status IN ('active','grace')
            """
        )
        signals_24h = _count("SELECT COUNT(*) AS c FROM signals WHERE timestamp >= ?", (since,))
        intents_24h = _count("SELECT COUNT(*) AS c FROM execution_intents WHERE created_at >= ?", (since,))
        attempts_executed_24h = _count(
            "SELECT COUNT(*) AS c FROM execution_attempts WHERE created_at >= ? AND status = 'executed'",
            (since,),
        )
        attempts_failed_24h = _count(
            "SELECT COUNT(*) AS c FROM execution_attempts WHERE created_at >= ? AND status = 'failed'",
            (since,),
        )
        jobs_pending = _count("SELECT COUNT(*) AS c FROM execution_jobs WHERE status = 'pending'")
        jobs_failed = _count("SELECT COUNT(*) AS c FROM execution_jobs WHERE status = 'failed'")
        jobs_dead = _count("SELECT COUNT(*) AS c FROM execution_jobs WHERE status = 'dead'")
        dead_letters_24h = _count(
            "SELECT COUNT(*) AS c FROM execution_dead_letters WHERE created_at >= ?",
            (since,),
        )

        return {
            "as_of": now,
            "window_seconds": 86400,
            "users_total": users_total,
            "active_entitlements": active_entitlements,
            "signals_24h": signals_24h,
            "execution_intents_24h": intents_24h,
            "attempts_executed_24h": attempts_executed_24h,
            "attempts_failed_24h": attempts_failed_24h,
            "jobs_pending": jobs_pending,
            "jobs_failed": jobs_failed,
            "jobs_dead": jobs_dead,
            "dead_letters_24h": dead_letters_24h,
            "execution_enabled": self.admin.execution_enabled(),
            "operating_modes": self.admin.current_modes(),
        }

    def cleanup_operational_data_from_session(
        self,
        session_id: str,
        now_ts: Optional[int] = None,
        retention_days: int = 7,
        admin_token: Optional[str] = None,
    ):
        user = self.auth.user_from_session(session_id)
        self._require_admin_guard(user["user_id"], admin_token=admin_token)

        now = int(time.time()) if now_ts is None else int(now_ts)
        days = max(1, int(retention_days))
        cutoff = now - (days * 86400)

        cur_idempotency = self.db.execute(
            "DELETE FROM idempotency_keys WHERE updated_at < ?",
            (cutoff,),
        )
        cur_rate = self.db.execute(
            "DELETE FROM rate_limit_counters WHERE updated_at < ?",
            (cutoff,),
        )
        cur_dead = self.db.execute(
            "DELETE FROM execution_dead_letters WHERE created_at < ?",
            (cutoff,),
        )

        result = {
            "as_of": now,
            "retention_days": days,
            "cutoff_timestamp": cutoff,
            "deleted_idempotency_keys": int(cur_idempotency.rowcount or 0),
            "deleted_rate_limit_counters": int(cur_rate.rowcount or 0),
            "deleted_dead_letters": int(cur_dead.rowcount or 0),
        }
        self.audit.write(
            "admin.maintenance_cleanup",
            user["user_id"],
            "",
            result,
        )
        return result

    def security_posture_from_session(self, session_id: str, admin_token: Optional[str] = None):
        user = self.auth.user_from_session(session_id)
        self._require_admin_guard(user["user_id"], admin_token=admin_token)
        return {
            "admin_shared_secret_required": bool(str(self.config.admin_shared_secret or "").strip()),
            "execution_intent_rate_limit": {
                "count": int(self.config.execution_intent_rate_limit_count),
                "window_seconds": int(self.config.execution_intent_rate_limit_window_seconds),
            },
            "execution_enqueue_rate_limit": {
                "count": int(self.config.execution_enqueue_rate_limit_count),
                "window_seconds": int(self.config.execution_enqueue_rate_limit_window_seconds),
            },
            "idempotency_enabled": True,
            "maintenance_cleanup_enabled": True,
        }

    def set_execution_enabled(self, session_id: str, enabled: bool, admin_token: Optional[str] = None):
        user = self.auth.user_from_session(session_id)
        self._require_admin_guard(user["user_id"], admin_token=admin_token)
        self.admin.set_execution_enabled(enabled, actor_user_id=user["user_id"])
        return {"execution_enabled": self.admin.execution_enabled()}

    def set_signals_only_mode(self, session_id: str, enabled: bool, admin_token: Optional[str] = None):
        user = self.auth.user_from_session(session_id)
        self._require_admin_guard(user["user_id"], admin_token=admin_token)
        self.admin.set_signals_only_mode(enabled, actor_user_id=user["user_id"])
        return self.admin.current_modes()

    def set_queue_paused_mode(self, session_id: str, enabled: bool, admin_token: Optional[str] = None):
        user = self.auth.user_from_session(session_id)
        self._require_admin_guard(user["user_id"], admin_token=admin_token)
        self.admin.set_queue_paused_mode(enabled, actor_user_id=user["user_id"])
        return self.admin.current_modes()

    def set_adapter_isolation(
        self,
        session_id: str,
        venue_key: str,
        enabled: bool,
        admin_token: Optional[str] = None,
    ):
        user = self.auth.user_from_session(session_id)
        self._require_admin_guard(user["user_id"], admin_token=admin_token)
        self.admin.set_adapter_isolated(venue_key=venue_key, enabled=enabled, actor_user_id=user["user_id"])
        return self.admin.current_modes()

    def operating_modes(self):
        return self.admin.current_modes()

    def require_admin_from_session(self, session_id: str, admin_token: Optional[str] = None):
        user = self.auth.user_from_session(session_id)
        self._require_admin_guard(user["user_id"], admin_token=admin_token)
        return user

    def operating_modes_from_session(self, session_id: str, admin_token: Optional[str] = None):
        self.require_admin_from_session(session_id=session_id, admin_token=admin_token)
        return self.admin.current_modes()

    def register_evm_adapter_from_session(
        self,
        session_id: str,
        protocol: str = "gmx",
        collateral_symbol: str = "USDC",
        default_slippage_bps: int = 50,
        enabled: bool = True,
        admin_token: Optional[str] = None,
    ):
        user = self.auth.user_from_session(session_id)
        self._require_admin_guard(user["user_id"], admin_token=admin_token)
        return self.register_evm_perp_adapter(
            protocol=protocol,
            collateral_symbol=collateral_symbol,
            default_slippage_bps=int(default_slippage_bps),
            enabled=enabled,
        )

    def upsert_risk_preset_from_session(
        self,
        session_id: str,
        preset_id: str,
        name: str,
        tier: str,
        policy: Dict,
        enabled: bool = True,
        admin_token: Optional[str] = None,
    ):
        user = self.auth.user_from_session(session_id)
        self._require_admin_guard(user["user_id"], admin_token=admin_token)
        return self.risk.upsert_preset(
            preset_id=preset_id,
            name=name,
            tier=tier,
            policy=policy,
            enabled=enabled,
        )

    def assign_risk_preset_from_session(
        self,
        session_id: str,
        target_user_id: str,
        preset_id: str,
        admin_token: Optional[str] = None,
    ):
        user = self.auth.user_from_session(session_id)
        self._require_admin_guard(user["user_id"], admin_token=admin_token)
        return self.risk.assign_preset_to_user(
            user_id=target_user_id,
            preset_id=preset_id,
            assigned_by=user["user_id"],
        )

    def list_risk_presets_from_session(
        self,
        session_id: str,
        enabled_only: bool = False,
        admin_token: Optional[str] = None,
    ):
        user = self.auth.user_from_session(session_id)
        self._require_admin_guard(user["user_id"], admin_token=admin_token)
        return self.risk.list_presets(enabled_only=enabled_only)

    def disable_venue(self, session_id: str, venue_key: str, enabled: bool, admin_token: Optional[str] = None):
        user = self.auth.user_from_session(session_id)
        self._require_admin_guard(user["user_id"], admin_token=admin_token)
        self.admin.set_venue_enabled(venue_key.lower(), enabled, actor_user_id=user["user_id"])
        return {"venue_key": venue_key.lower(), "enabled": enabled}

    def disable_strategy(
        self,
        session_id: str,
        strategy_id: str,
        enabled: bool,
        admin_token: Optional[str] = None,
    ):
        user = self.auth.user_from_session(session_id)
        self._require_admin_guard(user["user_id"], admin_token=admin_token)
        self.admin.set_strategy_enabled(strategy_id, enabled, actor_user_id=user["user_id"])
        return {"strategy_id": strategy_id, "enabled": enabled}

    def trace_events(self, trace_id: str):
        return self.audit.by_trace(trace_id)

    def status(self):
        return {
            "now": int(time.time()),
            "db_path": self.config.database_path,
            "strategy_active": bool(self.strategy.active_strategy_version()),
            "adapters": list(self.adapters.capability_matrix().keys()),
            "execution_enabled": self.admin.execution_enabled(),
            "operating_modes": self.admin.current_modes(),
        }

    def _require_admin_token(self, admin_token: Optional[str]):
        expected = str(self.config.admin_shared_secret or "").strip()
        if not expected:
            return
        provided = str(admin_token or "").strip()
        if provided != expected:
            raise DomainError("admin_auth_failed", "admin shared secret is required", 401)

    def _require_admin_guard(self, user_id: str, admin_token: Optional[str] = None):
        self.admin.require_admin(user_id)
        self._require_admin_token(admin_token)

    def typed_response(self, fn: Callable, *args, **kwargs):
        trace_id = kwargs.get("trace_id") or uuid.uuid4().hex
        kwargs["trace_id"] = trace_id
        try:
            out = fn(*args, **kwargs)
            if isinstance(out, dict):
                payload = dict(out)
            else:
                payload = {"result": out}
            payload["trace_id"] = trace_id
            return ok(payload)
        except Exception as exc:
            code = getattr(exc, "code", "internal_error")
            message = getattr(exc, "message", str(exc))
            details = getattr(exc, "details", None)
            return error(code, message, {"trace_id": trace_id, "details": details})
