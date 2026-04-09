import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from runtime import interfaces
from runtime.loader import load_components
from runtime.registry import ComponentNotFoundError, get_global_registry, reset_global_registry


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

        irc = registry.resolve("commchannel", component_id="irc", api_major=1)
        mattermost = registry.resolve("commchannel", component_id="mattermost", api_major=1)
        self.assertEqual(irc.descriptor.component_id, "irc")
        self.assertEqual(mattermost.descriptor.component_id, "mattermost")
        with self.assertRaises(ComponentNotFoundError):
            registry.resolve("commchannel", component_id="runtime-dispatcher", api_major=1)
        search = registry.resolve("search", component_id="duckduckgo", api_major=1)
        self.assertEqual(search.descriptor.component_id, "duckduckgo")

        skill_entries = registry.list_components(interface_name="skill", api_major=1)
        self.assertTrue(skill_entries)
        component_ids = {
            str(getattr(entry.descriptor, "component_id", "") or "").strip().lower() for entry in skill_entries
        }
        self.assertIn("messaging", component_ids)
        self.assertIn("searching", component_ids)
        self.assertIn("memory", component_ids)
        self.assertIn("execution", component_ids)
        self.assertIn("filesystem", component_ids)
        self.assertIn("expression", component_ids)

        names = set()
        for entry in skill_entries:
            provider = entry.create()
            listed = provider.list_skills()
            self.assertTrue(isinstance(listed, (list, tuple)))
            for item in listed:
                name = str(getattr(item, "name", "") or "").strip()
                if name:
                    names.add(name)
        self.assertIn("send", names)
        self.assertIn("search", names)
        self.assertIn("remember", names)
        self.assertIn("query", names)
        self.assertIn("episodes", names)
        self.assertIn("pin", names)
        self.assertIn("shell", names)
        self.assertIn("read-file", names)
        self.assertIn("write-file", names)
        self.assertIn("append-file", names)
        self.assertIn("metta", names)
        self.assertNotIn("policy-show", names)

    def test_missing_module_is_reported_when_not_strict(self):
        loaded, errors = load_components(modules=("does_not_exist",), strict=False)
        self.assertEqual(loaded, [])
        self.assertIn("does_not_exist", errors)

    def test_missing_module_raises_when_strict(self):
        with self.assertRaises(ModuleNotFoundError):
            load_components(modules=("does_not_exist",), strict=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
