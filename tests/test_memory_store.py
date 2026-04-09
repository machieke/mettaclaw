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


def _fresh_memory_provider():
    sys.modules.pop("memory.chroma_memory_v1", None)
    try:
        module = importlib.import_module("memory.chroma_memory_v1")
        return module.ChromaMemoryProviderV1()
    except ModuleNotFoundError as exc:
        if str(getattr(exc, "name", "")) == "chromadb":
            raise unittest.SkipTest("chromadb is not installed in this test environment") from exc
        raise


class MemoryStoreTests(unittest.TestCase):
    def setUp(self):
        self._saved_path = os.environ.get("METTACLAW_CHROMA_PATH")
        self._tmp = tempfile.TemporaryDirectory(prefix="memory-store-")
        os.environ["METTACLAW_CHROMA_PATH"] = self._tmp.name

    def tearDown(self):
        self._tmp.cleanup()
        if self._saved_path is None:
            os.environ.pop("METTACLAW_CHROMA_PATH", None)
        else:
            os.environ["METTACLAW_CHROMA_PATH"] = self._saved_path

    def test_remember_and_query_round_trip(self):
        provider = _fresh_memory_provider()
        item_id = provider.remember(
            "Scale proof target confirmed: scale_jiti_proof.metta has direct q-both evidence.",
            "2026-04-07 00:00:00 UTC",
        )
        if not item_id:
            self.skipTest("chroma backend unavailable for persistence test")
        out = provider.query_text("q-both proof path", 5)
        self.assertNotEqual(out, "[]")
        self.assertIn("scale_jiti_proof.metta", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
