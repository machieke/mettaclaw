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
from runtime.registry import register_component, reset_global_registry


class RuntimeOrchestratorSearchTests(unittest.TestCase):
    def setUp(self):
        self._saved_env = dict(os.environ)
        os.environ["METTACLAW_RUNTIME_MODE"] = "registry"

        reset_global_registry()
        orchestrator.reset_runtime_state()

        @register_component(
            interface="search",
            component_id="fake-search",
            api_version="1.0.0",
            metadata={"priority": 100},
        )
        class FakeSearch:
            component_id = "fake-search"
            api_version = "1.0.0"

            def search(self, query, max_results=10):
                return f"SEARCH:{query}:{max_results}"

        @register_component(
            interface="search",
            component_id="alt-search",
            api_version="1.0.0",
            metadata={"priority": 50},
        )
        class AltSearch:
            component_id = "alt-search"
            api_version = "1.0.0"

            def search(self, query, max_results=10):
                return f"ALT:{query}:{max_results}"

        os.environ["METTACLAW_SEARCH_COMPONENT"] = "fake-search"

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._saved_env)
        reset_global_registry()
        orchestrator.reset_runtime_state()

    def test_search_routes_to_registered_search_component(self):
        output = orchestrator.search("omega", max_results=7)
        self.assertEqual(output, "SEARCH:omega:7")

    def test_search_accepts_explicit_component_id(self):
        output = orchestrator.search("omega", max_results=3, component_id="alt-search")
        self.assertEqual(output, "ALT:omega:3")

    def test_dispatch_search_entrypoint_routes_to_selected_component(self):
        output = runtime.dispatch_search("alt-search", "omega", max_results=2)
        self.assertEqual(output, "ALT:omega:2")


if __name__ == "__main__":
    unittest.main(verbosity=2)
