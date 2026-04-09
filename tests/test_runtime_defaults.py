import os
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import runtime
from runtime.registry import reset_global_registry


class RuntimeDefaultSelectionTests(unittest.TestCase):
    def setUp(self):
        self._saved_env = dict(os.environ)
        os.environ.pop("METTACLAW_COMMCHANNEL_COMPONENT", None)
        os.environ.pop("METTACLAW_LLM_COMPONENT", None)
        reset_global_registry()

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._saved_env)
        reset_global_registry()

    def test_get_default_commchannel_uses_registry_priority(self):
        self.assertEqual(runtime.getDefault("commchannel"), "irc")
        self.assertEqual(runtime.get_default("commchannel"), "irc")

    def test_get_default_returns_env_override(self):
        os.environ["METTACLAW_COMMCHANNEL_COMPONENT"] = "mattermost"
        self.assertEqual(runtime.getDefault("commchannel"), "mattermost")

    def test_set_default_sets_and_clears_override(self):
        self.assertEqual(runtime.setDefault("commchannel", "mattermost"), "mattermost")
        self.assertEqual(os.getenv("METTACLAW_COMMCHANNEL_COMPONENT"), "mattermost")
        self.assertEqual(runtime.getDefault("commchannel"), "mattermost")

        resolved = runtime.setDefault("commchannel", "")
        self.assertEqual(resolved, "irc")
        self.assertIsNone(os.getenv("METTACLAW_COMMCHANNEL_COMPONENT"))

    def test_set_default_rejects_unknown_component(self):
        with self.assertRaises(ValueError):
            runtime.setDefault("commchannel", "does-not-exist")

    def test_invalid_interface_raises(self):
        with self.assertRaises(ValueError):
            runtime.getDefault("not-an-interface")
        with self.assertRaises(ValueError):
            runtime.setDefault("not-an-interface", "anything")


if __name__ == "__main__":
    unittest.main(verbosity=2)
