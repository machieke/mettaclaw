import os
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


class RuntimeAuthNAdapterBindingsTests(unittest.TestCase):
    def setUp(self):
        self._saved_env = dict(os.environ)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._saved_env)

    def test_adapter_source_embeds_authn_logic_and_does_not_delegate_to_auth_runtime(self):
        source = (
            SRC_DIR / "authn" / "secret_authn_v1.py"
        ).read_text(encoding="utf-8")
        self.assertNotIn("import auth_runtime", source)
        self.assertNotIn("from auth_runtime", source)

    def test_one_time_secret_flow_registers_actor_and_filters_messages(self):
        os.environ["METTACLAW_AUTH_REQUIRED"] = "true"
        os.environ["METTACLAW_AUTH_SECRET"] = "s3cr3t"

        from authn.secret_authn_v1 import OneTimeSecretAuthNProviderV1

        provider = OneTimeSecretAuthNProviderV1()
        provider.bootstrap()

        blocked = provider.authenticate("alice: hello", "irc")
        self.assertEqual(blocked.accepted_payload, "")
        self.assertTrue(blocked.consumed)
        self.assertFalse(blocked.authenticated)

        registration = provider.authenticate("alice: auth s3cr3t", "irc")
        self.assertEqual(registration.accepted_payload, "")
        self.assertTrue(registration.consumed)
        self.assertTrue(registration.authenticated)

        user, channel = provider.consume_registration_event()
        self.assertEqual(user, "alice")
        self.assertEqual(channel, "irc")

        user2, channel2 = provider.consume_registration_event()
        self.assertEqual(user2, "")
        self.assertEqual(channel2, "")

        accepted = provider.authenticate("alice: ping | bob: ignored", "irc")
        self.assertEqual(accepted.accepted_payload, "alice: ping")
        self.assertEqual(accepted.actor, "alice")
        self.assertFalse(accepted.consumed)
        self.assertTrue(accepted.authenticated)

        wrong_channel = provider.authenticate("alice: ping", "mattermost")
        self.assertEqual(wrong_channel.accepted_payload, "")
        self.assertTrue(wrong_channel.consumed)

    def test_auth_disabled_passes_messages_through(self):
        os.environ["METTACLAW_AUTH_REQUIRED"] = "false"

        from authn.secret_authn_v1 import OneTimeSecretAuthNProviderV1

        provider = OneTimeSecretAuthNProviderV1()
        result = provider.authenticate("eve: hi", "irc")
        self.assertEqual(result.accepted_payload, "eve: hi")
        self.assertFalse(result.consumed)
        self.assertEqual(result.actor, "eve")

    def test_repeated_auth_command_is_consumed_after_registration(self):
        os.environ["METTACLAW_AUTH_REQUIRED"] = "true"
        os.environ["METTACLAW_AUTH_SECRET"] = "s3cr3t"

        from authn.secret_authn_v1 import OneTimeSecretAuthNProviderV1

        provider = OneTimeSecretAuthNProviderV1()
        provider.bootstrap()

        registration = provider.authenticate("alice: auth s3cr3t", "irc")
        self.assertEqual(registration.accepted_payload, "")
        self.assertTrue(registration.authenticated)
        provider.consume_registration_event()

        repeated_auth = provider.authenticate("alice: auth s3cr3t", "irc")
        self.assertEqual(repeated_auth.accepted_payload, "")
        self.assertTrue(repeated_auth.consumed)
        self.assertTrue(repeated_auth.authenticated)

        follow_up = provider.authenticate("alice: query \"status\"", "irc")
        self.assertEqual(follow_up.accepted_payload, "alice: query \"status\"")
        self.assertFalse(follow_up.consumed)
        self.assertTrue(follow_up.authenticated)


if __name__ == "__main__":
    unittest.main(verbosity=2)
