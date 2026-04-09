import importlib
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from runtime.loader import discover_llm_component_modules, load_components
from runtime.registry import get_global_registry, reset_global_registry


class RuntimeLoaderDynamicLLMDiscoveryTests(unittest.TestCase):
    def setUp(self):
        reset_global_registry()
        self.module_stem = "zz_temp_provider_llmv1"
        self.module_name = f"llm.{self.module_stem}"
        self.module_path = SRC_DIR / "llm" / f"{self.module_stem}.py"
        self.module_path.write_text(
            "\n".join(
                [
                    '"""Temporary test provider for dynamic loader discovery."""',
                    "",
                    "from capability_types.llm_v1 import LLMResponse",
                    "from runtime.registry import register_component",
                    "",
                    "@register_component(",
                    '    interface="llm",',
                    '    component_id="temp-provider",',
                    '    api_version="1.0.0",',
                    '    metadata={"priority": 999, "capability_config": {"implementationId": "temp-provider"}},',
                    ")",
                    "class TempProviderLLMV1:",
                    '    component_id = "temp-provider"',
                    '    api_version = "1.0.0"',
                    "",
                    "    def generate(self, request):",
                    '        return LLMResponse(text="TEMP", provider="temp-provider", model="temp")',
                    "",
                ]
            ),
            encoding="utf-8",
        )
        importlib.invalidate_caches()
        sys.modules.pop(self.module_name, None)

    def tearDown(self):
        sys.modules.pop(self.module_name, None)
        if self.module_path.exists():
            self.module_path.unlink()
        pycache_dir = self.module_path.parent / "__pycache__"
        if pycache_dir.exists():
            for pyc in pycache_dir.glob(f"{self.module_stem}*.pyc"):
                pyc.unlink()
        importlib.invalidate_caches()
        reset_global_registry()

    def test_loader_discovers_and_registers_new_llm_module_by_filename_pattern(self):
        discovered = discover_llm_component_modules()
        self.assertIn(self.module_name, discovered)

        loaded, errors = load_components(force_reload=True)
        self.assertIn(self.module_name, loaded)
        self.assertNotIn(self.module_name, errors)

        entry = get_global_registry().resolve("llm", component_id="temp-provider", api_major=1)
        self.assertEqual(entry.descriptor.component_id, "temp-provider")
        self.assertIn("capability_config", dict(entry.descriptor.metadata or {}))


if __name__ == "__main__":
    unittest.main(verbosity=2)

