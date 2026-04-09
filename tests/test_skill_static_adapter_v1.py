import os
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from skill.static_skill_v1 import StaticSkillCatalogV1
from capability_types.skill_v1 import SkillCall


class _FakeOrchestrator:
    def __init__(self):
        self.calls = []

    def send_message(self, text, source_channel=""):
        self.calls.append(("send_message", str(text or ""), str(source_channel or "")))
        return True

    def memory_query(self, query_text, k=20):
        self.calls.append(("memory_query", str(query_text or ""), int(k)))
        return f"QUERY:{query_text}:{k}"

    def memory_remember(self, content, time_text=""):
        self.calls.append(("memory_remember", str(content or ""), str(time_text or "")))
        return f"REMEMBER:{content}:{time_text}"

    def search(self, query_text, max_results=10):
        self.calls.append(("search", str(query_text or ""), int(max_results)))
        return f"SEARCH:{query_text}:{max_results}"


class SkillStaticAdapterV1Tests(unittest.TestCase):
    def _adapter_with_fake_orchestrator(self):
        adapter = StaticSkillCatalogV1()
        fake = _FakeOrchestrator()
        adapter._orchestrator = lambda: fake
        return adapter, fake

    def test_send_invokes_orchestrator_channel_dispatch(self):
        adapter, fake = self._adapter_with_fake_orchestrator()
        result = adapter.invoke(
            SkillCall(name="send", args=["hello"]),
            context={"source_channel": "irc", "user_msg": "alice: run"},
        )
        self.assertTrue(result.ok)
        self.assertEqual(result.output, "True")
        self.assertIn(("send_message", "hello", "irc"), fake.calls)

    def test_catalog_includes_legacy_file_and_shell_skills(self):
        adapter = StaticSkillCatalogV1()
        names = {item.name for item in adapter.list_skills()}
        self.assertIn("shell", names)
        self.assertIn("read-file", names)
        self.assertIn("write-file", names)
        self.assertIn("append-file", names)
        self.assertNotIn("policy-show", names)
        self.assertNotIn("policy-set-role", names)

    def test_search_and_episodes_route_without_fallback(self):
        adapter, fake = self._adapter_with_fake_orchestrator()
        adapter._episodes_around = lambda needle, k: f"EPISODES:{needle}:{k}"

        searched = adapter.invoke(SkillCall(name="search", args=["omega"]), context={"source_channel": "irc"})
        self.assertTrue(searched.ok)
        self.assertEqual(searched.output, "SEARCH:omega:10")
        self.assertIn(("search", "omega", 10), fake.calls)

        episodes = adapter.invoke(
            SkillCall(name="episodes", args=["2026-04-08 00:00:00", "5"]),
            context={},
        )
        self.assertTrue(episodes.ok)
        self.assertEqual(episodes.output, "EPISODES:2026-04-08 00:00:00:5")

    def test_shell_route_without_fallback(self):
        adapter = StaticSkillCatalogV1()
        adapter._shell_command = lambda command: f"SHELL:{command}"
        result = adapter.invoke(SkillCall(name="shell", args=["echo hi"]), context={})
        self.assertTrue(result.ok)
        self.assertEqual(result.output, "SHELL:echo hi")

    def test_read_write_append_file_route_without_fallback(self):
        adapter = StaticSkillCatalogV1()
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "sample.txt")

            wrote = adapter.invoke(
                SkillCall(name="write-file", args=[path, "line1"]),
                context={},
            )
            self.assertTrue(wrote.ok)
            self.assertEqual(wrote.output, "True")

            appended = adapter.invoke(
                SkillCall(name="append-file", args=[path, "line2"]),
                context={},
            )
            self.assertTrue(appended.ok)
            self.assertEqual(appended.output, "True")

            read_back = adapter.invoke(
                SkillCall(name="read-file", args=[path]),
                context={},
            )
            self.assertTrue(read_back.ok)
            self.assertIn("line1", read_back.output)
            self.assertIn("line2", read_back.output)

            missing_append = adapter.invoke(
                SkillCall(name="append-file", args=[os.path.join(tmpdir, "missing.txt"), "lineX"]),
                context={},
            )
            self.assertFalse(missing_append.ok)
            self.assertEqual(missing_append.output, "False")

    def test_query_invokes_orchestrator_memory_query_with_optional_k(self):
        adapter, fake = self._adapter_with_fake_orchestrator()
        result = adapter.invoke(
            SkillCall(name="query", args=["needle", "7"]),
            context={},
        )
        self.assertTrue(result.ok)
        self.assertEqual(result.output, "QUERY:needle:7")
        self.assertIn(("memory_query", "needle", 7), fake.calls)

    def test_remember_invokes_orchestrator_memory_remember(self):
        adapter, fake = self._adapter_with_fake_orchestrator()
        result = adapter.invoke(
            SkillCall(name="remember", args=["note", "2026-04-08 00:00:00 UTC"]),
            context={},
        )
        self.assertTrue(result.ok)
        self.assertEqual(result.output, "REMEMBER:note:2026-04-08 00:00:00 UTC")
        self.assertIn(("memory_remember", "note", "2026-04-08 00:00:00 UTC"), fake.calls)

    def test_policy_skills_fallback_when_not_exposed(self):
        adapter, fake = self._adapter_with_fake_orchestrator()
        shown = adapter.invoke(
            SkillCall(name="policy-show", args=[]),
            context={"user_msg": "alice: policy show"},
        )
        self.assertFalse(shown.ok)
        self.assertEqual(shown.output, "")
        self.assertTrue(shown.metadata.get("fallback"))

        mutated = adapter.invoke(
            SkillCall(name="policy-set-role", args=["bob", "trusted-user"]),
            context={"user_msg": "alice: policy set-role bob trusted-user"},
        )
        self.assertFalse(mutated.ok)
        self.assertEqual(mutated.output, "")
        self.assertTrue(mutated.metadata.get("fallback"))
        self.assertEqual(fake.calls, [])

    def test_unsupported_skill_returns_fallback_metadata(self):
        adapter, _ = self._adapter_with_fake_orchestrator()
        result = adapter.invoke(SkillCall(name="metta", args=["(+ 1 2)"]), context={})
        self.assertFalse(result.ok)
        self.assertEqual(result.output, "")
        self.assertTrue(result.metadata.get("fallback"))
        self.assertEqual(result.metadata.get("skill"), "metta")


if __name__ == "__main__":
    unittest.main(verbosity=2)
