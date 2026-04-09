import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from runtime.registry import reset_global_registry


class RuntimeCommChannelAdapterBindingsTests(unittest.TestCase):
    def setUp(self):
        reset_global_registry()

    def test_adapter_sources_embed_implementation_and_do_not_delegate_to_runtime_dispatch(self):
        irc_source = (
            SRC_DIR / "commchannel" / "irc_commchannel_v1.py"
        ).read_text(encoding="utf-8")
        mattermost_source = (
            SRC_DIR / "commchannel" / "mattermost_commchannel_v1.py"
        ).read_text(encoding="utf-8")

        self.assertNotIn("import irc", irc_source)
        self.assertNotIn("import mattermost", mattermost_source)
        self.assertNotIn("from ._common import", irc_source)
        self.assertNotIn("from ._common import", mattermost_source)
        self.assertNotIn("capabilities_runtime", irc_source)
        self.assertNotIn("capabilities_runtime", mattermost_source)

    def test_adapters_expose_contract_methods_without_runtime_dispatcher_dependency(self):
        from commchannel.irc_commchannel_v1 import IRCCommChannelV1
        from commchannel.mattermost_commchannel_v1 import MattermostCommChannelV1

        irc_adapter = IRCCommChannelV1()
        mattermost_adapter = MattermostCommChannelV1()

        self.assertTrue(hasattr(irc_adapter, "start"))
        self.assertTrue(hasattr(irc_adapter, "stop"))
        self.assertTrue(hasattr(irc_adapter, "poll"))
        self.assertTrue(hasattr(irc_adapter, "send"))
        self.assertTrue(hasattr(mattermost_adapter, "start"))
        self.assertTrue(hasattr(mattermost_adapter, "stop"))
        self.assertTrue(hasattr(mattermost_adapter, "poll"))
        self.assertTrue(hasattr(mattermost_adapter, "send"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
