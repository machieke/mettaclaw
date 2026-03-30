import argparse
import json
import sys
import time
import uuid
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from omegaclaw_aaas.service import OmegaClawService


class ExecutionQueueWorker:
    def __init__(self, service: Optional[OmegaClawService] = None, retry_delay_seconds: int = 5):
        self.service = service or OmegaClawService()
        self.service.bootstrap()
        self._owns_service = service is None
        self.retry_delay_seconds = max(1, int(retry_delay_seconds))

    def close(self):
        if self._owns_service:
            self.service.close()

    def enqueue(
        self,
        session_id: str,
        intent_id: str,
        approved: bool = True,
        max_attempts: int = 3,
        idempotency_key: Optional[str] = None,
        now_ts: Optional[int] = None,
    ):
        now = int(time.time()) if now_ts is None else int(now_ts)
        session_id_norm = str(session_id).strip()
        intent_id_norm = str(intent_id).strip()
        approved_flag = bool(approved)
        attempts_limit = max(1, int(max_attempts))

        def _create_job():
            self.service.rate_limiter.check_or_raise(
                scope="execution.job.enqueue",
                actor_id=session_id_norm,
                limit=self.service.config.execution_enqueue_rate_limit_count,
                window_seconds=self.service.config.execution_enqueue_rate_limit_window_seconds,
                now_ts=now,
            )
            job_id = uuid.uuid4().hex
            self.service.db.execute(
                """
                INSERT INTO execution_jobs(
                    job_id,session_id,intent_id,approved,status,attempts,max_attempts,next_run_at,last_error,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    job_id,
                    session_id_norm,
                    intent_id_norm,
                    1 if approved_flag else 0,
                    "pending",
                    0,
                    attempts_limit,
                    now,
                    "",
                    now,
                    now,
                ),
            )
            return self.get_job(job_id)

        return self.service.idempotency.execute(
            operation="execution.job.enqueue",
            owner_id=session_id_norm,
            idempotency_key=idempotency_key,
            request_payload={
                "intent_id": intent_id_norm,
                "approved": approved_flag,
                "max_attempts": attempts_limit,
            },
            producer=_create_job,
            now_ts=now,
        )

    def get_job(self, job_id: str):
        row = self.service.db.query_one("SELECT * FROM execution_jobs WHERE job_id = ?", (job_id,))
        if not row:
            return None
        return {
            "job_id": row["job_id"],
            "session_id": row["session_id"],
            "intent_id": row["intent_id"],
            "approved": bool(row["approved"]),
            "status": row["status"],
            "attempts": int(row["attempts"]),
            "max_attempts": int(row["max_attempts"]),
            "next_run_at": int(row["next_run_at"]),
            "last_error": row["last_error"],
            "created_at": int(row["created_at"]),
            "updated_at": int(row["updated_at"]),
        }

    def list_jobs(self, limit: int = 100):
        rows = self.service.db.query_all(
            "SELECT * FROM execution_jobs ORDER BY updated_at DESC LIMIT ?",
            (int(limit),),
        )
        return [self.get_job(row["job_id"]) for row in rows]

    def dead_letters(self, limit: int = 100):
        rows = self.service.db.query_all(
            "SELECT * FROM execution_dead_letters ORDER BY created_at DESC LIMIT ?",
            (int(limit),),
        )
        return [
            {
                "dead_id": row["dead_id"],
                "job_id": row["job_id"],
                "session_id": row["session_id"],
                "intent_id": row["intent_id"],
                "error_message": row["error_message"],
                "payload": json.loads(row["payload_json"]),
                "created_at": int(row["created_at"]),
            }
            for row in rows
        ]

    def upsert_auto_policy(
        self,
        user_id: str,
        session_id: str,
        policy_id: Optional[str] = None,
        enabled: bool = True,
        min_confidence: float = 0.7,
        allowed_tiers: Optional[List[str]] = None,
        venue_key: str = "mock_perp",
        max_notional_wei: str = "1000000000000000000",
        leverage_x: int = 2,
        now_ts: Optional[int] = None,
    ):
        now = int(time.time()) if now_ts is None else int(now_ts)
        allowed = sorted({str(x).strip().lower() for x in (allowed_tiers or ["pro", "premium"]) if str(x).strip()})
        pid = str(policy_id or uuid.uuid4().hex).strip()

        existing = self.service.db.query_one(
            "SELECT policy_id FROM auto_execution_policies WHERE policy_id = ?",
            (pid,),
        )
        if existing:
            self.service.db.execute(
                """
                UPDATE auto_execution_policies
                SET user_id = ?, session_id = ?, enabled = ?, min_confidence = ?, allowed_tiers_json = ?,
                    venue_key = ?, max_notional_wei = ?, leverage_x = ?, updated_at = ?
                WHERE policy_id = ?
                """,
                (
                    user_id,
                    session_id,
                    1 if enabled else 0,
                    float(min_confidence),
                    json.dumps(allowed, separators=(",", ":")),
                    str(venue_key).strip().lower(),
                    str(max_notional_wei).strip(),
                    int(leverage_x),
                    now,
                    pid,
                ),
            )
        else:
            self.service.db.execute(
                """
                INSERT INTO auto_execution_policies(
                    policy_id,user_id,session_id,enabled,min_confidence,allowed_tiers_json,
                    venue_key,max_notional_wei,leverage_x,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    pid,
                    user_id,
                    session_id,
                    1 if enabled else 0,
                    float(min_confidence),
                    json.dumps(allowed, separators=(",", ":")),
                    str(venue_key).strip().lower(),
                    str(max_notional_wei).strip(),
                    int(leverage_x),
                    now,
                    now,
                ),
            )
        return self.get_auto_policy(pid)

    def get_auto_policy(self, policy_id: str):
        row = self.service.db.query_one("SELECT * FROM auto_execution_policies WHERE policy_id = ?", (policy_id,))
        if not row:
            return None
        return {
            "policy_id": row["policy_id"],
            "user_id": row["user_id"],
            "session_id": row["session_id"],
            "enabled": bool(row["enabled"]),
            "min_confidence": float(row["min_confidence"]),
            "allowed_tiers": json.loads(row["allowed_tiers_json"]),
            "venue_key": row["venue_key"],
            "max_notional_wei": row["max_notional_wei"],
            "leverage_x": int(row["leverage_x"]),
            "created_at": int(row["created_at"]),
            "updated_at": int(row["updated_at"]),
        }

    def list_auto_policies(self, limit: int = 100):
        rows = self.service.db.query_all(
            "SELECT policy_id FROM auto_execution_policies ORDER BY updated_at DESC LIMIT ?",
            (int(limit),),
        )
        return [self.get_auto_policy(row["policy_id"]) for row in rows]

    def run_auto_enqueue(
        self,
        now_ts: Optional[int] = None,
        policy_limit: int = 50,
        signals_per_policy: int = 20,
        max_attempts: int = 3,
    ):
        if self.service.admin.signals_only_mode_enabled():
            return {
                "policies": 0,
                "evaluated_signals": 0,
                "queued_jobs": 0,
                "skipped": 0,
                "errors": 0,
                "mode_blocked": 1,
            }

        now = int(time.time()) if now_ts is None else int(now_ts)
        rows = self.service.db.query_all(
            """
            SELECT *
            FROM auto_execution_policies
            WHERE enabled = 1
            ORDER BY updated_at ASC
            LIMIT ?
            """,
            (int(policy_limit),),
        )

        summary = {
            "policies": len(rows),
            "evaluated_signals": 0,
            "queued_jobs": 0,
            "skipped": 0,
            "errors": 0,
            "mode_blocked": 0,
        }

        for row in rows:
            user_id = row["user_id"]
            session_id = row["session_id"]
            venue_key = row["venue_key"]
            min_confidence = float(row["min_confidence"])
            allowed_tiers = set(json.loads(row["allowed_tiers_json"]))
            max_notional_wei = row["max_notional_wei"]
            leverage_x = int(row["leverage_x"])

            user_tier = self.service.subscriptions.tier_for_user(user_id)
            if not user_tier or user_tier not in allowed_tiers:
                summary["skipped"] += 1
                continue

            try:
                feed = self.service.signals.feed_for_user(user_id=user_id, now_ts=now, limit=int(signals_per_policy))
            except Exception:
                summary["errors"] += 1
                continue

            for signal in feed.get("signals", []):
                summary["evaluated_signals"] += 1
                if float(signal.get("confidence", 0.0)) < min_confidence:
                    continue

                existing = self.service.db.query_one(
                    """
                    SELECT intent_id
                    FROM execution_intents
                    WHERE user_id = ? AND signal_id = ?
                    ORDER BY created_at DESC
                    LIMIT 1
                    """,
                    (user_id, signal["signal_id"]),
                )
                if existing:
                    continue

                try:
                    intent = self.service.execution.create_intent(
                        user_id=user_id,
                        signal_id=signal["signal_id"],
                        venue_key=venue_key,
                        notional_wei=max_notional_wei,
                        leverage_x=leverage_x,
                        side=signal.get("direction"),
                    )
                    self.enqueue(
                        session_id=session_id,
                        intent_id=intent["intent_id"],
                        approved=True,
                        max_attempts=max_attempts,
                        now_ts=now,
                    )
                    summary["queued_jobs"] += 1
                except Exception:
                    summary["errors"] += 1

        return summary

    def process_once(self, now_ts: Optional[int] = None, limit: int = 20) -> Dict[str, int]:
        if self.service.admin.queue_paused_mode_enabled():
            return {
                "picked": 0,
                "succeeded": 0,
                "failed": 0,
                "dead": 0,
                "paused": 1,
                "isolated": 0,
            }

        now = int(time.time()) if now_ts is None else int(now_ts)
        rows = self.service.db.query_all(
            """
            SELECT *
            FROM execution_jobs
            WHERE status IN ('pending','failed')
              AND next_run_at <= ?
            ORDER BY next_run_at ASC, updated_at ASC
            LIMIT ?
            """,
            (now, int(limit)),
        )

        summary = {
            "picked": len(rows),
            "succeeded": 0,
            "failed": 0,
            "dead": 0,
            "paused": 0,
            "isolated": 0,
        }

        for row in rows:
            job_id = row["job_id"]
            attempts = int(row["attempts"])
            max_attempts = int(row["max_attempts"])

            intent_meta = self.service.db.query_one(
                "SELECT venue_key FROM execution_intents WHERE intent_id = ?",
                (row["intent_id"],),
            )
            venue_key = intent_meta["venue_key"] if intent_meta else ""
            if self.service.admin.adapter_isolated(venue_key):
                self.service.db.execute(
                    """
                    UPDATE execution_jobs
                    SET status = ?, next_run_at = ?, updated_at = ?
                    WHERE job_id = ?
                    """,
                    ("pending", now + self.retry_delay_seconds, now, job_id),
                )
                summary["isolated"] += 1
                continue

            self.service.db.execute(
                "UPDATE execution_jobs SET status = ?, updated_at = ? WHERE job_id = ?",
                ("running", now, job_id),
            )

            try:
                self.service.execute_intent(
                    session_id=row["session_id"],
                    intent_id=row["intent_id"],
                    approved=bool(row["approved"]),
                )
                self.service.db.execute(
                    """
                    UPDATE execution_jobs
                    SET status = ?, attempts = ?, last_error = ?, updated_at = ?
                    WHERE job_id = ?
                    """,
                    ("succeeded", attempts + 1, "", now, job_id),
                )
                summary["succeeded"] += 1
            except Exception as exc:
                attempts += 1
                error_message = str(exc)
                if attempts >= max_attempts:
                    self.service.db.execute(
                        """
                        UPDATE execution_jobs
                        SET status = ?, attempts = ?, last_error = ?, updated_at = ?
                        WHERE job_id = ?
                        """,
                        ("dead", attempts, error_message, now, job_id),
                    )
                    self.service.db.execute(
                        """
                        INSERT INTO execution_dead_letters(dead_id,job_id,session_id,intent_id,error_message,payload_json,created_at)
                        VALUES(?,?,?,?,?,?,?)
                        """,
                        (
                            uuid.uuid4().hex,
                            job_id,
                            row["session_id"],
                            row["intent_id"],
                            error_message,
                            json.dumps(
                                {
                                    "approved": bool(row["approved"]),
                                    "attempts": attempts,
                                    "max_attempts": max_attempts,
                                },
                                separators=(",", ":"),
                            ),
                            now,
                        ),
                    )
                    summary["dead"] += 1
                else:
                    next_run_at = now + self.retry_delay_seconds * attempts
                    self.service.db.execute(
                        """
                        UPDATE execution_jobs
                        SET status = ?, attempts = ?, last_error = ?, next_run_at = ?, updated_at = ?
                        WHERE job_id = ?
                        """,
                        ("failed", attempts, error_message, next_run_at, now, job_id),
                    )
                    summary["failed"] += 1

        return summary


def run_loop(interval_seconds: int = 3, limit: int = 20, retry_delay_seconds: int = 5):
    worker = ExecutionQueueWorker(retry_delay_seconds=retry_delay_seconds)
    try:
        while True:
            out = worker.process_once(limit=limit)
            print(
                "[execution-worker] picked={} succeeded={} failed={} dead={} paused={} isolated={}".format(
                    out["picked"],
                    out["succeeded"],
                    out["failed"],
                    out["dead"],
                    out.get("paused", 0),
                    out.get("isolated", 0),
                )
            )
            time.sleep(max(1, int(interval_seconds)))
    finally:
        worker.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="OmegaClaw execution queue worker")
    parser.add_argument("--interval-seconds", type=int, default=3)
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--retry-delay-seconds", type=int, default=5)
    args = parser.parse_args()

    run_loop(
        interval_seconds=args.interval_seconds,
        limit=args.limit,
        retry_delay_seconds=args.retry_delay_seconds,
    )
