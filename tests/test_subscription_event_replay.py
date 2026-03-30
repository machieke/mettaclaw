import os
import sys
import time
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from omegaclaw_aaas.config import AppConfig
from omegaclaw_aaas.service import OmegaClawService
from scripts.replay_subscription_events import load_events, replay_events


class SubscriptionEventReplayTest(unittest.TestCase):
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

    def tearDown(self):
        self.service.close()

    def test_replay_fixture_syncs_entitlements(self):
        fixture = os.path.join(ROOT, "contracts", "fixtures", "sample_subscription_events.json")
        events = load_events(fixture)
        summary = replay_events(self.service, events, base_time=int(time.time()) - 10)

        self.assertEqual(len(events), summary["processed"])
        self.assertIn("0x00000000000000000000000000000000000000aa", summary["entitlements"])
        self.assertIn("0x00000000000000000000000000000000000000bb", summary["entitlements"])

        first = summary["entitlements"]["0x00000000000000000000000000000000000000aa"]
        second = summary["entitlements"]["0x00000000000000000000000000000000000000bb"]

        self.assertEqual("pro", first["tier"])
        self.assertIn(first["status"], ("active", "grace"))
        self.assertEqual("basic", second["tier"])
        self.assertEqual("canceled", second["status"])


if __name__ == "__main__":
    unittest.main()
