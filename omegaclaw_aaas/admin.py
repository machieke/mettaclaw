import json
import time
import uuid
from typing import Dict

from .audit import AuditLog
from .db import Database
from .errors import DomainError


class AdminService:
    EXECUTION_SWITCH_FLAG = "execution.global_enabled"

    def __init__(self, db: Database, audit: AuditLog):
        self.db = db
        self.audit = audit

    def grant_admin(self, user_id: str, role: str = "operator"):
        now_ts = int(time.time())
        row = self.db.query_one("SELECT admin_id FROM admin_users WHERE user_id = ?", (user_id,))
        if row:
            self.db.execute(
                "UPDATE admin_users SET role = ?, updated_at = ? WHERE user_id = ?",
                (role, now_ts, user_id),
            )
            return
        self.db.execute(
            "INSERT INTO admin_users(admin_id,user_id,role,created_at,updated_at) VALUES(?,?,?,?,?)",
            (uuid.uuid4().hex, user_id, role, now_ts, now_ts),
        )

    def require_admin(self, user_id: str):
        row = self.db.query_one("SELECT role FROM admin_users WHERE user_id = ?", (user_id,))
        if not row:
            raise DomainError("forbidden", "admin privileges required", 403)
        return row["role"]

    def set_feature_flag(self, key: str, enabled: bool, scope: str, description: str, actor_user_id: str):
        self.require_admin(actor_user_id)
        now_ts = int(time.time())
        existing = self.db.query_one("SELECT flag_id FROM feature_flags WHERE key = ?", (key,))
        if existing:
            self.db.execute(
                "UPDATE feature_flags SET enabled = ?, scope = ?, description = ?, updated_at = ? WHERE key = ?",
                (1 if enabled else 0, scope, description, now_ts, key),
            )
        else:
            self.db.execute(
                "INSERT INTO feature_flags(flag_id,key,enabled,scope,description,updated_at) VALUES(?,?,?,?,?,?)",
                (uuid.uuid4().hex, key, 1 if enabled else 0, scope, description, now_ts),
            )
        self.audit.write(
            "admin.feature_flag_changed",
            actor_user_id,
            "",
            {
                "key": key,
                "enabled": bool(enabled),
                "scope": scope,
                "description": description,
            },
        )

    def feature_enabled(self, key: str, default: bool = False):
        row = self.db.query_one("SELECT enabled FROM feature_flags WHERE key = ?", (key,))
        if not row:
            return bool(default)
        return bool(row["enabled"])

    def set_execution_enabled(self, enabled: bool, actor_user_id: str):
        self.set_feature_flag(
            self.EXECUTION_SWITCH_FLAG,
            enabled,
            "global",
            "Emergency kill switch for assisted execution",
            actor_user_id,
        )

    def execution_enabled(self):
        return self.feature_enabled(self.EXECUTION_SWITCH_FLAG, default=True)

    def set_strategy_enabled(self, strategy_id: str, enabled: bool, actor_user_id: str):
        self.require_admin(actor_user_id)
        row = self.db.query_one("SELECT strategy_id FROM strategies WHERE strategy_id = ?", (strategy_id,))
        if not row:
            raise DomainError("strategy_not_found", "strategy not found", 404)
        now_ts = int(time.time())
        self.db.execute(
            "UPDATE strategies SET is_enabled = ?, updated_at = ? WHERE strategy_id = ?",
            (1 if enabled else 0, now_ts, strategy_id),
        )
        self.audit.write(
            "admin.strategy_toggled",
            actor_user_id,
            "",
            {"strategy_id": strategy_id, "enabled": bool(enabled)},
        )

    def set_venue_enabled(self, venue_key: str, enabled: bool, actor_user_id: str):
        self.require_admin(actor_user_id)
        row = self.db.query_one("SELECT venue_id FROM venues WHERE venue_key = ?", (venue_key,))
        if not row:
            raise DomainError("venue_not_found", "venue not found", 404)
        now_ts = int(time.time())
        self.db.execute(
            "UPDATE venues SET enabled = ?, updated_at = ? WHERE venue_key = ?",
            (1 if enabled else 0, now_ts, venue_key),
        )
        self.audit.write(
            "admin.venue_toggled",
            actor_user_id,
            "",
            {"venue_key": venue_key, "enabled": bool(enabled)},
        )

    def venue_matrix(self):
        rows = self.db.query_all("SELECT venue_key, name, enabled, capabilities_json FROM venues ORDER BY venue_key")
        return [
            {
                "venue_key": row["venue_key"],
                "name": row["name"],
                "enabled": bool(row["enabled"]),
                "capabilities": json.loads(row["capabilities_json"]),
            }
            for row in rows
        ]
