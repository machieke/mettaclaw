import argparse
import json
import sys
import time
import uuid
from pathlib import Path
from typing import Dict, Optional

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
        now_ts: Optional[int] = None,
    ):
        now = int(time.time()) if now_ts is None else int(now_ts)
        job_id = uuid.uuid4().hex
        self.service.db.execute(
            """
            INSERT INTO execution_jobs(
                job_id,session_id,intent_id,approved,status,attempts,max_attempts,next_run_at,last_error,created_at,updated_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                job_id,
                str(session_id).strip(),
                str(intent_id).strip(),
                1 if approved else 0,
                "pending",
                0,
                max(1, int(max_attempts)),
                now,
                "",
                now,
                now,
            ),
        )
        return self.get_job(job_id)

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

    def process_once(self, now_ts: Optional[int] = None, limit: int = 20) -> Dict[str, int]:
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
        }

        for row in rows:
            job_id = row["job_id"]
            attempts = int(row["attempts"])
            max_attempts = int(row["max_attempts"])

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
                "[execution-worker] picked={} succeeded={} failed={} dead={}".format(
                    out["picked"], out["succeeded"], out["failed"], out["dead"]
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
