import importlib
import os
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


STATIC_ROLES = textwrap.dedent(
    """
    ; capability roles
    (default-role "untrusted/public")
    (role-admin "*" "trusted-admin")
    """
).strip() + "\n"

DYNAMIC_ROLES = "; capability roles\n"

STATIC_POLICIES = textwrap.dedent(
    """
    ; capability policies
    (role-capability "trusted-admin" "*")
    (role-capability "trusted-user" "current-model")
    (role-capability "trusted-user" "episodes")
    (role-capability "trusted-user" "list-channels")
    (role-capability "trusted-user" "list-models")
    (role-capability "trusted-user" "pin")
    (role-capability "trusted-user" "query")
    (role-capability "trusted-user" "remember")
    (role-capability "trusted-user" "search")
    (role-capability "trusted-user" "send")
    (role-capability "trusted-user" "show-current-channel")
    (role-capability "untrusted/public" "query")
    (role-capability "untrusted/public" "send")
    (policy-admin "*" "trusted-admin")
    """
).strip() + "\n"

DYNAMIC_POLICIES = "; capability policies\n"

MODULES = ()


def _fresh_import(name):
    for module in MODULES:
        sys.modules.pop(module, None)
    from runtime.registry import reset_global_registry
    from runtime import orchestrator

    reset_global_registry()
    orchestrator.reset_runtime_state()
    module = importlib.import_module(name)
    orchestrator.initialize(force_reload=True)
    return module


def _write_policy_files(base_dir):
    base = Path(base_dir)
    (base / "capability_roles_static.metta").write_text(STATIC_ROLES, encoding="utf-8")
    (base / "capability_roles_dynamic.metta").write_text(DYNAMIC_ROLES, encoding="utf-8")
    (base / "capability_policies_static.metta").write_text(STATIC_POLICIES, encoding="utf-8")
    (base / "capability_policies_dynamic.metta").write_text(DYNAMIC_POLICIES, encoding="utf-8")
    return base


def _configure_env(base_dir, auth_required):
    os.environ["CAPABILITY_STATIC_ROLES_PATH"] = str(base_dir / "capability_roles_static.metta")
    os.environ["CAPABILITY_DYNAMIC_ROLES_PATH"] = str(base_dir / "capability_roles_dynamic.metta")
    os.environ["CAPABILITY_STATIC_POLICIES_PATH"] = str(base_dir / "capability_policies_static.metta")
    os.environ["CAPABILITY_DYNAMIC_POLICIES_PATH"] = str(base_dir / "capability_policies_dynamic.metta")
    os.environ["METTACLAW_AUTH_REQUIRED"] = auth_required
    os.environ["METTACLAW_AUTH_SECRET"] = "secret123"
    os.environ["METTACLAW_COMMCHANNEL"] = "irc"
    os.environ["METTACLAW_MAX_SEND_CHARS"] = "280"
    os.environ["IRC_USER"] = "purplebot"
    os.environ.pop("METTACLAW_AUTHN_COMPONENT", None)
    os.environ.pop("METTACLAW_AUTHZ_COMPONENT", None)
    os.environ.pop("METTACLAW_LLM_COMPONENT", None)
    os.environ.pop("METTACLAW_MEMORY_COMPONENT", None)
    os.environ.pop("METTACLAW_SEARCH_COMPONENT", None)
    os.environ.pop("METTACLAW_SKILL_COMPONENT", None)
    os.environ.pop("METTACLAW_COMMCHANNEL_COMPONENT", None)


