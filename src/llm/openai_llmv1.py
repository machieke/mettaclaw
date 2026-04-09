"""OpenAI implementation for LLM v1 contract."""

import os

from capability_types.llm_v1 import LLMResponse
from runtime.registry import register_component

from ._common import (
    ensure_request,
    fallback_response,
    normalize_model_name,
    normalize_reasoning_effort,
    parse_max_tokens,
)

_OPENAI_CAPABILITY_CONFIG = {
    "capabilityType": "llm",
    "implementationId": "openai",
    "latestConfigSchemaVersion": "1.2.0",
    "defaultConfig": {
        "apiKey": "",
        "model": "gpt-4.1-mini",
        "temperature": 0.7,
        "timeoutMs": 30000,
        "baseUrl": "https://api.openai.com/v1",
        "maxTokens": 2048,
    },
    "schema": {
        "1.2.0": {
            "title": "OpenAI LLM config",
            "fields": [
                {"name": "apiKey", "type": "string", "required": True, "secret": True},
                {"name": "model", "type": "string", "required": True},
                {"name": "temperature", "type": "number", "required": False, "min": 0, "max": 2},
                {"name": "timeoutMs", "type": "number", "required": False, "min": 1000, "max": 120000},
                {"name": "baseUrl", "type": "string", "required": False},
                {"name": "maxTokens", "type": "number", "required": False, "min": 1, "max": 32768},
            ],
        }
    },
    "adjacentMigrations": [
        {"from": "1.0.0", "to": "1.1.0", "ops": [{"op": "set-if-missing", "key": "timeoutMs", "value": 30000}]},
        {
            "from": "1.1.0",
            "to": "1.2.0",
            "ops": [
                {"op": "set-if-missing", "key": "baseUrl", "value": "https://api.openai.com/v1"},
                {"op": "set-if-missing", "key": "maxTokens", "value": 2048},
            ],
        },
    ],
}


@register_component(
    interface="llm",
    component_id="openai",
    api_version="1.0.0",
    description="OpenAI Responses API adapter for v1 LLM contract",
    metadata={
        "priority": 60,
        "provider_aliases": ["openai", "codex", "gpt"],
        "capability_config": _OPENAI_CAPABILITY_CONFIG,
    },
)
class OpenAILLMV1:
    component_id = "openai"
    api_version = "1.0.0"

    def generate(self, request):
        req = ensure_request(request)
        model = normalize_model_name(req.model, default_model="gpt-5.4")
        effort = normalize_reasoning_effort(req.reasoning_effort)
        prompt = str(req.prompt or "")
        max_tokens = parse_max_tokens(req.max_output_tokens, default=6000)

        try:
            import openai

            base_url = str(os.getenv("OPENAI_BASE_URL", "") or "").strip()
            kwargs = {"api_key": str(os.getenv("OPENAI_API_KEY", "") or "")}
            if base_url:
                kwargs["base_url"] = base_url
            client = openai.OpenAI(**kwargs)
            response = client.responses.create(
                model=model,
                input=prompt,
                max_output_tokens=max_tokens,
                reasoning={"effort": effort},
            )
            return LLMResponse(
                text=str(getattr(response, "output_text", "") or ""),
                provider="openai",
                model=model,
                finish_reason="",
                raw=response,
            )
        except Exception:
            return fallback_response("openai", model)
