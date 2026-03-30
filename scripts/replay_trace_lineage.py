import argparse
import json
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parents[1]

import sys

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from omegaclaw_aaas.db import Database


def _load_trace_events(db: Database, trace_id: str) -> List[Dict]:
    rows = db.query_all(
        "SELECT * FROM audit_events WHERE trace_id = ? ORDER BY created_at ASC",
        (trace_id,),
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


def build_trace_report(db_path: str, trace_id: str) -> Dict:
    db = Database(db_path)
    try:
        db.run_migrations()
        events = _load_trace_events(db, trace_id)

        intent_ids = set()
        signal_ids = set()
        for event in events:
            payload = event.get("payload", {}) or {}
            if payload.get("intent_id"):
                intent_ids.add(str(payload["intent_id"]))
            if payload.get("signal_id"):
                signal_ids.add(str(payload["signal_id"]))

        intents = []
        for intent_id in sorted(intent_ids):
            row = db.query_one("SELECT * FROM execution_intents WHERE intent_id = ?", (intent_id,))
            if not row:
                continue
            attempts = db.query_all(
                "SELECT * FROM execution_attempts WHERE intent_id = ? ORDER BY attempt_no ASC",
                (intent_id,),
            )
            intents.append(
                {
                    "intent_id": row["intent_id"],
                    "user_id": row["user_id"],
                    "signal_id": row["signal_id"],
                    "venue_key": row["venue_key"],
                    "instrument": row["instrument"],
                    "side": row["side"],
                    "status": row["status"],
                    "created_at": int(row["created_at"]),
                    "expires_at": int(row["expires_at"]),
                    "attempts": [
                        {
                            "attempt_id": item["attempt_id"],
                            "attempt_no": int(item["attempt_no"]),
                            "status": item["status"],
                            "adapter": item["adapter"],
                            "error_code": item["error_code"],
                            "error_message": item["error_message"],
                            "created_at": int(item["created_at"]),
                        }
                        for item in attempts
                    ],
                }
            )

        signals = []
        for signal_id in sorted(signal_ids):
            row = db.query_one("SELECT * FROM signals WHERE signal_id = ?", (signal_id,))
            if not row:
                continue
            signals.append(
                {
                    "signal_id": row["signal_id"],
                    "venue": row["venue"],
                    "instrument": row["instrument"],
                    "timestamp": int(row["timestamp"]),
                    "direction": row["direction"],
                    "confidence": float(row["confidence"]),
                    "strategy_id": row["strategy_id"],
                    "strategy_version": row["strategy_version"],
                    "subscription_tier_visibility": row["subscription_tier_visibility"],
                    "status": row["status"],
                }
            )

        return {
            "trace_id": trace_id,
            "event_count": len(events),
            "intent_count": len(intents),
            "signal_count": len(signals),
            "events": events,
            "intents": intents,
            "signals": signals,
        }
    finally:
        db.close()


def main():
    parser = argparse.ArgumentParser(description="Replay signal->execution lineage from audit trace")
    parser.add_argument("--db-path", required=True)
    parser.add_argument("--trace-id", required=True)
    parser.add_argument("--pretty", action="store_true")
    args = parser.parse_args()

    report = build_trace_report(db_path=args.db_path, trace_id=args.trace_id)
    if args.pretty:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print(json.dumps(report, separators=(",", ":"), sort_keys=True))


if __name__ == "__main__":
    main()
