import os
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import runtime as helper
from runtime import orchestrator
from capability_types.authz_v1 import AuthZDecision
from capability_types.llm_v1 import LLMResponse
from capability_types.skill_v1 import SkillArgument, SkillDescriptor, SkillResult
from runtime.registry import register_component, reset_global_registry


class HelperRegistryRoutingTests(unittest.TestCase):
    def setUp(self):
        self._saved_env = dict(os.environ)
        os.environ["METTACLAW_RUNTIME_MODE"] = "registry"
        os.environ["METTACLAW_LLM_COMPONENT"] = "helper-routing-fake-llm"
        os.environ["METTACLAW_MEMORY_COMPONENT"] = "helper-routing-fake-memory"
        os.environ["METTACLAW_AUTHZ_COMPONENT"] = "helper-routing-fake-authz"
        os.environ["METTACLAW_COMMCHANNEL_COMPONENT"] = "helper-routing-fake-channel"
        os.environ["METTACLAW_SKILL_COMPONENT"] = "helper-routing-fake-skill"

        reset_global_registry()
        orchestrator.reset_runtime_state()
        self._sent_messages = []
        test_case = self

        @register_component(
            interface="llm",
            component_id="helper-routing-fake-llm",
            api_version="1.0.0",
            metadata={"priority": 100},
        )
        class FakeLLM:
            component_id = "helper-routing-fake-llm"
            api_version = "1.0.0"

            def generate(self, request):
                return LLMResponse(text=f"HELPER-LLM:{getattr(request, 'prompt', '')}")

        @register_component(
            interface="memory",
            component_id="helper-routing-fake-memory",
            api_version="1.0.0",
            metadata={"priority": 100},
        )
        class FakeMemory:
            component_id = "helper-routing-fake-memory"
            api_version = "1.0.0"

            def getHistory(self, max_chars=30000):
                return "HELPER-HISTORY"

            def addToHistory(self, lastmessage, response, sexpr="", msgnew=False, error_feedback=""):
                return True

            def appendToHistory(self, addition):
                return True

            def remember(self, content, time_text=""):
                return "helper-memory-id"

            def query(self, query_text, k=20):
                return f"HELPER-MEM:{query_text}:{k}"

            def episodes(self, needle_time_str, k=20):
                return ""

            def query_rows(self, query_text, k):
                return []

            def query_text(self, query_text, k):
                return f"HELPER-MEM:{query_text}:{k}"

        @register_component(
            interface="authz",
            component_id="helper-routing-fake-authz",
            api_version="1.0.0",
            metadata={"priority": 100},
        )
        class FakeAuthZ:
            component_id = "helper-routing-fake-authz"
            api_version = "1.0.0"

            def decide(self, capability, actor="", channel="", target=""):
                cap = str(capability or "").strip().lower()
                allowed = cap != "pin"
                return AuthZDecision(
                    capability=cap,
                    allowed=allowed,
                    role="helper-role",
                    reason="allowed" if allowed else "pin denied for helper test",
                )

            def mutate(self, actor, channel, action, role="", capability="", user=""):
                if str(action or "").strip().lower() == "allow":
                    return True, "helper allow accepted"
                return False, "helper deny accepted"

            def describe_policy(self, actor="", channel=""):
                return f"HELPER-AUTHZ actor={actor} channel={channel}"

        @register_component(
            interface="commchannel",
            component_id="helper-routing-fake-channel",
            api_version="1.0.0",
            metadata={"priority": 100},
        )
        class FakeChannel:
            component_id = "helper-routing-fake-channel"
            api_version = "1.0.0"

            def start(self):
                return True

            def stop(self):
                return True

            def poll(self):
                return []

            def send(self, text):
                test_case._sent_messages.append(str(text or ""))
                return True

        @register_component(
            interface="skill",
            component_id="helper-routing-fake-skill",
            api_version="1.0.0",
            metadata={"priority": 100},
        )
        class FakeSkillProvider:
            component_id = "helper-routing-fake-skill"
            api_version = "1.0.0"

            def list_skills(self):
                return [
                    SkillDescriptor(
                        name="query",
                        description="Helper query",
                        required_capability="query",
                        args=[SkillArgument("text", True)],
                    ),
                    SkillDescriptor(
                        name="send",
                        description="Helper send",
                        required_capability="send",
                        args=[SkillArgument("text", True)],
                    ),
                    SkillDescriptor(
                        name="pin",
                        description="Helper pin",
                        required_capability="pin",
                        args=[SkillArgument("text", True)],
                    ),
                ]

            def invoke(self, call, context):
                name = str(getattr(call, "name", "") or "").strip().lower()
                args = list(getattr(call, "args", []) or [])
                if name == "query":
                    text = str(args[0] if args else "")
                    return SkillResult(output=f"HELPER-SKILL:{text}", ok=True)
                if name == "pin":
                    return SkillResult(output="HELPER-PIN:ok", ok=True)
                if name == "unsupported":
                    return SkillResult(output="", ok=False, metadata={"fallback": True})
                return SkillResult(output='((send "helper fake skill invoke"))', ok=True)

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._saved_env)
        reset_global_registry()
        orchestrator.reset_runtime_state()

    def test_helper_call_llm_routes_via_registry(self):
        out = helper.call_llm("hi there", model_name="gpt-5.4", max_tokens=20, effort="low")
        self.assertEqual(out, "HELPER-LLM:hi there")

    def test_helper_memory_routes_via_registry(self):
        item_id = helper.memory_remember("a memory", "2026-04-08 00:00:00 UTC")
        self.assertEqual(item_id, "helper-memory-id")
        query = helper.memory_query("a memory", 3)
        self.assertEqual(query, "HELPER-MEM:a memory:3")

    def test_helper_normalize_skill_output_routes_via_registry(self):
        out = helper.normalize_skill_output(
            '((pin "x") (query "q"))',
            user_msg="alice: run",
            msg_new=True,
            max_send_chars=280,
        )
        self.assertNotIn('(pin "x")', out)
        self.assertIn('(query "q")', out)

    def test_helper_policy_routes_via_registry(self):
        shown = helper.policy_show(user_msg="alice: policy show")
        self.assertIn("HELPER-AUTHZ", shown)
        self.assertIn("actor=alice", shown)

        allowed = helper.policy_mutate(
            "allow",
            role="trusted-user",
            capability="pin",
            user_msg="alice: policy allow trusted-user pin",
        )
        self.assertIn("Policy updated:", allowed)

    def test_helper_send_message_routes_via_registry(self):
        sent = helper.send_message("outbound helper text", source_channel="irc")
        self.assertTrue(sent)
        self.assertTrue(self._sent_messages)
        self.assertEqual(self._sent_messages[-1], "outbound helper text")

    def test_helper_get_skills_text_routes_via_registry(self):
        text = helper.get_skills_text()
        self.assertIn("- query(text): Helper query capability=query", text)
        self.assertIn("- send(text): Helper send capability=send", text)

    def test_helper_execute_skill_command_routes_via_registry(self):
        out = helper.execute_skill_command(
            '(query "hello")',
            user_msg="alice: run",
            source_channel="irc",
        )
        self.assertEqual(out, "HELPER-SKILL:hello")

    def test_helper_execute_skill_command_returns_fallback_sentinel(self):
        out = helper.execute_skill_command(
            '(unsupported "hello")',
            user_msg="alice: run",
            source_channel="irc",
        )
        self.assertEqual(out, helper.SKILL_FALLBACK_SENTINEL)

    def test_helper_execute_skill_command_enforces_authz_capability(self):
        out = helper.execute_skill_command(
            '(pin "hello")',
            user_msg="alice: run",
            source_channel="irc",
        )
        self.assertIn("Policy denied capability 'pin'", out)

    def test_helper_execute_skill_command_validates_required_args(self):
        out = helper.execute_skill_command(
            "(query)",
            user_msg="alice: run",
            source_channel="irc",
        )
        self.assertIn("Invalid arguments for skill 'query'", out)

    def test_helper_execute_skill_command_stays_typed_when_legacy_mode_env_is_set(self):
        os.environ["METTACLAW_RUNTIME_MODE"] = "legacy"
        orchestrator.reset_runtime_state()
        out = helper.execute_skill_command(
            '(query "hello")',
            user_msg="alice: run",
            source_channel="irc",
        )
        self.assertEqual(out, "HELPER-SKILL:hello")

    def test_helper_get_skills_text_stays_typed_when_legacy_mode_env_is_set(self):
        os.environ["METTACLAW_RUNTIME_MODE"] = "legacy"
        text = helper.get_skills_text()
        self.assertIn("- query(text): Helper query capability=query", text)
        self.assertIn("- send(text): Helper send capability=send", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
