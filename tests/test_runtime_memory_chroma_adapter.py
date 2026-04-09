import importlib
import os
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from runtime.registry import reset_global_registry


def _fresh_chroma_adapter_module():
    reset_global_registry()
    sys.modules.pop("memory.chroma_memory_v1", None)
    module = importlib.import_module("memory.chroma_memory_v1")
    if getattr(module, "chromadb", None) is None:
        raise unittest.SkipTest("chromadb is not installed in this test environment")
    return module


class RuntimeMemoryChromaAdapterTests(unittest.TestCase):
    def test_adapter_source_does_not_bridge_to_memory_store_module(self):
        source = (SRC_DIR / "memory" / "chroma_memory_v1.py").read_text(encoding="utf-8")
        self.assertNotIn("import memory_store", source)
        self.assertNotIn("memory_store.", source)

    def test_native_adapter_remember_and_query_round_trip(self):
        module = _fresh_chroma_adapter_module()
        provider_cls = getattr(module, "ChromaMemoryProviderV1")
        provider = provider_cls()

        saved = os.environ.get("METTACLAW_CHROMA_PATH")
        with tempfile.TemporaryDirectory(prefix="runtime-chroma-adapter-") as tmpdir:
            os.environ["METTACLAW_CHROMA_PATH"] = tmpdir
            item_id = provider.remember(
                "Adapter-native memory roundtrip for q-both proof path.",
                "2026-04-09 00:00:00 UTC",
            )
            self.assertTrue(str(item_id or "").strip())
            rendered = provider.query_text("q-both proof path", 5)
            self.assertIn("q-both", rendered.lower())

        if saved is None:
            os.environ.pop("METTACLAW_CHROMA_PATH", None)
        else:
            os.environ["METTACLAW_CHROMA_PATH"] = saved

    def test_extended_memory_contract_methods(self):
        module = _fresh_chroma_adapter_module()
        provider_cls = getattr(module, "ChromaMemoryProviderV1")
        provider = provider_cls()

        saved_history = os.environ.get("METTACLAW_HISTORY_PATH")
        with tempfile.TemporaryDirectory(prefix="runtime-memory-history-") as tmpdir:
            history_path = os.path.join(tmpdir, "history.metta")
            os.environ["METTACLAW_HISTORY_PATH"] = history_path

            appended = provider.appendToHistory('("2026-04-09 00:00:00"\\nseed line\\n)')
            self.assertTrue(appended)
            history = provider.getHistory(2000)
            self.assertIn("seed line", history)

            added = provider.addToHistory("alice: hi", "bot: hello", "", True, "")
            self.assertTrue(added)
            history = provider.getHistory(2000)
            self.assertIn("HUMAN_MESSAGE:", history)

            episodes = provider.episodes("2026-04-09 00:00:00", 2)
            self.assertTrue(isinstance(episodes, str))

        if saved_history is None:
            os.environ.pop("METTACLAW_HISTORY_PATH", None)
        else:
            os.environ["METTACLAW_HISTORY_PATH"] = saved_history


if __name__ == "__main__":
    unittest.main(verbosity=2)
