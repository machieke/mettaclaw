import json
import os
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from defi_usdc_mvp.adapters.http_client import HTTPClient
from defi_usdc_mvp.live_sources import load_live_sources_config


def _write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload), encoding="utf-8")


class LiveConfigLoadingTests(unittest.TestCase):
    def test_file_url_resolves_from_config_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data_path = root / "apy.json"
            _write_json(data_path, {"ok": True})

            cfg_path = root / "live_sources.json"
            _write_json(
                cfg_path,
                {
                    "sources": {
                        "apy_primary": {
                            "adapter": "apy",
                            "enabled": True,
                            "url": "file://apy.json",
                        }
                    }
                },
            )

            loaded = load_live_sources_config(str(cfg_path))
            self.assertEqual(
                loaded["sources"]["apy_primary"]["url"],
                f"file://{data_path.resolve()}",
            )

    def test_file_url_resolves_repo_relative_path(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as handle:
            cfg_path = Path(handle.name)
            handle.write(
                json.dumps(
                    {
                        "sources": {
                            "apy_primary": {
                                "adapter": "apy",
                                "enabled": True,
                                "url": "file://fixtures/defi_usdc_mvp/live_api/apy.json",
                            }
                        }
                    }
                )
            )
        try:
            loaded = load_live_sources_config(str(cfg_path))
            expected = ROOT / "fixtures" / "defi_usdc_mvp" / "live_api" / "apy.json"
            self.assertEqual(
                loaded["sources"]["apy_primary"]["url"],
                f"file://{expected.resolve()}",
            )
        finally:
            if cfg_path.exists():
                cfg_path.unlink()

    def test_env_expansion_in_url_and_headers(self):
        previous = os.environ.get("LIVE_API_TOKEN")
        os.environ["LIVE_API_TOKEN"] = "test-secret"
        try:
            with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as handle:
                cfg_path = Path(handle.name)
                handle.write(
                    json.dumps(
                        {
                            "sources": {
                                "quote_primary": {
                                    "adapter": "quote",
                                    "enabled": True,
                                    "url": "https://example.invalid/quote?token=${LIVE_API_TOKEN}",
                                    "headers": {
                                        "Authorization": "env:LIVE_API_TOKEN",
                                        "X-Token": "${LIVE_API_TOKEN}",
                                    },
                                }
                            }
                        }
                    )
                )
            try:
                loaded = load_live_sources_config(str(cfg_path))
                source = loaded["sources"]["quote_primary"]
                self.assertEqual(
                    source["url"],
                    "https://example.invalid/quote?token=test-secret",
                )
                self.assertEqual(source["headers"]["Authorization"], "test-secret")
                self.assertEqual(source["headers"]["X-Token"], "test-secret")
            finally:
                if cfg_path.exists():
                    cfg_path.unlink()
        finally:
            if previous is None:
                os.environ.pop("LIVE_API_TOKEN", None)
            else:
                os.environ["LIVE_API_TOKEN"] = previous

    def test_missing_env_var_fails_config_load(self):
        os.environ.pop("MISSING_DEFI_KEY", None)
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as handle:
            cfg_path = Path(handle.name)
            handle.write(
                json.dumps(
                    {
                        "sources": {
                            "risk_primary": {
                                "adapter": "risk",
                                "enabled": True,
                                "url": "https://example.invalid/risk?api_key=${MISSING_DEFI_KEY}",
                            }
                        }
                    }
                )
            )
        try:
            with self.assertRaises(ValueError) as err:
                load_live_sources_config(str(cfg_path))
            self.assertIn("MISSING_DEFI_KEY", str(err.exception))
        finally:
            if cfg_path.exists():
                cfg_path.unlink()

    def test_http_client_redacts_query_string_in_errors(self):
        safe = HTTPClient._safe_url_for_error("https://example.invalid/path?token=secret#frag")
        self.assertEqual(safe, "https://example.invalid/path")

        data_safe = HTTPClient._safe_url_for_error("data:application/json,%7B%22k%22%3A%22v%22%7D")
        self.assertEqual(data_safe, "data:application/json,<redacted>")


if __name__ == "__main__":
    unittest.main(verbosity=2)
