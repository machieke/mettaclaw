import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from runtime import interfaces
from runtime.loader import load_components
from runtime.registry import get_global_registry, reset_global_registry


class RuntimeLoaderTests(unittest.TestCase):
    def setUp(self):
        reset_global_registry()

    def test_default_components_register_all_interfaces(self):
        loaded, errors = load_components(force_reload=True)
        self.assertTrue(loaded)
        self.assertEqual(errors, {})

        registry = get_global_registry()
        for interface_name in interfaces.ALL_INTERFACES:
            found = registry.resolve(interface_name, api_major=1)
            self.assertEqual(found.descriptor.api_major(), 1)

        skill_provider = registry.resolve("skill").create()
        skills = skill_provider.list_skills()
        self.assertTrue(skills)
        names = {str(getattr(item, "name", "") or "") for item in skills}
        self.assertIn("shell", names)
        self.assertIn("read-file", names)
        self.assertIn("write-file", names)
        self.assertIn("append-file", names)

    def test_missing_module_is_reported_when_not_strict(self):
        loaded, errors = load_components(modules=("runtime.adapters.does_not_exist",), strict=False)
        self.assertEqual(loaded, [])
        self.assertIn("runtime.adapters.does_not_exist", errors)

    def test_missing_module_raises_when_strict(self):
        with self.assertRaises(ModuleNotFoundError):
            load_components(modules=("runtime.adapters.does_not_exist",), strict=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
