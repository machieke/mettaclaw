import json
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from defi_usdc_mvp.live_sources import collect_live_payload
from defi_usdc_mvp.pipeline import run_dry_run_from_live_context
from defi_usdc_mvp.schemas import validate_fixture_payload


FIXTURE_DIR = ROOT / "fixtures" / "defi_usdc_mvp"
POLICY_CONFIG = FIXTURE_DIR / "policy_config.json"
LIVE_CONFIG = FIXTURE_DIR / "live_sources_config.example.json"
LIVE_CONTEXT = FIXTURE_DIR / "live_context.json"


class FakeHTTPClient:
    def __init__(self, responses):
        self.responses = dict(responses)
        self.calls = {}

    def get_json(self, url, **kwargs):
        self.calls[url] = int(self.calls.get(url, 0) or 0) + 1
        payload = self.responses.get(url)
        if isinstance(payload, Exception):
            raise payload
        if payload is None:
            raise RuntimeError(f"no fake response for {url}")
        return payload


def _load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


class LivePipelineTests(unittest.TestCase):
    def test_collect_live_payload_produces_fixture_compatible_snapshot(self):
        live_cfg = _load_json(LIVE_CONFIG)
        context = _load_json(LIVE_CONTEXT)

        out = collect_live_payload(
            context=context,
            live_config=live_cfg,
            now_unix_s=1712790000,
        )
        self.assertEqual(out["critical_failures"], [])

        payload = out["payload"]
        errors = validate_fixture_payload(payload)
        self.assertEqual(errors, [])
        predicates = {fact["statement"]["predicate"] for fact in payload["facts"]}
        self.assertIn("apy", predicates)
        self.assertIn("gas_cost_usd_estimate", predicates)
        self.assertIn("slippage_bps_estimate", predicates)
        self.assertIn("protocol_safety_score", predicates)

    def test_critical_failure_triggers_fallback_and_circuit_breaker(self):
        live_cfg = _load_json(LIVE_CONFIG)
        context = _load_json(LIVE_CONTEXT)

        # Use deterministic fake URLs for this unit test.
        for source_name, source_cfg in live_cfg["sources"].items():
            source_cfg["url"] = f"https://fake/{source_name}"
            source_cfg["circuit_breaker_failures"] = 1
            source_cfg["circuit_breaker_cooldown_s"] = 100

        responses = {
            "https://fake/apy_primary": _load_json(FIXTURE_DIR / "live_api" / "apy.json"),
            "https://fake/gas_primary": _load_json(FIXTURE_DIR / "live_api" / "gas.json"),
            "https://fake/quote_primary": _load_json(FIXTURE_DIR / "live_api" / "quote.json"),
            "https://fake/risk_primary": RuntimeError("risk api down"),
            "https://fake/bridge_primary": _load_json(FIXTURE_DIR / "live_api" / "bridge.json"),
        }
        client = FakeHTTPClient(responses)
        runtime_state = {}

        first = collect_live_payload(
            context=context,
            live_config=live_cfg,
            now_unix_s=1712790000,
            http_client=client,
            runtime_state=runtime_state,
        )
        self.assertIn("risk_primary", first["critical_failures"])
        fallback_predicates = [f["statement"]["predicate"] for f in first["payload"]["facts"] if f["source"] == "live-fallback"]
        self.assertIn("protocol_data_stale", fallback_predicates)

        second = collect_live_payload(
            context=context,
            live_config=live_cfg,
            now_unix_s=1712790001,
            http_client=client,
            runtime_state=runtime_state,
        )
        risk_health = [entry for entry in second["health"] if entry["source"] == "risk_primary"][0]
        self.assertTrue(risk_health["circuit_open"])
        self.assertEqual(client.calls["https://fake/risk_primary"], 1)

    def test_live_pipeline_emit_path_from_file_sources(self):
        context = _load_json(LIVE_CONTEXT)
        out = run_dry_run_from_live_context(
            context,
            live_config_path=str(LIVE_CONFIG),
            config_path=str(POLICY_CONFIG),
            now_unix_s=1712790050,
        )
        self.assertTrue(out["trace_valid"])
        self.assertTrue(out["decision"]["allowed"])
        self.assertEqual(out["decision"]["decision_code"], "EMIT_INTENT_APPROVED")
        self.assertEqual(out["live"]["critical_failures"], [])

    def test_live_pipeline_denies_when_critical_source_fails(self):
        live_cfg = _load_json(LIVE_CONFIG)
        context = _load_json(LIVE_CONTEXT)

        for source_name, source_cfg in live_cfg["sources"].items():
            source_cfg["url"] = f"https://fake/{source_name}"

        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as handle:
            handle.write(json.dumps(live_cfg))
            tmp_cfg = Path(handle.name)

        try:
            client = FakeHTTPClient(
                {
                    "https://fake/apy_primary": _load_json(FIXTURE_DIR / "live_api" / "apy.json"),
                    "https://fake/gas_primary": _load_json(FIXTURE_DIR / "live_api" / "gas.json"),
                    "https://fake/quote_primary": _load_json(FIXTURE_DIR / "live_api" / "quote.json"),
                    "https://fake/risk_primary": RuntimeError("risk api down"),
                    "https://fake/bridge_primary": _load_json(FIXTURE_DIR / "live_api" / "bridge.json"),
                }
            )
            out = run_dry_run_from_live_context(
                context,
                live_config_path=str(tmp_cfg),
                config_path=str(POLICY_CONFIG),
                now_unix_s=1712790050,
                http_client=client,
            )
            self.assertFalse(out["decision"]["allowed"])
            self.assertIn("DENY_ADVERSARIAL_DATA_STALE", out["decision"]["reasons"])
            self.assertIn("risk_primary", out["live"]["critical_failures"])
        finally:
            if tmp_cfg.exists():
                tmp_cfg.unlink()


if __name__ == "__main__":
    unittest.main(verbosity=2)
