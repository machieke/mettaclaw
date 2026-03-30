import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from omegaclaw_aaas.adapters.mock import MockVenueAdapter
from omegaclaw_aaas.config import AppConfig
from omegaclaw_aaas.service import OmegaClawService


class StatefulPositionAdapter(MockVenueAdapter):
    def __init__(self, venue_key: str = "mock_positions"):
        super().__init__(venue_key=venue_key)
        self._positions = []
        self._account_state = {
            "equity_usd": 12000.0,
            "margin_used_usd": 500.0,
            "available_margin_usd": 11500.0,
        }

    def set_open_positions(self, positions):
        self._positions = [dict(item) for item in positions]

    def fetch_open_positions(self, user_ref: str):
        return [dict(item) for item in self._positions]

    def fetch_account_state(self, user_ref: str):
        out = dict(self._account_state)
        out["user_ref"] = user_ref
        return out


class PositionsServiceTest(unittest.TestCase):
    def setUp(self):
        self.service = OmegaClawService(
            AppConfig(
                database_path=":memory:",
                session_ttl_seconds=3600,
                challenge_ttl_seconds=300,
                default_subscription_days=30,
                entitlement_grace_seconds=3600,
                execution_intent_ttl_seconds=120,
            )
        )
        self.service.bootstrap()
        self.adapter = StatefulPositionAdapter("mock_positions")
        self.service.adapters.register(self.adapter)
        self.service.execution.upsert_venue(
            "mock_positions",
            "Mock Positions Venue",
            self.adapter.capability_matrix(),
            enabled=True,
        )

        conn = self.service.connect_wallet("0x" + "55".rjust(40, "0"))
        self.session = conn["session"]
        self.service.record_subscription(
            wallet_address=self.session["wallet_address"],
            plan_id="pro-monthly",
            tx_hash="0x" + "5" * 64,
            event_type="purchase",
        )

    def tearDown(self):
        self.service.close()

    def test_sync_positions_and_latest_open_snapshot_view(self):
        self.adapter.set_open_positions(
            [
                {
                    "instrument": "ETH-USD",
                    "size": 1.5,
                    "entry_price": 2000.0,
                    "unrealized_pnl": 20.0,
                },
                {
                    "instrument": "BTC-USD",
                    "size": 0.25,
                    "entry_price": 45000.0,
                    "unrealized_pnl": -12.0,
                },
            ]
        )
        first = self.service.sync_positions(
            session_id=self.session["session_id"],
            venue_key="mock_positions",
            now_ts=1000,
        )
        self.assertEqual(1, len(first["venues"]))
        self.assertEqual(2, first["venues"][0]["count"])

        open_positions = self.service.positions(
            session_id=self.session["session_id"],
            venue_key="mock_positions",
            limit=10,
        )
        self.assertEqual(2, len(open_positions))

        self.adapter.set_open_positions(
            [
                {
                    "instrument": "ETH-USD",
                    "size": 1.0,
                    "entry_price": 2050.0,
                    "unrealized_pnl": 35.0,
                }
            ]
        )
        self.service.sync_positions(
            session_id=self.session["session_id"],
            venue_key="mock_positions",
            now_ts=1010,
        )

        after_close = self.service.positions(
            session_id=self.session["session_id"],
            venue_key="mock_positions",
            limit=10,
        )
        self.assertEqual(1, len(after_close))
        self.assertEqual("ETH-USD", after_close[0]["instrument"])

        btc_latest = self.service.db.query_one(
            """
            SELECT size
            FROM position_snapshots
            WHERE user_id = ? AND venue_key = ? AND instrument = ?
            ORDER BY timestamp DESC
            LIMIT 1
            """,
            (self.session["user_id"], "mock_positions", "BTC-USD"),
        )
        self.assertIsNotNone(btc_latest)
        self.assertEqual(0.0, float(btc_latest["size"]))

    def test_account_state_fetch(self):
        out = self.service.account_state(
            session_id=self.session["session_id"],
            venue_key="mock_positions",
        )
        self.assertEqual(1, len(out["states"]))
        state = out["states"][0]
        self.assertEqual("mock_positions", state["venue_key"])
        self.assertIn("equity_usd", state["account_state"])


if __name__ == "__main__":
    unittest.main()
