"""Ollama implementation for LLM v1 contract."""

import json
import os
import urllib.request

from capability_types.llm_v1 import LLMResponse
from runtime.registry import register_component

from ._common import ensure_request, fallback_response, normalize_model_name, parse_max_tokens

_OLLAMA_CAPABILITY_CONFIG = {
    "capabilityType": "llm",
    "implementationId": "ollama",
    "latestConfigSchemaVersion": "1.1.0",
    "defaultConfig": {
        "baseUrl": "http://localhost:11434",
        "model": "llama3.1",
        "timeoutMs": 30000,
        "keepAlive": "5m",
        "contextWindow": 4096,
    },
    "schema": {
        "1.1.0": {
            "title": "Ollama LLM config",
            "fields": [
                {"name": "baseUrl", "type": "string", "required": True},
                {"name": "model", "type": "string", "required": True},
                {"name": "timeoutMs", "type": "number", "required": False, "min": 1000, "max": 120000},
                {"name": "keepAlive", "type": "string", "required": False},
                {"name": "contextWindow", "type": "number", "required": False, "min": 128, "max": 32768},
            ],
        }
    },
    "adjacentMigrations": [
        {
            "from": "1.0.0",
            "to": "1.1.0",
            "ops": [
                {"op": "set-if-missing", "key": "keepAlive", "value": "5m"},
                {"op": "set-if-missing", "key": "contextWindow", "value": 4096},
            ],
        }
    ],
}


@register_component(
    interface="llm",
    component_id="ollama",
    api_version="1.0.0",
    description="Ollama API adapter for v1 LLM contract",
    metadata={
        "priority": 50,
        "provider_aliases": ["ollama", "llama", "local"],
        "capability_config": _OLLAMA_CAPABILITY_CONFIG,
    },
)
class OllamaLLMV1:
    component_id = "ollama"
    api_version = "1.0.0"

    def generate(self, request):
        req = ensure_request(request)
        prompt = str(req.prompt or "")
        max_tokens = parse_max_tokens(req.max_output_tokens, default=6000)
        model = normalize_model_name(req.model, default_model="llama3.1")
        if str(model).strip().lower().startswith("gpt-"):
            model = "llama3.1"
        base_url = str(os.getenv("OLLAMA_BASE_URL", "http://localhost:11434") or "").strip().rstrip("/")
        if not base_url:
            base_url = "http://localhost:11434"
        try:
            timeout = float(str(os.getenv("OLLAMA_TIMEOUT_SEC", "60")).strip())
        except Exception:
            timeout = 60.0
        if timeout <= 0:
            timeout = 60.0

        payload = {
            "model": model,
            "prompt": prompt,
            "stream": False,
        }
        if max_tokens > 0:
            payload["options"] = {"num_predict": int(max_tokens)}

        try:
            endpoint = f"{base_url}/api/generate"
            request_data = json.dumps(payload).encode("utf-8")
            http_request = urllib.request.Request(
                endpoint,
                data=request_data,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(http_request, timeout=timeout) as http_response:
                body = http_response.read().decode("utf-8", errors="replace")
            parsed = json.loads(body or "{}")
            text = str(parsed.get("response", "") or "")
            finish_reason = str(parsed.get("done_reason", "") or "")
            return LLMResponse(
                text=text,
                provider="ollama",
                model=model,
                finish_reason=finish_reason,
                raw=parsed,
            )
        except Exception:
            return fallback_response("ollama", model)
