import json
import time
import uuid
from typing import Dict, Optional

from .admin import AdminService
from .adapters import AdapterRegistry
from .audit import AuditLog
from .config import AppConfig
from .db import Database
from .errors import DomainError
from .risk import RiskEngine
from .signals import SignalService
from .subscriptions import SubscriptionService
from .tier_gating import can_access_feature, tier_at_least


class ExecutionService:
    def __init__(
        self,
        db: Database,
        config: AppConfig,
        audit: AuditLog,
        adapters: AdapterRegistry,
        subscriptions: SubscriptionService,
        signals: SignalService,
        risk: RiskEngine,
        admin: AdminService,
    ):
        self.db = db
        self.config = config
        self.audit = audit
        self.adapters = adapters
        self.subscriptions = subscriptions
        self.signals = signals
        self.risk = risk
        self.admin = admin

    def upsert_venue(self, venue_key: str, name: str, capabilities: Dict[str, bool], enabled: bool = True):
        now_ts = int(time.time())
        key = str(venue_key).strip().lower()
        row = self.db.query_one("SELECT venue_id FROM venues WHERE venue_key = ?", (key,))
        if row:
            self.db.execute(
                "UPDATE venues SET name = ?, enabled = ?, capabilities_json = ?, updated_at = ? WHERE venue_key = ?",
                (
                    name,
                    1 if enabled else 0,
                    json.dumps(capabilities, separators=(",", ":")),
                    now_ts,
                    key,
                ),
            )
        else:
            self.db.execute(
                "INSERT INTO venues(venue_id,venue_key,name,enabled,capabilities_json,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                (
                    uuid.uuid4().hex,
                    key,
                    name,
                    1 if enabled else 0,
                    json.dumps(capabilities, separators=(",", ":")),
                    now_ts,
                    now_ts,
                ),
            )

    def create_intent(
        self,
        user_id: str,
        signal_id: str,
        venue_key: str,
        notional_wei: str,
        leverage_x: int,
        side: Optional[str] = None,
        trace_id: str = "",
    ):
        if not self.admin.execution_enabled():
            raise DomainError("execution_disabled", "execution is currently disabled", 503)
        if self.admin.signals_only_mode_enabled():
            raise DomainError(
                "signals_only_mode",
                "execution intent creation is blocked while signals-only mode is active",
                503,
            )

        entitlement = self.subscriptions.entitlement_for_user(user_id)
        if not entitlement or entitlement["status"] not in ("active", "grace"):
            raise DomainError("entitlement_required", "active entitlement required", 403)

        user_tier = entitlement["tier"]
        if not can_access_feature(user_tier, "execution_assist"):
            raise DomainError(
                "feature_locked",
                "execution assist requires pro tier or higher",
                403,
                {"required_feature": "execution_assist", "user_tier": user_tier},
            )

        signal = self.signals.get_signal(signal_id)
        if not signal:
            raise DomainError("signal_not_found", "signal not found", 404)

        if not tier_at_least(user_tier, signal["subscription_tier_visibility"]):
            raise DomainError(
                "signal_locked",
                "signal tier visibility exceeds user entitlement",
                403,
                {
                    "signal_tier": signal["subscription_tier_visibility"],
                    "user_tier": user_tier,
                },
            )

        venue = self.db.query_one("SELECT enabled FROM venues WHERE venue_key = ?", (venue_key.lower(),))
        if not venue:
            raise DomainError("venue_not_found", "venue not found", 404)
        if not bool(venue["enabled"]):
            raise DomainError("venue_disabled", "venue is disabled by admin", 503)

        adapter = self.adapters.get(venue_key.lower())
        if not adapter:
            raise DomainError("adapter_missing", "adapter for venue not configured", 500)

        order_side = str(side or signal["direction"]).lower()
        request_payload = {
            "user_id": user_id,
            "signal_id": signal_id,
            "venue_key": venue_key.lower(),
            "instrument": signal["instrument"],
            "side": order_side,
            "notional_wei": str(notional_wei),
            "leverage_x": int(leverage_x),
            "signal_confidence": float(signal["confidence"]),
        }

        risk_decision = self.risk.evaluate(request_payload, trace_id=trace_id)
        if not risk_decision.allow:
            raise DomainError(
                "risk_denied",
                risk_decision.reason,
                403,
                {
                    "codes": risk_decision.codes,
                    "policies": risk_decision.triggered_policy_ids,
                },
            )

        precheck = adapter.simulate_or_prevalidate_order(request_payload)
        if not precheck.get("ok"):
            raise DomainError(
                precheck.get("error", "adapter_precheck_failed"),
                precheck.get("message", "adapter pre-validation failed"),
                400,
            )

        execution_payload = adapter.create_execution_payload(request_payload)
        now_ts = int(time.time())
        intent_id = uuid.uuid4().hex
        self.db.execute(
            """
            INSERT INTO execution_intents(intent_id,user_id,signal_id,venue_key,instrument,side,notional_wei,leverage_x,status,payload_json,created_at,expires_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                intent_id,
                user_id,
                signal_id,
                venue_key.lower(),
                signal["instrument"],
                order_side,
                str(notional_wei),
                int(leverage_x),
                "ready",
                json.dumps(
                    {
                        "request": request_payload,
                        "adapter_precheck": precheck,
                        "execution_payload": execution_payload,
                    },
                    separators=(",", ":"),
                ),
                now_ts,
                now_ts + self.config.execution_intent_ttl_seconds,
            ),
        )
        self.audit.write(
            "execution.intent_created",
            user_id,
            trace_id,
            {
                "intent_id": intent_id,
                "venue_key": venue_key.lower(),
                "signal_id": signal_id,
                "instrument": signal["instrument"],
                "side": order_side,
            },
        )

        return self.get_intent(intent_id)

    def get_intent(self, intent_id: str):
        row = self.db.query_one("SELECT * FROM execution_intents WHERE intent_id = ?", (intent_id,))
        if not row:
            return None
        return {
            "intent_id": row["intent_id"],
            "user_id": row["user_id"],
            "signal_id": row["signal_id"],
            "venue_key": row["venue_key"],
            "instrument": row["instrument"],
            "side": row["side"],
            "notional_wei": row["notional_wei"],
            "leverage_x": int(row["leverage_x"]),
            "status": row["status"],
            "payload": json.loads(row["payload_json"]),
            "created_at": int(row["created_at"]),
            "expires_at": int(row["expires_at"]),
        }

    def execute_intent(self, user_id: str, intent_id: str, user_approved: bool, trace_id: str = ""):
        intent = self.get_intent(intent_id)
        if not intent:
            raise DomainError("intent_not_found", "intent not found", 404)
        if intent["user_id"] != user_id:
            raise DomainError("forbidden", "intent does not belong to user", 403)

        now_ts = int(time.time())
        if now_ts > intent["expires_at"]:
            self.db.execute(
                "UPDATE execution_intents SET status = ? WHERE intent_id = ?",
                ("expired", intent_id),
            )
            raise DomainError("intent_expired", "execution intent has expired", 410)

        if intent["status"] != "ready":
            raise DomainError("intent_not_ready", f"intent status is {intent['status']}", 409)

        if not user_approved:
            self.db.execute(
                "UPDATE execution_intents SET status = ? WHERE intent_id = ?",
                ("user_rejected", intent_id),
            )
            self.audit.write(
                "execution.intent_rejected",
                user_id,
                trace_id,
                {"intent_id": intent_id},
            )
            return self.get_intent(intent_id)

        adapter = self.adapters.get(intent["venue_key"])
        if not adapter:
            raise DomainError("adapter_missing", "adapter for venue not configured", 500)

        attempt_no_row = self.db.query_one(
            "SELECT COALESCE(MAX(attempt_no),0) AS max_attempt FROM execution_attempts WHERE intent_id = ?",
            (intent_id,),
        )
        attempt_no = int(attempt_no_row["max_attempt"]) + 1 if attempt_no_row else 1

        request_payload = intent["payload"]["execution_payload"]
        try:
            adapter_response = adapter.submit_order_or_signing_request(request_payload)
            parsed = adapter.parse_execution_result(adapter_response)
            if parsed.get("ok"):
                intent_status = "executed"
                attempt_status = "executed"
                error_code = ""
                error_message = ""
            else:
                intent_status = "failed"
                attempt_status = "failed"
                error_code = parsed.get("error_code", "execution_failed")
                error_message = parsed.get("error_message", "execution failed")

            self.db.execute(
                "UPDATE execution_intents SET status = ? WHERE intent_id = ?",
                (intent_status, intent_id),
            )
            self.db.execute(
                """
                INSERT INTO execution_attempts(attempt_id,intent_id,attempt_no,status,adapter,request_payload_json,response_payload_json,error_code,error_message,created_at)
                VALUES(?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    uuid.uuid4().hex,
                    intent_id,
                    attempt_no,
                    attempt_status,
                    intent["venue_key"],
                    json.dumps(request_payload, separators=(",", ":")),
                    json.dumps(adapter_response, separators=(",", ":")),
                    error_code,
                    error_message,
                    now_ts,
                ),
            )
            self.audit.write(
                "execution.attempt_completed",
                user_id,
                trace_id,
                {
                    "intent_id": intent_id,
                    "attempt_no": attempt_no,
                    "status": attempt_status,
                    "error_code": error_code,
                },
            )
            out = self.get_intent(intent_id)
            out["execution_result"] = parsed
            return out
        except Exception as exc:
            normalized = adapter.normalize_error(exc)
            self.db.execute(
                "UPDATE execution_intents SET status = ? WHERE intent_id = ?",
                ("failed", intent_id),
            )
            self.db.execute(
                """
                INSERT INTO execution_attempts(attempt_id,intent_id,attempt_no,status,adapter,request_payload_json,response_payload_json,error_code,error_message,created_at)
                VALUES(?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    uuid.uuid4().hex,
                    intent_id,
                    attempt_no,
                    "failed",
                    intent["venue_key"],
                    json.dumps(request_payload, separators=(",", ":")),
                    json.dumps({}, separators=(",", ":")),
                    normalized.get("error_code", "adapter_error"),
                    normalized.get("error_message", str(exc)),
                    now_ts,
                ),
            )
            self.audit.write(
                "execution.attempt_failed",
                user_id,
                trace_id,
                {
                    "intent_id": intent_id,
                    "attempt_no": attempt_no,
                    "error_code": normalized.get("error_code", "adapter_error"),
                },
            )
            raise DomainError(
                normalized.get("error_code", "adapter_error"),
                normalized.get("error_message", str(exc)),
                502,
            )

    def attempts_for_intent(self, intent_id: str):
        rows = self.db.query_all(
            "SELECT * FROM execution_attempts WHERE intent_id = ? ORDER BY attempt_no ASC",
            (intent_id,),
        )
        return [
            {
                "attempt_id": row["attempt_id"],
                "intent_id": row["intent_id"],
                "attempt_no": int(row["attempt_no"]),
                "status": row["status"],
                "adapter": row["adapter"],
                "request_payload": json.loads(row["request_payload_json"]),
                "response_payload": json.loads(row["response_payload_json"]),
                "error_code": row["error_code"],
                "error_message": row["error_message"],
                "created_at": int(row["created_at"]),
            }
            for row in rows
        ]
