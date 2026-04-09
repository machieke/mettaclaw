import os
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


STATIC_ROLES = "\n".join(
    [
        "; capability roles",
        '(default-role "untrusted/public")',
        '(role-admin "*" "trusted-admin")',
        "",
    ]
)

DYNAMIC_ROLES = "; capability roles\n"

STATIC_POLICIES = "\n".join(
    [
        "; capability policies",
        '(role-capability "trusted-admin" "*")',
        '(role-capability "untrusted/public" "send")',
        '(role-capability "untrusted/public" "query")',
        '(policy-admin "*" "trusted-admin")',
        "",
    ]
)

DYNAMIC_POLICIES = "; capability policies\n"


class RuntimeAuthZAdapterBindingsTests(unittest.TestCase):
    def setUp(self):
        self._saved_env = dict(os.environ)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._saved_env)

    def _configure_policy_files(self):
        temp_dir = tempfile.TemporaryDirectory(prefix="runtime-authz-adapter-")
        self.addCleanup(temp_dir.cleanup)

        base = Path(temp_dir.name)
        static_roles_path = base / "capability_roles_static.metta"
        dynamic_roles_path = base / "capability_roles_dynamic.metta"
        static_policies_path = base / "capability_policies_static.metta"
        dynamic_policies_path = base / "capability_policies_dynamic.metta"

        static_roles_path.write_text(STATIC_ROLES, encoding="utf-8")
        dynamic_roles_path.write_text(DYNAMIC_ROLES, encoding="utf-8")
        static_policies_path.write_text(STATIC_POLICIES, encoding="utf-8")
        dynamic_policies_path.write_text(DYNAMIC_POLICIES, encoding="utf-8")

        os.environ["CAPABILITY_STATIC_ROLES_PATH"] = str(static_roles_path)
        os.environ["CAPABILITY_DYNAMIC_ROLES_PATH"] = str(dynamic_roles_path)
        os.environ["CAPABILITY_STATIC_POLICIES_PATH"] = str(static_policies_path)
        os.environ["CAPABILITY_DYNAMIC_POLICIES_PATH"] = str(dynamic_policies_path)
        os.environ["METTACLAW_SELF_ACTOR"] = ""
        os.environ["IRC_USER"] = ""

        return dynamic_policies_path

    def test_adapter_source_embeds_policy_engine_and_does_not_delegate_to_policy_management(self):
        source = (
            SRC_DIR / "authz" / "policy_authz_v1.py"
        ).read_text(encoding="utf-8")
        self.assertNotIn("import policy_management", source)
        self.assertNotIn("from policy_management", source)

    def test_policy_engine_supports_bootstrap_mutation_and_dynamic_allow(self):
        dynamic_policies_path = self._configure_policy_files()

        from authz.policy_authz_v1 import PolicyEngineAuthZProviderV1

        provider = PolicyEngineAuthZProviderV1()

        before = provider.decide("pin", actor="bob", channel="irc")
        self.assertFalse(before.allowed)

        denied, denied_msg = provider.mutate(
            actor="bob",
            channel="irc",
            action="allow",
            role="untrusted/public",
            capability="pin",
        )
        self.assertFalse(denied)
        self.assertIn("policy admin role required", denied_msg)

        bootstrapped, bootstrap_msg = provider.mutate(
            actor="alice",
            channel="irc",
            action="bootstrap-secret-admin",
            role="trusted-admin",
            user="alice",
        )
        self.assertTrue(bootstrapped)
        self.assertIn("bootstrap admin granted", bootstrap_msg)

        admin_decision = provider.decide("pin", actor="alice", channel="irc")
        self.assertTrue(admin_decision.allowed)

        allowed, allowed_msg = provider.mutate(
            actor="alice",
            channel="irc",
            action="allow",
            role="untrusted/public",
            capability="pin",
        )
        self.assertTrue(allowed)
        self.assertIn("dynamic policy updated", allowed_msg)

        after = provider.decide("pin", actor="bob", channel="irc")
        self.assertTrue(after.allowed)

        persisted = dynamic_policies_path.read_text(encoding="utf-8")
        self.assertIn('(allow "untrusted/public" "pin")', persisted)


if __name__ == "__main__":
    unittest.main(verbosity=2)
