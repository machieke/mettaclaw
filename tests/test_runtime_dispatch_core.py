import os
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import runtime
from capability_types.llm_v1 import LLMResponse
from runtime.registry import register_component, reset_global_registry


class RuntimeDispatchCoreTests(unittest.TestCase):
    def setUp(self):
        self._saved_env = dict(os.environ)
        reset_global_registry()

        @register_component(
            interface="llm",
            component_id="fake-llm-dispatch",
            api_version="1.0.0",
            metadata={"priority": 100},
        )
        class FakeLLMDispatch:
            component_id = "fake-llm-dispatch"
            api_version = "1.0.0"

            def generate(self, request):
                return LLMResponse(
                    text=(
                        f"LLM:{getattr(request, 'prompt', '')}:"
                        f"{getattr(request, 'model', '')}:"
                        f"{getattr(request, 'max_output_tokens', '')}:"
                        f"{getattr(request, 'reasoning_effort', '')}"
                    ),
                    provider="fake",
                    model="fake",
                )

        os.environ["METTACLAW_LLM_COMPONENT"] = "fake-llm-dispatch"

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._saved_env)
        reset_global_registry()

    def test_dispatch_default_llm_generate_accepts_plain_args(self):
        out = runtime.dispatch_default("llm", "generate", "hello", "gpt-5.4", 33, "low")
        self.assertEqual(out, "LLM:hello:gpt-5.4:33:low")

    def test_dispatch_default_accepts_interface_method_notation(self):
        out = runtime.dispatch_default("llm.generate", "hello", "gpt-5.4", 21, "medium")
        self.assertEqual(out, "LLM:hello:gpt-5.4:21:medium")

    def test_dispatch_component_llm_generate_accepts_plain_args(self):
        out = runtime.dispatch_component("llm", "fake-llm-dispatch", "generate", "hi", "gpt-5.4", 7, "medium")
        self.assertEqual(out, "LLM:hi:gpt-5.4:7:medium")

    def test_dispatch_default_accepts_symbol_wrapped_identifiers(self):
        out = runtime.dispatch_default("Symbol(llm)", "Symbol(generate)", "hello", "gpt-5.4", 11, "low")
        self.assertEqual(out, "LLM:hello:gpt-5.4:11:low")

    def test_dispatch_default_accepts_symbol_wrapped_interface_method_notation(self):
        out = runtime.dispatch_default("Symbol(llm.generate)", "hello", "gpt-5.4", 13, "low")
        self.assertEqual(out, "LLM:hello:gpt-5.4:13:low")

    def test_dispatch_component_accepts_symbol_wrapped_identifiers(self):
        out = runtime.dispatch_component(
            "Symbol(llm)",
            "Symbol(fake-llm-dispatch)",
            "Symbol(generate)",
            "hey",
            "gpt-5.4",
            9,
            "medium",
        )
        self.assertEqual(out, "LLM:hey:gpt-5.4:9:medium")


if __name__ == "__main__":
    unittest.main(verbosity=2)
