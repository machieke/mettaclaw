import os
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from runtime import orchestrator
from capability_types.llm_v1 import LLMResponse
from runtime.registry import get_global_registry, register_component, reset_global_registry


class RuntimeOrchestratorLLMDispatchTests(unittest.TestCase):
    def setUp(self):
        self._saved_env = dict(os.environ)
        self._saved_loader = orchestrator.load_components
        os.environ["METTACLAW_RUNTIME_MODE"] = "registry"
        os.environ.pop("METTACLAW_PROVIDER", None)
        os.environ.pop("METTACLAW_LLM_COMPONENT", None)

        reset_global_registry()
        orchestrator.reset_runtime_state()
        orchestrator.load_components = lambda strict=False, force_reload=False: ([], {})

        @register_component(
            interface="llm",
            component_id="openai",
            api_version="1.0.0",
            metadata={
                "priority": 200,
                "provider_aliases": ["openai", "codex"],
                "capability_config": {"implementationId": "openai", "latestConfigSchemaVersion": "1.2.0"},
            },
        )
        class FakeOpenAI:
            component_id = "openai"
            api_version = "1.0.0"

            def generate(self, request):
                return LLMResponse(text=f"OPENAI:{getattr(request, 'prompt', '')}", provider="openai", model="fake")

        @register_component(
            interface="llm",
            component_id="asicloud",
            api_version="1.0.0",
            metadata={
                "priority": 100,
                "provider_aliases": ["asicloud", "minimax"],
                "capability_config": {"implementationId": "asicloud", "latestConfigSchemaVersion": "1.0.0"},
            },
        )
        class FakeASICloud:
            component_id = "asicloud"
            api_version = "1.0.0"

            def generate(self, request):
                return LLMResponse(text=f"ASICLOUD:{getattr(request, 'prompt', '')}", provider="asicloud", model="fake")

        @register_component(
            interface="llm",
            component_id="ollama",
            api_version="1.0.0",
            metadata={
                "priority": 100,
                "provider_aliases": ["ollama", "llama"],
                "capability_config": {"implementationId": "ollama", "latestConfigSchemaVersion": "1.1.0"},
            },
        )
        class FakeOllama:
            component_id = "ollama"
            api_version = "1.0.0"

            def generate(self, request):
                return LLMResponse(text=f"OLLAMA:{getattr(request, 'prompt', '')}", provider="ollama", model="fake")

    def tearDown(self):
        orchestrator.load_components = self._saved_loader
        os.environ.clear()
        os.environ.update(self._saved_env)
        reset_global_registry()
        orchestrator.reset_runtime_state()

    def test_provider_argument_routes_to_matching_component(self):
        out = orchestrator.call_llm("hello", provider="asicloud")
        self.assertEqual(out, "ASICLOUD:hello")

        out = orchestrator.call_llm("world", provider="ollama")
        self.assertEqual(out, "OLLAMA:world")

    def test_aliases_from_metadata_route_without_hardcoded_provider_switches(self):
        out = orchestrator.call_llm("aliased", provider="codex")
        self.assertEqual(out, "OPENAI:aliased")

    def test_env_provider_overrides_argument(self):
        os.environ["METTACLAW_PROVIDER"] = "asicloud"
        orchestrator.reset_runtime_state()
        out = orchestrator.call_llm("x", provider="openai")
        self.assertEqual(out, "ASICLOUD:x")

    def test_unknown_provider_defaults_to_openai(self):
        out = orchestrator.call_llm("default", provider="not-a-provider")
        self.assertEqual(out, "OPENAI:default")

    def test_forced_component_env_overrides_provider_selection(self):
        os.environ["METTACLAW_LLM_COMPONENT"] = "ollama"
        orchestrator.reset_runtime_state()
        out = orchestrator.call_llm("forced", provider="openai")
        self.assertEqual(out, "OLLAMA:forced")

    def test_capability_schema_metadata_is_registered_with_provider(self):
        entry = get_global_registry().resolve("llm", component_id="openai", api_major=1)
        metadata = dict(getattr(entry.descriptor, "metadata", {}) or {})
        self.assertIn("capability_config", metadata)
        self.assertEqual(metadata["capability_config"].get("implementationId"), "openai")


if __name__ == "__main__":
    unittest.main(verbosity=2)
