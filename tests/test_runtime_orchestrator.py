import os
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from runtime import orchestrator
from capability_types.authn_v1 import AuthNResult
from capability_types.authz_v1 import AuthZDecision
from capability_types.llm_v1 import LLMResponse
from capability_types.skill_v1 import SkillArgument, SkillDescriptor, SkillResult
from runtime.registry import register_component, reset_global_registry


class RuntimeOrchestratorTests(unittest.TestCase):
    def setUp(self):
        self._saved_env = dict(os.environ)
        os.environ["METTACLAW_RUNTIME_MODE"] = "registry"
        reset_global_registry()
        orchestrator.reset_runtime_state()
        self._polled_messages = ["alice: hello"]
        self._sent_messages = []
        test_case = self

        @register_component(
            interface="commchannel",
            component_id="fake-channel",
            api_version="1.0.0",
            metadata={"priority": 100},
        )
        class FakeChannel:
            component_id = "fake-channel"
            api_version = "1.0.0"

            def start(self):
                return True

            def stop(self):
                return True

            def poll(self):
                values = list(test_case._polled_messages)
                test_case._polled_messages = []
                return values

            def send(self, text):
                test_case._sent_messages.append(str(text or ""))
                return True

        @register_component(
            interface="authn",
            component_id="fake-authn",
            api_version="1.0.0",
            metadata={"priority": 100},
        )
        class FakeAuthN:
            component_id = "fake-authn"
            api_version = "1.0.0"

            def bootstrap(self):
                return None

            def authenticate(self, raw_msg, source_channel):
                return AuthNResult(
                    accepted_payload=str(raw_msg or ""),
                    actor="alice",
                    channel=str(source_channel or ""),
                    consumed=False,
                    authenticated=True,
                )

        @register_component(
            interface="llm",
            component_id="fake-llm",
            api_version="1.0.0",
            metadata={"priority": 100},
        )
        class FakeLLM:
            component_id = "fake-llm"
            api_version = "1.0.0"

            def generate(self, request):
                return LLMResponse(
                    text=f"LLM:{getattr(request, 'prompt', '')}",
                    provider="fake",
                    model=str(getattr(request, "model", "")),
                )

        @register_component(
            interface="memory",
            component_id="fake-memory",
            api_version="1.0.0",
            metadata={"priority": 100},
        )
        class FakeMemory:
            component_id = "fake-memory"
            api_version = "1.0.0"

            def getHistory(self, max_chars=30000):
                return "HISTORY:fake"

            def addToHistory(self, lastmessage, response, sexpr="", msgnew=False, error_feedback=""):
                return True

            def appendToHistory(self, addition):
                return True

            def remember(self, content, time_text=""):
                return "fake-memory-id"

            def query(self, query_text, k=20):
                return f"MEMORY:{query_text}:{k}"

            def episodes(self, needle_time_str, k=20):
                return ""

            def query_rows(self, query_text, k):
                return []

            def query_text(self, query_text, k):
                return f"MEMORY:{query_text}:{k}"

        @register_component(
            interface="authz",
            component_id="fake-authz",
            api_version="1.0.0",
            metadata={"priority": 100},
        )
        class FakeAuthZ:
            component_id = "fake-authz"
            api_version = "1.0.0"

            def decide(self, capability, actor="", channel="", target=""):
                cap = str(capability or "").strip().lower()
                if cap in {"pin", "policy-allow"}:
                    return AuthZDecision(
                        capability=cap,
                        allowed=False,
                        role="trusted-user",
                        reason="denied for regression test",
                    )
                return AuthZDecision(
                    capability=cap,
                    allowed=True,
                    role="trusted-user",
                    reason="allowed",
                )

            def mutate(self, actor, channel, action, role="", capability="", user=""):
                action_name = str(action or "").strip().lower()
                if action_name == "allow":
                    return True, "allow accepted"
                return False, "mutation denied in fake authz"

            def describe_policy(self, actor="", channel=""):
                return f"role=fake actor={actor} channel={channel}"

        @register_component(
            interface="skill",
            component_id="fake-skill",
            api_version="1.0.0",
            metadata={"priority": 100},
        )
        class FakeSkillProvider:
            component_id = "fake-skill"
            api_version = "1.0.0"

            def list_skills(self):
                return [
                    SkillDescriptor(
                        name="query",
                        description="Query memory",
                        required_capability="query",
                        args=[SkillArgument("text", True)],
                    ),
                    SkillDescriptor(
                        name="send",
                        description="Send message",
                        required_capability="send",
                        args=[SkillArgument("text", True)],
                    ),
                    SkillDescriptor(
                        name="policy-show",
                        description="Show policy",
                        required_capability="policy-show",
                        args=[],
                    ),
                    SkillDescriptor(
                        name="pin",
                        description="Pin item",
                        required_capability="pin",
                        args=[SkillArgument("text", True)],
                    ),
                ]

            def invoke(self, call, context):
                name = str(getattr(call, "name", "") or "").strip().lower()
                args = list(getattr(call, "args", []) or [])
                if name == "query":
                    text = str(args[0] if args else "")
                    channel = str((context or {}).get("source_channel", "") or "")
                    return SkillResult(output=f"skill-query:{text}:{channel}", ok=True)
                if name == "fallback":
                    return SkillResult(output="", ok=False, metadata={"fallback": True})
                if name == "pin":
                    return SkillResult(output="PIN:ok", ok=True)
                return SkillResult(output='((send "fake skill invoke"))', ok=True)

        os.environ["METTACLAW_COMMCHANNEL_COMPONENT"] = "fake-channel"
        os.environ["METTACLAW_AUTHN_COMPONENT"] = "fake-authn"
        os.environ["METTACLAW_LLM_COMPONENT"] = "fake-llm"
        os.environ["METTACLAW_MEMORY_COMPONENT"] = "fake-memory"
        os.environ["METTACLAW_AUTHZ_COMPONENT"] = "fake-authz"
        os.environ["METTACLAW_SKILL_COMPONENT"] = "fake-skill"

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._saved_env)
        reset_global_registry()
        orchestrator.reset_runtime_state()

    def test_registry_mode_receive_path_returns_payload(self):
        self._polled_messages = ["alice: hello"]
        payload = orchestrator.receive_and_filter("irc")
        self.assertEqual(payload, "alice: hello")

    def test_policy_intercept_consumes_payload(self):
        self._polled_messages = ["alice: policy show"]
        payload = orchestrator.receive_and_filter("irc")
        self.assertEqual(payload, "")
        self.assertTrue(self._sent_messages)
        self.assertIn("role=fake", self._sent_messages[-1])

    def test_legacy_mode_env_does_not_disable_typed_receive_path(self):
        os.environ["METTACLAW_RUNTIME_MODE"] = "legacy"
        orchestrator.reset_runtime_state()
        self._polled_messages = ["alice: hello"]
        payload = orchestrator.receive_and_filter("irc")
        self.assertEqual(payload, "alice: hello")

    def test_registry_mode_call_llm_routes_to_component(self):
        out = orchestrator.call_llm("hello", model_name="gpt-5.4", max_tokens=42, effort="low")
        self.assertEqual(out, "LLM:hello")

    def test_registry_mode_memory_routes_to_component(self):
        item_id = orchestrator.memory_remember("remember this", "2026-04-08 00:00:00 UTC")
        self.assertEqual(item_id, "fake-memory-id")
        query = orchestrator.memory_query("remember", 5)
        self.assertEqual(query, "MEMORY:remember:5")

    def test_registry_mode_normalize_skill_output_enforces_authz(self):
        out = orchestrator.normalize_skill_output(
            '((pin "x") (query "q"))',
            user_msg="alice: run",
            msg_new=True,
            max_send_chars=280,
        )
        self.assertNotIn('(pin "x")', out)
        self.assertIn('(query "q")', out)

    def test_registry_mode_policy_show_routes_to_authz_component(self):
        out = orchestrator.policy_show(user_msg="alice: policy show")
        self.assertIn("role=fake", out)
        self.assertIn("actor=alice", out)

    def test_registry_mode_policy_mutate_routes_to_authz_component(self):
        allowed = orchestrator.policy_mutate(
            "allow",
            role="trusted-user",
            capability="pin",
            user_msg="alice: policy allow trusted-user pin",
        )
        self.assertIn("Policy updated:", allowed)

        denied = orchestrator.policy_mutate(
            "deny",
            role="trusted-user",
            capability="pin",
            user_msg="alice: policy deny trusted-user pin",
        )
        self.assertIn("Policy update denied:", denied)

    def test_registry_mode_policy_command_intercept_denies_capability(self):
        consumed = orchestrator.intercept_policy_command(
            "alice: policy allow trusted-user pin",
            "irc",
        )
        self.assertTrue(consumed)
        self.assertTrue(self._sent_messages)
        self.assertIn("Policy denied capability 'policy-allow'", self._sent_messages[-1])

    def test_registry_mode_send_message_routes_to_channel_component(self):
        sent = orchestrator.send_message("hello outbound", "irc")
        self.assertTrue(sent)
        self.assertTrue(self._sent_messages)
        self.assertEqual(self._sent_messages[-1], "hello outbound")

    def test_registry_mode_skills_text_comes_from_skill_component(self):
        skills = orchestrator.get_skills_text()
        self.assertIn("- query(text): Query memory capability=query", skills)
        self.assertIn("- send(text): Send message capability=send", skills)

    def test_registry_mode_normalize_skill_output_drops_unregistered_skills(self):
        out = orchestrator.normalize_skill_output(
            '((unknown-skill "x") (query "q"))',
            user_msg="alice: run",
            msg_new=True,
            max_send_chars=280,
        )
        self.assertNotIn('(unknown-skill "x")', out)
        self.assertIn('(query "q")', out)

    def test_registry_mode_execute_skill_command_routes_to_skill_component(self):
        out = orchestrator.execute_skill_command(
            '(query "hello")',
            user_msg="alice: run",
            source_channel="irc",
        )
        self.assertEqual(out, "skill-query:hello:irc")

    def test_registry_mode_execute_skill_command_returns_none_for_provider_fallback(self):
        out = orchestrator.execute_skill_command(
            '(fallback "hello")',
            user_msg="alice: run",
            source_channel="irc",
        )
        self.assertIsNone(out)

    def test_execute_skill_command_routes_even_when_legacy_mode_env_is_set(self):
        os.environ["METTACLAW_RUNTIME_MODE"] = "legacy"
        orchestrator.reset_runtime_state()
        out = orchestrator.execute_skill_command(
            '(query "hello")',
            user_msg="alice: run",
            source_channel="irc",
        )
        self.assertEqual(out, "skill-query:hello:irc")

    def test_execute_skill_command_enforces_authz_capability(self):
        out = orchestrator.execute_skill_command(
            '(pin "hello")',
            user_msg="alice: run",
            source_channel="irc",
        )
        self.assertIn("Policy denied capability 'pin'", out)

    def test_execute_skill_command_validates_required_args(self):
        out = orchestrator.execute_skill_command(
            "(query)",
            user_msg="alice: run",
            source_channel="irc",
        )
        self.assertIn("Invalid arguments for skill 'query'", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
