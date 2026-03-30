import json
import time
import uuid
from typing import Dict, List, Optional

from .audit import AuditLog
from .db import Database
from .types import RiskDecision


class RiskEngine:
    def __init__(self, db: Database, audit: AuditLog):
        self.db = db
        self.audit = audit

    def bootstrap_default_policies(self):
        now_ts = int(time.time())
        defaults = [
            (
                "policy-max-leverage",
                "Max leverage",
                {
                    "max_leverage_x": 25,
                },
            ),
            (
                "policy-max-notional",
                "Max notional",
                {
                    "max_notional_wei": "1000000000000000000000",
                },
            ),
            (
                "policy-allowed-instruments",
                "Allowed instruments",
                {
                    "allowed_instruments": ["BTC-USD", "ETH-USD"],
                },
            ),
            (
                "policy-disallowed-venues",
                "Disallowed venues",
                {
                    "disallowed_venues": [],
                },
            ),
            (
                "policy-confidence-floor",
                "Signal confidence floor",
                {
                    "confidence_floor": 0.6,
                },
            ),
            (
                "policy-max-concurrent",
                "Max concurrent positions",
                {
                    "max_concurrent_positions": 3,
                },
            ),
        ]

        for policy_id, name, payload in defaults:
            row = self.db.query_one("SELECT policy_id FROM risk_policies WHERE policy_id = ?", (policy_id,))
            if row:
                continue
            self.db.execute(
                """
                INSERT INTO risk_policies(policy_id,name,scope,enabled,policy_json,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?)
                """,
                (
                    policy_id,
                    name,
                    "global",
                    1,
                    json.dumps(payload, separators=(",", ":")),
                    now_ts,
                    now_ts,
                ),
            )

    def set_policy(self, policy_id: str, payload: Dict, enabled: bool = True):
        now_ts = int(time.time())
        row = self.db.query_one("SELECT policy_id FROM risk_policies WHERE policy_id = ?", (policy_id,))
        if row:
            self.db.execute(
                "UPDATE risk_policies SET enabled = ?, policy_json = ?, updated_at = ? WHERE policy_id = ?",
                (1 if enabled else 0, json.dumps(payload, separators=(",", ":")), now_ts, policy_id),
            )
        else:
            self.db.execute(
                "INSERT INTO risk_policies(policy_id,name,scope,enabled,policy_json,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                (
                    policy_id,
                    policy_id,
                    "global",
                    1 if enabled else 0,
                    json.dumps(payload, separators=(",", ":")),
                    now_ts,
                    now_ts,
                ),
            )

    def upsert_preset(self, preset_id: str, name: str, tier: str, policy: Dict, enabled: bool = True):
        now_ts = int(time.time())
        pid = str(preset_id).strip()
        existing = self.db.query_one("SELECT preset_id FROM risk_presets WHERE preset_id = ?", (pid,))
        if existing:
            self.db.execute(
                """
                UPDATE risk_presets
                SET name = ?, tier = ?, policy_json = ?, enabled = ?, updated_at = ?
                WHERE preset_id = ?
                """,
                (
                    name,
                    str(tier).strip().lower(),
                    json.dumps(policy, separators=(",", ":")),
                    1 if enabled else 0,
                    now_ts,
                    pid,
                ),
            )
        else:
            self.db.execute(
                """
                INSERT INTO risk_presets(preset_id,name,tier,policy_json,enabled,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?)
                """,
                (
                    pid,
                    name,
                    str(tier).strip().lower(),
                    json.dumps(policy, separators=(",", ":")),
                    1 if enabled else 0,
                    now_ts,
                    now_ts,
                ),
            )
        return self.get_preset(pid)

    def get_preset(self, preset_id: str):
        row = self.db.query_one("SELECT * FROM risk_presets WHERE preset_id = ?", (preset_id,))
        if not row:
            return None
        return {
            "preset_id": row["preset_id"],
            "name": row["name"],
            "tier": row["tier"],
            "policy": json.loads(row["policy_json"]),
            "enabled": bool(row["enabled"]),
            "created_at": int(row["created_at"]),
            "updated_at": int(row["updated_at"]),
        }

    def list_presets(self, enabled_only: bool = False):
        if enabled_only:
            rows = self.db.query_all("SELECT preset_id FROM risk_presets WHERE enabled = 1 ORDER BY updated_at DESC")
        else:
            rows = self.db.query_all("SELECT preset_id FROM risk_presets ORDER BY updated_at DESC")
        return [self.get_preset(row["preset_id"]) for row in rows]

    def assign_preset_to_user(self, user_id: str, preset_id: str, assigned_by: str):
        preset = self.get_preset(preset_id)
        if not preset:
            raise ValueError("risk preset not found")
        now_ts = int(time.time())
        self.db.execute(
            "UPDATE user_risk_assignments SET active = 0, updated_at = ? WHERE user_id = ?",
            (now_ts, user_id),
        )
        assignment_id = uuid.uuid4().hex
        self.db.execute(
            """
            INSERT INTO user_risk_assignments(
                assignment_id,user_id,preset_id,assigned_by,active,created_at,updated_at
            ) VALUES(?,?,?,?,?,?,?)
            """,
            (
                assignment_id,
                user_id,
                preset_id,
                assigned_by,
                1,
                now_ts,
                now_ts,
            ),
        )
        return {
            "assignment_id": assignment_id,
            "user_id": user_id,
            "preset_id": preset_id,
            "assigned_by": assigned_by,
            "active": True,
        }

    def active_preset_for_user(self, user_id: str) -> Optional[Dict]:
        row = self.db.query_one(
            """
            SELECT ura.assignment_id, ura.user_id, ura.preset_id, ura.assigned_by, rp.name, rp.tier, rp.policy_json, rp.enabled
            FROM user_risk_assignments ura
            JOIN risk_presets rp ON rp.preset_id = ura.preset_id
            WHERE ura.user_id = ? AND ura.active = 1
            ORDER BY ura.updated_at DESC
            LIMIT 1
            """,
            (user_id,),
        )
        if not row:
            return None
        return {
            "assignment_id": row["assignment_id"],
            "user_id": row["user_id"],
            "preset_id": row["preset_id"],
            "assigned_by": row["assigned_by"],
            "name": row["name"],
            "tier": row["tier"],
            "policy": json.loads(row["policy_json"]),
            "enabled": bool(row["enabled"]),
        }

    def evaluate(self, context: Dict, trace_id: str = "") -> RiskDecision:
        rows = self.db.query_all(
            "SELECT policy_id, policy_json FROM risk_policies WHERE enabled = 1 ORDER BY policy_id ASC"
        )
        triggered: List[str] = []
        reasons: List[str] = []
        codes: List[str] = []

        leverage_x = int(context.get("leverage_x", 0))
        notional_wei = int(context.get("notional_wei", "0"))
        instrument = str(context.get("instrument", "")).upper()
        venue_key = str(context.get("venue_key", "")).lower()
        confidence = float(context.get("signal_confidence", 0.0))
        user_id = str(context.get("user_id", ""))

        for row in rows:
            policy = json.loads(row["policy_json"])
            policy_id = row["policy_id"]
            self._apply_policy(
                policy=policy,
                policy_id=policy_id,
                user_id=user_id,
                leverage_x=leverage_x,
                notional_wei=notional_wei,
                instrument=instrument,
                venue_key=venue_key,
                confidence=confidence,
                triggered=triggered,
                reasons=reasons,
                codes=codes,
            )

        preset = self.active_preset_for_user(user_id) if user_id else None
        preset_id = ""
        if preset and preset.get("enabled"):
            preset_id = "preset:{}".format(preset["preset_id"])
            self._apply_policy(
                policy=preset.get("policy", {}),
                policy_id=preset_id,
                user_id=user_id,
                leverage_x=leverage_x,
                notional_wei=notional_wei,
                instrument=instrument,
                venue_key=venue_key,
                confidence=confidence,
                triggered=triggered,
                reasons=reasons,
                codes=codes,
            )

        allow = len(codes) == 0
        reason = "allowed" if allow else "; ".join(reasons)
        decision = RiskDecision(allow=allow, triggered_policy_ids=triggered, reason=reason, codes=codes)

        self.audit.write(
            "risk.evaluated",
            user_id or "system",
            trace_id,
            {
                "context": {
                    "user_id": user_id,
                    "venue_key": venue_key,
                    "instrument": instrument,
                    "notional_wei": str(notional_wei),
                    "leverage_x": leverage_x,
                    "signal_confidence": confidence,
                },
                "allow": allow,
                "triggered_policy_ids": triggered,
                "codes": codes,
                "reason": reason,
                "preset_id": preset_id,
            },
        )
        return decision

    def _apply_policy(
        self,
        policy: Dict,
        policy_id: str,
        user_id: str,
        leverage_x: int,
        notional_wei: int,
        instrument: str,
        venue_key: str,
        confidence: float,
        triggered: List[str],
        reasons: List[str],
        codes: List[str],
    ):
        max_lev = policy.get("max_leverage_x")
        if max_lev is not None and leverage_x > int(max_lev):
            triggered.append(policy_id)
            reasons.append(f"leverage_x exceeds max ({leverage_x} > {int(max_lev)})")
            codes.append("max_leverage_exceeded")

        max_notional = policy.get("max_notional_wei")
        if max_notional is not None and notional_wei > int(max_notional):
            triggered.append(policy_id)
            reasons.append("notional exceeds max policy")
            codes.append("max_notional_exceeded")

        allowed = policy.get("allowed_instruments")
        if isinstance(allowed, list) and allowed and instrument not in [str(x).upper() for x in allowed]:
            triggered.append(policy_id)
            reasons.append(f"instrument not allowed: {instrument}")
            codes.append("instrument_not_allowed")

        disallowed = policy.get("disallowed_venues")
        if isinstance(disallowed, list) and venue_key in [str(x).lower() for x in disallowed]:
            triggered.append(policy_id)
            reasons.append(f"venue disallowed: {venue_key}")
            codes.append("venue_disallowed")

        conf_floor = policy.get("confidence_floor")
        if conf_floor is not None and confidence < float(conf_floor):
            triggered.append(policy_id)
            reasons.append(f"signal confidence below floor ({confidence:.4f} < {float(conf_floor):.4f})")
            codes.append("confidence_below_floor")

        max_positions = policy.get("max_concurrent_positions")
        if max_positions is not None and user_id:
            open_positions = self.db.query_one(
                "SELECT COUNT(1) AS cnt FROM position_snapshots WHERE user_id = ? AND ABS(size) > 0.0",
                (user_id,),
            )
            if open_positions and int(open_positions["cnt"]) >= int(max_positions):
                triggered.append(policy_id)
                reasons.append("max concurrent positions reached")
                codes.append("max_concurrent_positions")

    def explainable(self, context: Dict, trace_id: str = "") -> Dict:
        decision = self.evaluate(context, trace_id)
        return {
            "allow": decision.allow,
            "policy_ids_triggered": decision.triggered_policy_ids,
            "explanation": decision.reason,
            "codes": decision.codes,
        }
