"""ASICloud/MiniMax implementation for LLM v1 contract."""

import os
import sys

from capability_types.llm_v1 import LLMResponse
from runtime.registry import register_component

from ._common import ensure_request, fallback_response, normalize_model_name

_ASICLOUD_CAPABILITY_CONFIG = {
    "capabilityType": "llm",
    "implementationId": "asicloud",
    "latestConfigSchemaVersion": "1.0.0",
    "defaultConfig": {
        "apiKey": "",
        "model": "minimax-m2.5",
        "baseUrl": "https://api.minimax.io",
        "timeoutMs": 30000,
    },
    "schema": {
        "1.0.0": {
            "title": "ASICloud LLM config",
            "fields": [
                {"name": "apiKey", "type": "string", "required": True, "secret": True},
                {"name": "model", "type": "string", "required": True},
                {"name": "baseUrl", "type": "string", "required": False},
                {"name": "timeoutMs", "type": "number", "required": False, "min": 1000, "max": 120000},
            ],
        }
    },
    "adjacentMigrations": [],
}


@register_component(
    interface="llm",
    component_id="asicloud",
    api_version="1.0.0",
    description="ASICloud MiniMax adapter for v1 LLM contract",
    metadata={
        "priority": 55,
        "provider_aliases": ["asicloud", "asi", "minimax"],
        "capability_config": _ASICLOUD_CAPABILITY_CONFIG,
    },
)
class ASICLoudLLMV1:
    component_id = "asicloud"
    api_version = "1.0.0"

    def _load_module(self):
        try:
            import lib_llm_asicloud
        except Exception:
            here = os.path.dirname(__file__)
            repo_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(here))))
            if repo_root and repo_root not in sys.path:
                sys.path.append(repo_root)
            import lib_llm_asicloud
        return lib_llm_asicloud

    def generate(self, request):
        req = ensure_request(request)
        prompt = str(req.prompt or "")
        model = normalize_model_name(req.model, default_model="minimax/minimax-m2.5")
        try:
            asicloud = self._load_module()
            text = str(asicloud.useMiniMax(prompt) or "")
            return LLMResponse(
                text=text,
                provider="asicloud",
                model=model,
                finish_reason="",
                raw=None,
            )
        except Exception:
            return fallback_response("asicloud", model)
