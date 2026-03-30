import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from omegaclaw_aaas.config import AppConfig
from omegaclaw_aaas.errors import DomainError
from omegaclaw_aaas.service import OmegaClawService


class AuthRateLimitTest(unittest.TestCase):
    def setUp(self):
        self.service = OmegaClawService(
            AppConfig(
                database_path=":memory:",
                session_ttl_seconds=3600,
                challenge_ttl_seconds=300,
                default_subscription_days=30,
                entitlement_grace_seconds=3600,
                execution_intent_ttl_seconds=120,
                execution_intent_rate_limit_count=20,
                execution_intent_rate_limit_window_seconds=60,
                execution_enqueue_rate_limit_count=30,
                execution_enqueue_rate_limit_window_seconds=60,
                wallet_challenge_rate_limit_count=2,
                wallet_challenge_rate_limit_window_seconds=60,
            )
        )
        self.service.bootstrap()

    def tearDown(self):
        self.service.close()

    def test_wallet_connect_rate_limited(self):
        wallet = "0x" + "77".rjust(40, "0")
        self.service.connect_wallet(wallet)
        self.service.connect_wallet(wallet)
        with self.assertRaises(DomainError) as ctx:
            self.service.connect_wallet(wallet)
        self.assertEqual("rate_limited", ctx.exception.code)
        self.assertEqual(429, ctx.exception.status_code)


if __name__ == "__main__":
    unittest.main()
