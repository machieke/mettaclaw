import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from omegaclaw_aaas.service import OmegaClawService


def load_events(path: str) -> List[Dict]:
    content = Path(path).read_text(encoding="utf-8")
    data = json.loads(content)
    if not isinstance(data, list):
        raise ValueError("events file must contain a JSON array")
    return data


def ensure_wallet_linked(service: OmegaClawService, wallet_address: str):
    conn = service.connect_wallet(wallet_address)
    return conn["session"]


def replay_events(
    service: OmegaClawService,
    events: List[Dict],
    base_time: Optional[int] = None,
):
    now_ts = int(time.time()) if base_time is None else int(base_time)
    summary = {
        "processed": 0,
        "wallet_users": {},
        "entitlements": {},
    }

    for idx, event in enumerate(events):
        wallet = str(event.get("wallet_address", "")).strip().lower()
        if not wallet:
            raise ValueError("wallet_address is required in every event")

        session = ensure_wallet_linked(service, wallet)
        summary["wallet_users"][wallet] = session["user_id"]

        timestamp = event.get("timestamp")
        if timestamp is None:
            timestamp = now_ts + idx

        result = service.record_subscription(
            wallet_address=wallet,
            plan_id=str(event.get("plan_id", "")).strip(),
            tx_hash=str(event.get("tx_hash", "")).strip(),
            event_type=str(event.get("event_type", "purchase")).strip().lower(),
            timestamp=int(timestamp),
            trace_id=str(event.get("trace_id", "replay-subscription-events")),
        )

        summary["processed"] += 1
        summary["entitlements"][wallet] = result["entitlement"]

    return summary


def main():
    parser = argparse.ArgumentParser(description="Replay subscription events into OmegaClaw entitlement sync")
    parser.add_argument(
        "--events-file",
        default=str(ROOT / "contracts" / "fixtures" / "sample_subscription_events.json"),
    )
    parser.add_argument("--db-path", default=":memory:")
    parser.add_argument("--base-time", type=int, default=None)
    parser.add_argument("--base-time-now", action="store_true")
    args = parser.parse_args()

    if args.base_time_now:
        base_time = int(time.time())
    else:
        base_time = args.base_time

    if args.db_path:
        os.environ["OMEGACLAW_DB_PATH"] = args.db_path

    service = OmegaClawService()
    try:
        service.bootstrap()
        events = load_events(args.events_file)
        summary = replay_events(service, events, base_time=base_time)
        print(json.dumps(summary, indent=2, sort_keys=True))
    finally:
        service.close()


if __name__ == "__main__":
    main()
