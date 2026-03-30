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

    def grant_admin_from_session(self, session_id: str, role: str = "operator"):
        user = self.auth.user_from_session(session_id)
        self.admin.grant_admin(user["user_id"], role=role)
        return {"user_id": user["user_id"], "role": role}

    def set_execution_enabled(self, session_id: str, enabled: bool):
        user = self.auth.user_from_session(session_id)
        self.admin.set_execution_enabled(enabled, actor_user_id=user["user_id"])
        return {"execution_enabled": self.admin.execution_enabled()}

    def set_signals_only_mode(self, session_id: str, enabled: bool):
        user = self.auth.user_from_session(session_id)
        self.admin.set_signals_only_mode(enabled, actor_user_id=user["user_id"])
        return self.admin.current_modes()

    def set_queue_paused_mode(self, session_id: str, enabled: bool):
        user = self.auth.user_from_session(session_id)
        self.admin.set_queue_paused_mode(enabled, actor_user_id=user["user_id"])
        return self.admin.current_modes()

    def set_adapter_isolation(self, session_id: str, venue_key: str, enabled: bool):
        user = self.auth.user_from_session(session_id)
        self.admin.set_adapter_isolated(venue_key=venue_key, enabled=enabled, actor_user_id=user["user_id"])
        return self.admin.current_modes()

    def operating_modes(self):
        return self.admin.current_modes()

    def register_evm_adapter_from_session(
        self,
        session_id: str,
        protocol: str = "gmx",
        collateral_symbol: str = "USDC",
        default_slippage_bps: int = 50,
        enabled: bool = True,
    ):
        user = self.auth.user_from_session(session_id)
        self.admin.require_admin(user["user_id"])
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
    ):
        user = self.auth.user_from_session(session_id)
        self.admin.require_admin(user["user_id"])
        return self.risk.upsert_preset(
            preset_id=preset_id,
            name=name,
            tier=tier,
            policy=policy,
            enabled=enabled,
        )

    def assign_risk_preset_from_session(self, session_id: str, target_user_id: str, preset_id: str):
        user = self.auth.user_from_session(session_id)
        self.admin.require_admin(user["user_id"])
        return self.risk.assign_preset_to_user(
            user_id=target_user_id,
            preset_id=preset_id,
            assigned_by=user["user_id"],
        )

    def list_risk_presets_from_session(self, session_id: str, enabled_only: bool = False):
        user = self.auth.user_from_session(session_id)
        self.admin.require_admin(user["user_id"])
        return self.risk.list_presets(enabled_only=enabled_only)

    def disable_venue(self, session_id: str, venue_key: str, enabled: bool):
        user = self.auth.user_from_session(session_id)
        self.admin.set_venue_enabled(venue_key.lower(), enabled, actor_user_id=user["user_id"])
        return {"venue_key": venue_key.lower(), "enabled": enabled}

    def disable_strategy(self, session_id: str, strategy_id: str, enabled: bool):
        user = self.auth.user_from_session(session_id)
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
