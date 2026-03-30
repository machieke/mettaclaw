import hashlib
import json
import sqlite3
import time
from typing import Any, Callable, Dict, Optional

from .db import Database
from .errors import DomainError


class IdempotencyStore:
    def __init__(self, db: Database):
        self.db = db

    @staticmethod
    def _normalize_key(idempotency_key: Optional[str]) -> str:
        return str(idempotency_key or "").strip()

    @staticmethod
    def _hash_request(payload: Dict[str, Any]) -> str:
        normalized = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
        return hashlib.sha256(normalized).hexdigest()

    def _read_existing(self, operation: str, owner_id: str, idempotency_key: str):
        return self.db.query_one(
            """
            SELECT request_hash, response_json
            FROM idempotency_keys
            WHERE operation = ? AND owner_id = ? AND idempotency_key = ?
            """,
            (operation, owner_id, idempotency_key),
        )

    def _materialize_existing(
        self,
        row,
        operation: str,
        owner_id: str,
        idempotency_key: str,
        request_hash: str,
        now_ts: int,
    ):
        if row["request_hash"] != request_hash:
            raise DomainError(
                "idempotency_conflict",
                "idempotency key has already been used for a different request payload",
                409,
                {
                    "operation": operation,
                    "owner_id": owner_id,
                    "idempotency_key": idempotency_key,
                },
            )

        self.db.execute(
            """
            UPDATE idempotency_keys
            SET updated_at = ?
            WHERE operation = ? AND owner_id = ? AND idempotency_key = ?
            """,
            (now_ts, operation, owner_id, idempotency_key),
        )
        try:
            return json.loads(row["response_json"])
        except Exception as exc:
            raise DomainError(
                "idempotency_store_corrupt",
                "stored idempotent response payload is invalid",
                500,
                {
                    "operation": operation,
                    "owner_id": owner_id,
                    "idempotency_key": idempotency_key,
                },
            ) from exc

    def execute(
        self,
        operation: str,
        owner_id: str,
        idempotency_key: Optional[str],
        request_payload: Dict[str, Any],
        producer: Callable[[], Dict[str, Any]],
        now_ts: Optional[int] = None,
    ):
        key = self._normalize_key(idempotency_key)
        if not key:
            return producer()

        op = str(operation).strip().lower()
        owner = str(owner_id).strip()
        if not op or not owner:
            return producer()

        current_ts = int(time.time()) if now_ts is None else int(now_ts)
        request_hash = self._hash_request(request_payload)
        existing = self._read_existing(op, owner, key)
        if existing:
            return self._materialize_existing(existing, op, owner, key, request_hash, current_ts)

        result = producer()
        try:
            self.db.execute(
                """
                INSERT INTO idempotency_keys(
                    operation, owner_id, idempotency_key, request_hash, response_json, created_at, updated_at
                ) VALUES(?,?,?,?,?,?,?)
                """,
                (
                    op,
                    owner,
                    key,
                    request_hash,
                    json.dumps(result, sort_keys=True, separators=(",", ":"), ensure_ascii=True),
                    current_ts,
                    current_ts,
                ),
            )
            return result
        except sqlite3.IntegrityError:
            existing = self._read_existing(op, owner, key)
            if not existing:
                raise
            return self._materialize_existing(existing, op, owner, key, request_hash, current_ts)
