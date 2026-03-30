import argparse
import json
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from omegaclaw_aaas.errors import DomainError
from omegaclaw_aaas.service import OmegaClawService
from apps.worker.execution_worker import ExecutionQueueWorker


class OmegaApiApp:
    def __init__(self, service: Optional[OmegaClawService] = None):
        self.service = service or OmegaClawService()
        self.service.bootstrap()
        self.execution_worker = ExecutionQueueWorker(service=self.service)
        self.web_index = ROOT / "apps" / "web" / "index.html"

    def close(self):
        self.execution_worker.close()
        self.service.close()

    def dispatch(self, method: str, target: str, body: bytes = b"") -> Tuple[int, str, bytes]:
        parsed = urlparse(target)
        path = parsed.path
        query = parse_qs(parsed.query)

        if method == "GET" and path == "/":
            return self._serve_index()
        if method == "GET" and path == "/health":
            return self._json(HTTPStatus.OK, {"ok": True, "status": "healthy"})
        if method == "GET" and path == "/status":
            return self._json(HTTPStatus.OK, {"ok": True, "data": self.service.status()})
        if method == "GET" and path == "/subscription/status":
            return self._subscription_status(query)
        if method == "GET" and path == "/signals/feed":
            return self._signals_feed(query)
        if method == "GET" and path == "/signals/detail":
            return self._signal_detail(query)
        if method == "GET" and path == "/positions":
            return self._positions(query)
        if method == "GET" and path == "/account/state":
            return self._account_state(query)
        if method == "GET" and path == "/execution/history":
            return self._execution_history(query)
        if method == "GET" and path == "/worker/execution/jobs":
            return self._execution_jobs(query)
        if method == "GET" and path == "/worker/execution/deadletters":
            return self._execution_deadletters(query)
        if method == "GET" and path == "/automation/policies":
            return self._automation_policies(query)
        if method == "GET" and path == "/admin/risk-presets":
            return self._admin_risk_presets(query)
        if method == "GET" and path == "/admin/subscription-plans":
            return self._admin_subscription_plans(query)
        if method == "GET" and path == "/admin/venues":
            return self._admin_venues(query)
        if method == "GET" and path == "/admin/strategies":
            return self._admin_strategies(query)
        if method == "GET" and path == "/admin/feature-flags":
            return self._admin_feature_flags(query)
        if method == "GET" and path == "/admin/audit/recent":
            return self._admin_audit_recent(query)
        if method == "GET" and path == "/admin/audit/trace":
            return self._admin_audit_trace(query)
        if method == "GET" and path == "/admin/observability/summary":
            return self._admin_observability_summary(query)
        if method == "GET" and path == "/admin/security/posture":
            return self._admin_security_posture(query)
        if method == "GET" and path == "/admin/modes":
            return self._admin_modes(query)
        if method == "GET" and path == "/risk/preset":
            return self._user_risk_preset(query)

        if method != "POST":
            return self._json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "not_found"})

        try:
            payload = json.loads(body.decode("utf-8") or "{}")
            if not isinstance(payload, dict):
                raise ValueError("payload must be object")
        except Exception:
            return self._json(
                HTTPStatus.BAD_REQUEST,
                {"ok": False, "error": "invalid_json", "message": "request body must be valid JSON object"},
            )

        route_map = {
            "/wallet/connect": self._wallet_connect,
            "/subscription/record": self._subscription_record,
            "/signals/ingest": self._signal_ingest,
            "/positions/sync": self._positions_sync,
            "/execution/intents": self._execution_intent_create,
            "/execution/execute": self._execution_execute,
            "/execution/enqueue": self._execution_enqueue,
            "/admin/grant": self._admin_grant,
            "/admin/execution-toggle": self._admin_execution_toggle,
            "/admin/register-evm-adapter": self._admin_register_evm_adapter,
            "/admin/modes/signals-only": self._admin_mode_signals_only,
            "/admin/modes/queue-pause": self._admin_mode_queue_pause,
            "/admin/modes/adapter-isolation": self._admin_mode_adapter_isolation,
            "/admin/venues/toggle": self._admin_venue_toggle,
            "/admin/strategies/toggle": self._admin_strategy_toggle,
            "/admin/feature-flags/set": self._admin_feature_flag_set,
            "/admin/subscription-plans/upsert": self._admin_subscription_plan_upsert,
            "/admin/maintenance/cleanup": self._admin_maintenance_cleanup,
            "/admin/risk-presets/upsert": self._admin_risk_preset_upsert,
            "/admin/risk-presets/assign": self._admin_risk_preset_assign,
            "/worker/execution/process": self._worker_execution_process,
            "/automation/policies/upsert": self._automation_policy_upsert,
            "/automation/run-auto-enqueue": self._automation_run_auto_enqueue,
        }
        handler = route_map.get(path)
        if not handler:
            return self._json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "not_found"})

        try:
            out = handler(payload)
            return self._json(HTTPStatus.OK, {"ok": True, "data": out})
        except DomainError as exc:
            return self._json(
                int(exc.status_code),
                {
                    "ok": False,
                    "error": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                },
            )
        except Exception as exc:
            return self._json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"ok": False, "error": "internal_error", "message": str(exc)},
            )

    def _wallet_connect(self, payload: Dict[str, Any]):
        wallet = str(payload.get("wallet_address", "")).strip()
        return self.service.connect_wallet(wallet)

    def _subscription_record(self, payload: Dict[str, Any]):
        return self.service.record_subscription(
            wallet_address=str(payload.get("wallet_address", "")).strip().lower(),
            plan_id=str(payload.get("plan_id", "")).strip(),
            tx_hash=str(payload.get("tx_hash", "")).strip(),
            event_type=str(payload.get("event_type", "purchase")).strip().lower(),
            timestamp=payload.get("timestamp"),
        )

    def _subscription_status(self, query: Dict[str, Any]):
        session_id = (query.get("session_id") or [""])[0]
        try:
            out = self.service.subscription_status(session_id=session_id)
            return self._json(HTTPStatus.OK, {"ok": True, "data": out})
        except DomainError as exc:
            return self._json(
                int(exc.status_code),
                {
                    "ok": False,
                    "error": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                },
            )

    def _signal_ingest(self, payload: Dict[str, Any]):
        return self.service.ingest_and_generate_signal(
            venue=str(payload.get("venue", "mock_perp")).strip().lower(),
            instrument=str(payload.get("instrument", "")).strip().upper(),
            price=float(payload.get("price", 0.0)),
            timestamp=payload.get("timestamp"),
        )

    def _signals_feed(self, query: Dict[str, Any]):
        session_id = (query.get("session_id") or [""])[0]
        now_ts_raw = (query.get("now_ts") or [""])[0]
        limit_raw = (query.get("limit") or ["50"])[0]
        now_ts = int(now_ts_raw) if str(now_ts_raw).strip() else None
        limit = int(limit_raw)
        try:
            feed = self.service.signal_feed(session_id=session_id, now_ts=now_ts, limit=limit)
            return self._json(HTTPStatus.OK, {"ok": True, "data": feed})
        except DomainError as exc:
            return self._json(
                int(exc.status_code),
                {
                    "ok": False,
                    "error": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                },
            )

    def _signal_detail(self, query: Dict[str, Any]):
        session_id = (query.get("session_id") or [""])[0]
        signal_id = (query.get("signal_id") or [""])[0]
        now_ts_raw = (query.get("now_ts") or [""])[0]
        now_ts = int(now_ts_raw) if str(now_ts_raw).strip() else None
        try:
            out = self.service.signal_detail(
                session_id=session_id,
                signal_id=signal_id,
                now_ts=now_ts,
            )
            return self._json(HTTPStatus.OK, {"ok": True, "data": out})
        except DomainError as exc:
            return self._json(
                int(exc.status_code),
                {
                    "ok": False,
                    "error": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                },
            )

    def _positions(self, query: Dict[str, Any]):
        session_id = (query.get("session_id") or [""])[0]
        venue_key = (query.get("venue_key") or [""])[0]
        limit_raw = (query.get("limit") or ["100"])[0]
        try:
            out = self.service.positions(
                session_id=session_id,
                venue_key=venue_key or None,
                limit=int(limit_raw),
            )
            return self._json(HTTPStatus.OK, {"ok": True, "data": out})
        except DomainError as exc:
            return self._json(
                int(exc.status_code),
                {
                    "ok": False,
                    "error": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                },
            )

    def _account_state(self, query: Dict[str, Any]):
        session_id = (query.get("session_id") or [""])[0]
        venue_key = (query.get("venue_key") or [""])[0]
        try:
            out = self.service.account_state(session_id=session_id, venue_key=venue_key or None)
            return self._json(HTTPStatus.OK, {"ok": True, "data": out})
        except DomainError as exc:
            return self._json(
                int(exc.status_code),
                {
                    "ok": False,
                    "error": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                },
            )

    def _positions_sync(self, payload: Dict[str, Any]):
        return self.service.sync_positions(
            session_id=str(payload.get("session_id", "")).strip(),
            venue_key=(str(payload.get("venue_key", "")).strip().lower() or None),
            now_ts=payload.get("now_ts"),
        )

    def _execution_intent_create(self, payload: Dict[str, Any]):
        return self.service.create_execution_intent(
            session_id=str(payload.get("session_id", "")).strip(),
            signal_id=str(payload.get("signal_id", "")).strip(),
            venue_key=str(payload.get("venue_key", "mock_perp")).strip().lower(),
            notional_wei=str(payload.get("notional_wei", "0")).strip(),
            leverage_x=int(payload.get("leverage_x", 1)),
            side=payload.get("side"),
            idempotency_key=payload.get("idempotency_key"),
        )

    def _execution_execute(self, payload: Dict[str, Any]):
        return self.service.execute_intent(
            session_id=str(payload.get("session_id", "")).strip(),
            intent_id=str(payload.get("intent_id", "")).strip(),
            approved=bool(payload.get("approved", True)),
        )

    def _execution_enqueue(self, payload: Dict[str, Any]):
        return self.execution_worker.enqueue(
            session_id=str(payload.get("session_id", "")).strip(),
            intent_id=str(payload.get("intent_id", "")).strip(),
            approved=bool(payload.get("approved", True)),
            max_attempts=int(payload.get("max_attempts", 3)),
            idempotency_key=payload.get("idempotency_key"),
        )

    def _execution_history(self, query: Dict[str, Any]):
        session_id = (query.get("session_id") or [""])[0]
        try:
            out = self.service.execution_history(session_id)
            return self._json(HTTPStatus.OK, {"ok": True, "data": out})
        except DomainError as exc:
            return self._json(
                int(exc.status_code),
                {
                    "ok": False,
                    "error": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                },
            )

    def _admin_grant(self, payload: Dict[str, Any]):
        return self.service.grant_admin_from_session(
            session_id=str(payload.get("session_id", "")).strip(),
            role=str(payload.get("role", "operator")).strip(),
            admin_token=self._admin_token_from_payload(payload),
        )

    def _admin_execution_toggle(self, payload: Dict[str, Any]):
        return self.service.set_execution_enabled(
            session_id=str(payload.get("session_id", "")).strip(),
            enabled=bool(payload.get("enabled", False)),
            admin_token=self._admin_token_from_payload(payload),
        )

    def _admin_register_evm_adapter(self, payload: Dict[str, Any]):
        return self.service.register_evm_adapter_from_session(
            session_id=str(payload.get("session_id", "")).strip(),
            protocol=str(payload.get("protocol", "gmx")).strip().lower(),
            collateral_symbol=str(payload.get("collateral_symbol", "USDC")).strip().upper(),
            default_slippage_bps=int(payload.get("default_slippage_bps", 50)),
            enabled=bool(payload.get("enabled", True)),
            admin_token=self._admin_token_from_payload(payload),
        )

    def _admin_mode_signals_only(self, payload: Dict[str, Any]):
        return self.service.set_signals_only_mode(
            session_id=str(payload.get("session_id", "")).strip(),
            enabled=bool(payload.get("enabled", False)),
            admin_token=self._admin_token_from_payload(payload),
        )

    def _admin_mode_queue_pause(self, payload: Dict[str, Any]):
        return self.service.set_queue_paused_mode(
            session_id=str(payload.get("session_id", "")).strip(),
            enabled=bool(payload.get("enabled", False)),
            admin_token=self._admin_token_from_payload(payload),
        )

    def _admin_mode_adapter_isolation(self, payload: Dict[str, Any]):
        return self.service.set_adapter_isolation(
            session_id=str(payload.get("session_id", "")).strip(),
            venue_key=str(payload.get("venue_key", "")).strip().lower(),
            enabled=bool(payload.get("enabled", True)),
            admin_token=self._admin_token_from_payload(payload),
        )

    def _admin_venue_toggle(self, payload: Dict[str, Any]):
        return self.service.disable_venue(
            session_id=str(payload.get("session_id", "")).strip(),
            venue_key=str(payload.get("venue_key", "")).strip().lower(),
            enabled=bool(payload.get("enabled", True)),
            admin_token=self._admin_token_from_payload(payload),
        )

    def _admin_strategy_toggle(self, payload: Dict[str, Any]):
        return self.service.disable_strategy(
            session_id=str(payload.get("session_id", "")).strip(),
            strategy_id=str(payload.get("strategy_id", "")).strip(),
            enabled=bool(payload.get("enabled", True)),
            admin_token=self._admin_token_from_payload(payload),
        )

    def _admin_feature_flag_set(self, payload: Dict[str, Any]):
        return self.service.set_feature_flag_from_session(
            session_id=str(payload.get("session_id", "")).strip(),
            key=str(payload.get("key", "")).strip(),
            enabled=bool(payload.get("enabled", False)),
            scope=str(payload.get("scope", "global")).strip(),
            description=str(payload.get("description", "")).strip(),
            admin_token=self._admin_token_from_payload(payload),
        )

    def _admin_subscription_plan_upsert(self, payload: Dict[str, Any]):
        return self.service.upsert_subscription_plan_from_session(
            session_id=str(payload.get("session_id", "")).strip(),
            plan_id=str(payload.get("plan_id", "")).strip(),
            name=str(payload.get("name", "")).strip(),
            tier=str(payload.get("tier", "basic")).strip().lower(),
            price_asi=str(payload.get("price_asi", "0")).strip(),
            period_days=int(payload.get("period_days", 30)),
            signal_delay_seconds=int(payload.get("signal_delay_seconds", 0)),
            features=payload.get("features") or [],
            admin_token=self._admin_token_from_payload(payload),
        )

    def _admin_maintenance_cleanup(self, payload: Dict[str, Any]):
        return self.service.cleanup_operational_data_from_session(
            session_id=str(payload.get("session_id", "")).strip(),
            now_ts=payload.get("now_ts"),
            retention_days=int(payload.get("retention_days", 7)),
            admin_token=self._admin_token_from_payload(payload),
        )

    def _worker_execution_process(self, payload: Dict[str, Any]):
        return self.execution_worker.process_once(
            now_ts=payload.get("now_ts"),
            limit=int(payload.get("limit", 20)),
        )

    def _execution_jobs(self, query: Dict[str, Any]):
        limit_raw = (query.get("limit") or ["100"])[0]
        jobs = self.execution_worker.list_jobs(limit=int(limit_raw))
        return self._json(HTTPStatus.OK, {"ok": True, "data": jobs})

    def _execution_deadletters(self, query: Dict[str, Any]):
        limit_raw = (query.get("limit") or ["100"])[0]
        rows = self.execution_worker.dead_letters(limit=int(limit_raw))
        return self._json(HTTPStatus.OK, {"ok": True, "data": rows})

    def _automation_policy_upsert(self, payload: Dict[str, Any]):
        self.service.require_admin_from_session(
            session_id=str(payload.get("session_id", "")).strip(),
            admin_token=self._admin_token_from_payload(payload),
        )
        return self.execution_worker.upsert_auto_policy(
            policy_id=payload.get("policy_id"),
            user_id=str(payload.get("target_user_id", "")).strip(),
            session_id=str(payload.get("target_session_id", "")).strip(),
            enabled=bool(payload.get("enabled", True)),
            min_confidence=float(payload.get("min_confidence", 0.7)),
            allowed_tiers=payload.get("allowed_tiers") or ["pro", "premium"],
            venue_key=str(payload.get("venue_key", "mock_perp")).strip().lower(),
            max_notional_wei=str(payload.get("max_notional_wei", "1000000000000000000")).strip(),
            leverage_x=int(payload.get("leverage_x", 2)),
        )

    def _automation_run_auto_enqueue(self, payload: Dict[str, Any]):
        self.service.require_admin_from_session(
            session_id=str(payload.get("session_id", "")).strip(),
            admin_token=self._admin_token_from_payload(payload),
        )
        return self.execution_worker.run_auto_enqueue(
            now_ts=payload.get("now_ts"),
            policy_limit=int(payload.get("policy_limit", 50)),
            signals_per_policy=int(payload.get("signals_per_policy", 20)),
            max_attempts=int(payload.get("max_attempts", 3)),
        )

    def _automation_policies(self, query: Dict[str, Any]):
        session_id = (query.get("session_id") or [""])[0]
        limit_raw = (query.get("limit") or ["100"])[0]
        self.service.require_admin_from_session(
            session_id=session_id,
            admin_token=self._admin_token_from_query(query),
        )
        rows = self.execution_worker.list_auto_policies(limit=int(limit_raw))
        return self._json(HTTPStatus.OK, {"ok": True, "data": rows})

    def _admin_risk_preset_upsert(self, payload: Dict[str, Any]):
        return self.service.upsert_risk_preset_from_session(
            session_id=str(payload.get("session_id", "")).strip(),
            preset_id=str(payload.get("preset_id", "")).strip(),
            name=str(payload.get("name", "")).strip(),
            tier=str(payload.get("tier", "pro")).strip().lower(),
            policy=payload.get("policy") or {},
            enabled=bool(payload.get("enabled", True)),
            admin_token=self._admin_token_from_payload(payload),
        )

    def _admin_risk_preset_assign(self, payload: Dict[str, Any]):
        return self.service.assign_risk_preset_from_session(
            session_id=str(payload.get("session_id", "")).strip(),
            target_user_id=str(payload.get("target_user_id", "")).strip(),
            preset_id=str(payload.get("preset_id", "")).strip(),
            admin_token=self._admin_token_from_payload(payload),
        )

    def _admin_risk_presets(self, query: Dict[str, Any]):
        session_id = (query.get("session_id") or [""])[0]
        enabled_only_raw = (query.get("enabled_only") or ["false"])[0]
        enabled_only = str(enabled_only_raw).strip().lower() == "true"
        try:
            rows = self.service.list_risk_presets_from_session(
                session_id=session_id,
                enabled_only=enabled_only,
                admin_token=self._admin_token_from_query(query),
            )
            return self._json(HTTPStatus.OK, {"ok": True, "data": rows})
        except DomainError as exc:
            return self._json(
                int(exc.status_code),
                {
                    "ok": False,
                    "error": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                },
            )

    def _admin_modes(self, query: Dict[str, Any]):
        session_id = (query.get("session_id") or [""])[0]
        try:
            out = self.service.operating_modes_from_session(
                session_id=session_id,
                admin_token=self._admin_token_from_query(query),
            )
            return self._json(HTTPStatus.OK, {"ok": True, "data": out})
        except DomainError as exc:
            return self._json(
                int(exc.status_code),
                {
                    "ok": False,
                    "error": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                },
            )

    def _admin_subscription_plans(self, query: Dict[str, Any]):
        session_id = (query.get("session_id") or [""])[0]
        try:
            rows = self.service.list_subscription_plans_from_session(
                session_id=session_id,
                admin_token=self._admin_token_from_query(query),
            )
            return self._json(HTTPStatus.OK, {"ok": True, "data": rows})
        except DomainError as exc:
            return self._json(
                int(exc.status_code),
                {
                    "ok": False,
                    "error": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                },
            )

    def _admin_venues(self, query: Dict[str, Any]):
        session_id = (query.get("session_id") or [""])[0]
        try:
            rows = self.service.list_venues_from_session(
                session_id=session_id,
                admin_token=self._admin_token_from_query(query),
            )
            return self._json(HTTPStatus.OK, {"ok": True, "data": rows})
        except DomainError as exc:
            return self._json(
                int(exc.status_code),
                {
                    "ok": False,
                    "error": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                },
            )

    def _admin_strategies(self, query: Dict[str, Any]):
        session_id = (query.get("session_id") or [""])[0]
        try:
            rows = self.service.list_strategies_from_session(
                session_id=session_id,
                admin_token=self._admin_token_from_query(query),
            )
            return self._json(HTTPStatus.OK, {"ok": True, "data": rows})
        except DomainError as exc:
            return self._json(
                int(exc.status_code),
                {
                    "ok": False,
                    "error": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                },
            )

    def _admin_feature_flags(self, query: Dict[str, Any]):
        session_id = (query.get("session_id") or [""])[0]
        try:
            rows = self.service.list_feature_flags_from_session(
                session_id=session_id,
                admin_token=self._admin_token_from_query(query),
            )
            return self._json(HTTPStatus.OK, {"ok": True, "data": rows})
        except DomainError as exc:
            return self._json(
                int(exc.status_code),
                {
                    "ok": False,
                    "error": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                },
            )

    def _admin_audit_recent(self, query: Dict[str, Any]):
        session_id = (query.get("session_id") or [""])[0]
        limit_raw = (query.get("limit") or ["100"])[0]
        event_type = (query.get("event_type") or [""])[0]
        try:
            rows = self.service.list_audit_events_from_session(
                session_id=session_id,
                limit=int(limit_raw),
                event_type=event_type,
                admin_token=self._admin_token_from_query(query),
            )
            return self._json(HTTPStatus.OK, {"ok": True, "data": rows})
        except DomainError as exc:
            return self._json(
                int(exc.status_code),
                {
                    "ok": False,
                    "error": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                },
            )

    def _admin_audit_trace(self, query: Dict[str, Any]):
        session_id = (query.get("session_id") or [""])[0]
        trace_id = (query.get("trace_id") or [""])[0]
        try:
            rows = self.service.trace_events_from_session(
                session_id=session_id,
                trace_id=trace_id,
                admin_token=self._admin_token_from_query(query),
            )
            return self._json(HTTPStatus.OK, {"ok": True, "data": rows})
        except DomainError as exc:
            return self._json(
                int(exc.status_code),
                {
                    "ok": False,
                    "error": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                },
            )

    def _admin_observability_summary(self, query: Dict[str, Any]):
        session_id = (query.get("session_id") or [""])[0]
        now_ts_raw = (query.get("now_ts") or [""])[0]
        now_ts = int(now_ts_raw) if str(now_ts_raw).strip() else None
        try:
            out = self.service.observability_summary_from_session(
                session_id=session_id,
                now_ts=now_ts,
                admin_token=self._admin_token_from_query(query),
            )
            return self._json(HTTPStatus.OK, {"ok": True, "data": out})
        except DomainError as exc:
            return self._json(
                int(exc.status_code),
                {
                    "ok": False,
                    "error": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                },
            )

    def _admin_security_posture(self, query: Dict[str, Any]):
        session_id = (query.get("session_id") or [""])[0]
        try:
            out = self.service.security_posture_from_session(
                session_id=session_id,
                admin_token=self._admin_token_from_query(query),
            )
            return self._json(HTTPStatus.OK, {"ok": True, "data": out})
        except DomainError as exc:
            return self._json(
                int(exc.status_code),
                {
                    "ok": False,
                    "error": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                },
            )

    def _user_risk_preset(self, query: Dict[str, Any]):
        session_id = (query.get("session_id") or [""])[0]
        try:
            user = self.service.auth.user_from_session(session_id)
            preset = self.service.risk.active_preset_for_user(user["user_id"])
            return self._json(HTTPStatus.OK, {"ok": True, "data": preset})
        except DomainError as exc:
            return self._json(
                int(exc.status_code),
                {
                    "ok": False,
                    "error": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                },
            )

    def _serve_index(self):
        if not self.web_index.exists():
            return self._json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "web_index_missing"})
        content = self.web_index.read_bytes()
        return int(HTTPStatus.OK), "text/html; charset=utf-8", content

    @staticmethod
    def _admin_token_from_payload(payload: Dict[str, Any]) -> Optional[str]:
        token = str(payload.get("admin_token", "")).strip()
        return token or None

    @staticmethod
    def _admin_token_from_query(query: Dict[str, Any]) -> Optional[str]:
        token = (query.get("admin_token") or [""])[0]
        token_norm = str(token).strip()
        return token_norm or None

    @staticmethod
    def _json(status: int, payload: Dict[str, Any]) -> Tuple[int, str, bytes]:
        content = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        return int(status), "application/json; charset=utf-8", content


class OmegaApiHandler(BaseHTTPRequestHandler):
    app: Optional[OmegaApiApp] = None

    def _handle(self, method: str):
        app = self.app
        if app is None:
            self.send_response(int(HTTPStatus.INTERNAL_SERVER_ERROR))
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(b'{"ok":false,"error":"app_not_initialized"}')
            return

        content_length = int(self.headers.get("Content-Length") or "0")
        body = self.rfile.read(content_length) if content_length else b""
        status, content_type, payload = app.dispatch(method, self.path, body)

        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        self.wfile.write(payload)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")

    def log_message(self, format: str, *args):
        return


def run_server(host: str, port: int):
    app = OmegaApiApp()
    OmegaApiHandler.app = app
    server = ThreadingHTTPServer((host, port), OmegaApiHandler)
    try:
        print("OmegaClaw API listening on {}:{}".format(host, port))
        server.serve_forever()
    finally:
        app.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run OmegaClaw AaaS API server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    run_server(args.host, args.port)