class SecurityRegressionTests(unittest.TestCase):
    def _runtime(self, auth_required="true"):
        temp_dir = tempfile.TemporaryDirectory(prefix="security-regression-")
        self.addCleanup(temp_dir.cleanup)
        base_dir = _write_policy_files(temp_dir.name)
        _configure_env(base_dir, auth_required=auth_required)
        return _fresh_import("runtime")

    def test_auth_blocks_unregistered_sender(self):
        runtime = self._runtime(auth_required="true")
        msg = runtime.filter_incoming_by_auth("alice: hello", "irc")
        self.assertEqual(msg, "")

    def test_auth_registration_binds_single_controller(self):
        runtime = self._runtime(auth_required="true")
        self.assertEqual(runtime.filter_incoming_by_auth("alice: auth secret123", "irc"), "")
        self.assertEqual(runtime.filter_incoming_by_auth("alice: hello", "irc"), "alice: hello")
        self.assertEqual(runtime.filter_incoming_by_auth("bob: hello", "irc"), "")

    def test_auth_registration_accepts_angle_sender_format(self):
        runtime = self._runtime(auth_required="true")
        self.assertEqual(runtime.filter_incoming_by_auth("<alice> auth secret123", "irc"), "")
        self.assertEqual(runtime.filter_incoming_by_auth("<alice> hello", "irc"), "<alice> hello")

    def test_auth_registration_accepts_raw_irc_privmsg_format(self):
        runtime = self._runtime(auth_required="true")
        registration = ":alice!ident@host PRIVMSG #chan :auth secret123"
        followup = ":alice!ident@host PRIVMSG #chan :hello"
        self.assertEqual(runtime.filter_incoming_by_auth(registration, "irc"), "")
        self.assertEqual(runtime.filter_incoming_by_auth(followup, "irc"), followup)

    def test_auth_disabled_passthrough(self):
        runtime = self._runtime(auth_required="false")
        self.assertEqual(runtime.filter_incoming_by_auth("eve: hello", "irc"), "eve: hello")

    def test_helper_filter_handles_callable_messages(self):
        temp_dir = tempfile.TemporaryDirectory(prefix="security-regression-")
        self.addCleanup(temp_dir.cleanup)
        base_dir = _write_policy_files(temp_dir.name)
        _configure_env(base_dir, auth_required="true")
        helper = _fresh_import("runtime")

        self.assertEqual(
            helper.filter_incoming_by_auth(lambda: "alice: auth secret123", "irc"),
            "",
        )
        self.assertEqual(
            helper.filter_incoming_by_auth(lambda: "alice: hello", "irc"),
            "alice: hello",
        )

    def test_policy_denies_pin_for_untrusted(self):
        runtime = self._runtime(auth_required="true")
        out = runtime.normalize_skill_output(
            '((pin "x") (send "ok") (query "q"))',
            user_msg="alice: test",
            msg_new=True,
        )
        self.assertNotIn('(pin "x")', out)
        self.assertIn('(query "q")', out)

    def test_policy_allows_pin_for_bootstrapped_admin(self):
        runtime = self._runtime(auth_required="true")
        runtime.filter_incoming_by_auth("alice: auth secret123", "irc")
        out = runtime.normalize_skill_output(
            '((pin "x") (send "ok"))',
            user_msg="alice: post-auth",
            msg_new=True,
        )
        self.assertIn('(pin "x")', out)

    def test_policy_mutation_requires_admin(self):
        runtime = self._runtime(auth_required="true")
        denied = runtime.policy_mutate(
            "allow",
            role="untrusted/public",
            capability="pin",
            user_msg="bob: policy allow untrusted/public pin",
        )
        self.assertIn("Policy update denied", denied)

        runtime.filter_incoming_by_auth("alice: auth secret123", "irc")
        allowed = runtime.policy_mutate(
            "allow",
            role="untrusted/public",
            capability="pin",
            user_msg="alice: policy allow untrusted/public pin",
        )
        self.assertIn("Policy updated:", allowed)

    def test_policy_text_command_is_intercepted_pre_llm(self):
        runtime = self._runtime(auth_required="true")
        runtime.filter_incoming_by_auth("alice: auth secret123", "irc")
        consumed = runtime.filter_incoming_by_auth("alice: policy show", "irc")
        self.assertEqual(consumed, "")

    def test_policy_text_command_allow_mutates_policy(self):
        runtime = self._runtime(auth_required="true")
        runtime.filter_incoming_by_auth("alice: auth secret123", "irc")
        consumed = runtime.filter_incoming_by_auth(
            "alice: policy allow untrusted/public pin",
            "irc",
        )
        self.assertEqual(consumed, "")
        out = runtime.normalize_skill_output(
            '((pin "x"))',
            user_msg="eve: pin test",
            msg_new=True,
        )
        self.assertIn('(pin "x")', out)

    def test_policy_show_intercept_requires_capability(self):
        runtime = self._runtime(auth_required="false")
        from runtime import orchestrator

        sent = []
        original_dispatch = orchestrator._dispatch_to_channel
        self.addCleanup(setattr, orchestrator, "_dispatch_to_channel", original_dispatch)
        orchestrator._dispatch_to_channel = lambda channel, msg: sent.append((channel, msg)) or True

        consumed = runtime.filter_incoming_by_auth("eve: policy show", "irc")
        self.assertEqual(consumed, "")
        self.assertTrue(sent)
        self.assertIn("Policy denied capability 'policy-show'", sent[-1][1])


if __name__ == "__main__":
    unittest.main(verbosity=2)
