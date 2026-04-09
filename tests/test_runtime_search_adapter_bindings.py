import os
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


class RuntimeSearchAdapterBindingsTests(unittest.TestCase):
    def test_adapter_source_embeds_search_implementation_without_websearch_bridge(self):
        source = (
            SRC_DIR / "search" / "duckduckgo_search_v1.py"
        ).read_text(encoding="utf-8")
        self.assertNotIn("import websearch", source)
        self.assertNotIn("from channels", source)

    def test_adapter_formats_search_rows(self):
        from search.duckduckgo_search_v1 import DuckDuckGoSearchProviderV1

        provider = DuckDuckGoSearchProviderV1()
        provider._search_rows = lambda query, max_results=10: [
            {"title": "Title A", "snippet": "Snippet A"},
            {"title": "Title B", "snippet": "Snippet B"},
        ]

        output = provider.search("omega", max_results=2)
        self.assertIn("TITLE: Title A", output)
        self.assertIn("SNIPPET: Snippet B", output)
        self.assertTrue(output.startswith("("))
        self.assertTrue(output.endswith(")"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
