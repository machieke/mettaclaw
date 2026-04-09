import os
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import runtime
from runtime import orchestrator
from runtime.dispatch.commchannel import receive_and_filter
from runtime.registry import register_component, reset_global_registry


class RuntimeReceiveNormalizationTests(unittest.TestCase):
    def setUp(self):
        self._saved_env = dict(os.environ)
        reset_global_registry()
        orchestrator.reset_runtime_state()

        @register_component(
            interface="commchannel",
            component_id="normalize-fake-channel",
            api_version="1.0.0",
            metadata={"priority": 100},
        )
        class FakeChannel:
            component_id = "normalize-fake-channel"
            api_version = "1.0.0"

            def start(self):
                return True

            def poll(self):
                return ["alice: hello"]

            def send(self, text):
                return True

            def stop(self):
                return True

        os.environ["METTACLAW_COMMCHANNEL_COMPONENT"] = "normalize-fake-channel"

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._saved_env)
        reset_global_registry()
        orchestrator.reset_runtime_state()

    def test_normalize_received_message_maps_common_empty_placeholders_to_empty(self):
        self.assertEqual(runtime.normalize_received_message(None), "")
        self.assertEqual(runtime.normalize_received_message('""'), "")
        self.assertEqual(runtime.normalize_received_message("''"), "")
        self.assertEqual(runtime.normalize_received_message("[]"), "")
        self.assertEqual(runtime.normalize_received_message("None"), "")
        self.assertEqual(runtime.normalize_received_message("null"), "")

    def test_normalize_received_message_joins_list_payloads(self):
        payload = runtime.normalize_received_message(["alice: hi", "", "None", "bob: hello"])
        self.assertEqual(payload, "alice: hi | bob: hello")

    def test_receive_and_filter_returns_empty_string_when_authn_component_unavailable(self):
        payload = receive_and_filter(component_id="normalize-fake-channel", source_channel="irc")
        self.assertEqual(payload, "")

    def test_build_context_text_returns_prompt_skills_history_scaffold(self):
        rendered = runtime.build_context_text(last_results="", max_feedback=1000, max_history=1000)
        self.assertIsInstance(rendered, str)
        self.assertIn("PROMPT:", rendered)
        self.assertIn("SKILLS:", rendered)
        self.assertIn("HISTORY:", rendered)
        self.assertIn("TIME:", rendered)


if __name__ == "__main__":
    unittest.main(verbosity=2)
