import argparse
import random
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from omegaclaw_aaas.service import OmegaClawService


def parse_markets(raw: str) -> List[Dict[str, str]]:
    items = []
    for token in str(raw or "").split(","):
        token = token.strip()
        if not token:
            continue
        if ":" in token:
            venue, instrument = token.split(":", 1)
        else:
            venue, instrument = "mock_perp", token
        items.append({"venue": venue.strip().lower(), "instrument": instrument.strip().upper()})
    return items


class SignalWorker:
    def __init__(self, service: Optional[OmegaClawService] = None, seed: int = 42):
        self.service = service or OmegaClawService()
        self.service.bootstrap()
        self._owns_service = service is None
        self.rng = random.Random(seed)
        self.price_state: Dict[str, float] = {}

    def close(self):
        if self._owns_service:
            self.service.close()

    def run_cycle(self, markets: List[Dict[str, str]], now_ts: Optional[int] = None):
        ts = int(time.time()) if now_ts is None else int(now_ts)
        generated = []

        for market in markets:
            venue = market["venue"]
            instrument = market["instrument"]
            key = "{}:{}".format(venue, instrument)

            current = self.price_state.get(key)
            if current is None:
                current = 100.0 if "ETH" in instrument else 50000.0

            move = self.rng.uniform(-0.004, 0.004)
            nxt = max(0.0001, current * (1.0 + move))
            self.price_state[key] = nxt

            signal = self.service.ingest_and_generate_signal(
                venue=venue,
                instrument=instrument,
                price=nxt,
                timestamp=ts,
            )
            if signal:
                generated.append(signal)

        return {
            "timestamp": ts,
            "markets": len(markets),
            "generated_signals": generated,
            "generated_count": len(generated),
        }


def run_loop(markets: List[Dict[str, str]], interval_seconds: int, once: bool = False, seed: int = 42):
    worker = SignalWorker(seed=seed)
    try:
        while True:
            cycle = worker.run_cycle(markets)
            print(
                "[signal-worker] ts={} markets={} generated={}".format(
                    cycle["timestamp"], cycle["markets"], cycle["generated_count"]
                )
            )
            if once:
                break
            time.sleep(max(1, int(interval_seconds)))
    finally:
        worker.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="OmegaClaw signal worker")
    parser.add_argument(
        "--markets",
        default="mock_perp:ETH-USD,mock_perp:BTC-USD",
        help="comma list of venue:instrument pairs",
    )
    parser.add_argument("--interval-seconds", type=int, default=15)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()

    markets = parse_markets(args.markets)
    if not markets:
        raise SystemExit("No markets configured")

    run_loop(
        markets=markets,
        interval_seconds=args.interval_seconds,
        once=args.once,
        seed=args.seed,
    )
