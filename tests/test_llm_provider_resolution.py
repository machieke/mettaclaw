import importlib
import os
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


def _fresh_helper():
    return importlib.import_module("runtime")


class LLMProviderResolutionTests(unittest.TestCase):
    def setUp(self):
        self._saved_provider = os.environ.get("METTACLAW_PROVIDER")

    def tearDown(self):
        if self._saved_provider is None:
            os.environ.pop("METTACLAW_PROVIDER", None)
        else:
            os.environ["METTACLAW_PROVIDER"] = self._saved_provider

    def test_env_provider_wins_over_meetta_arg(self):
        os.environ["METTACLAW_PROVIDER"] = "codex"
        helper = _fresh_helper()
        self.assertEqual(helper._resolve_provider("OpenAI"), "openai")

    def test_falls_back_to_arg_provider_when_env_missing(self):
        os.environ.pop("METTACLAW_PROVIDER", None)
        helper = _fresh_helper()
        self.assertEqual(helper._resolve_provider('"ASICloud"'), "asicloud")

    def test_unknown_provider_defaults_to_openai(self):
        os.environ.pop("METTACLAW_PROVIDER", None)
        helper = _fresh_helper()
        self.assertEqual(helper._resolve_provider("not-a-provider"), "openai")

    def test_provider_normalization_handles_wrapped_atoms(self):
        helper = _fresh_helper()
        self.assertEqual(helper._normalize_provider("'codex'"), "openai")
        self.assertEqual(helper._normalize_provider('Atom("OpenAI")'), "openai")

    def test_model_normalization_handles_wrapped_llm_atom(self):
        helper = _fresh_helper()
        self.assertEqual(helper._normalize_model_name("['LLM']"), "gpt-5.4")
        self.assertEqual(helper._normalize_model_name('"gpt-5.4"'), "gpt-5.4")


if __name__ == "__main__":
    unittest.main(verbosity=2)
