"""LLM adapter using direct provider dispatch with v1 request/response contracts."""

import os
import re
import sys

from runtime.contracts.llm_v1 import LLMRequest, LLMResponse
from runtime.registry import register_component


@register_component(
    interface="llm",
    component_id="helper-default",
    api_version="1.0.0",
    description="Direct provider adapter for v1 LLM contract",
    metadata={"priority": 5},
)
class HelperLLMProviderV1:
    component_id = "helper-default"
    api_version = "1.0.0"

    def _normalize_provider(self, value):
        raw = str(value or "").strip()
        for _ in range(2):
            if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in {"'", '"'}:
                raw = raw[1:-1].strip()
        lowered = raw.lower()
        if not lowered:
            return ""
        if lowered in {"codex", "openai", "gpt"}:
            return "openai"
        if lowered in {"asicloud", "asi", "minimax"}:
            return "asicloud"
        if "codex" in lowered or "openai" in lowered:
            return "openai"
        if re.search(r"\basi(cloud)?\b|\bminimax\b", lowered):
            return "asicloud"
        return ""

    def _resolve_provider(self, provider_hint):
        env_provider = self._normalize_provider(os.getenv("METTACLAW_PROVIDER", ""))
        if env_provider:
            return env_provider
        hinted = self._normalize_provider(provider_hint)
        if hinted:
            return hinted
        return "openai"

    def _normalize_reasoning_effort(self, effort):
        value = str(effort or "").strip().lower()
        if value not in {"low", "medium", "high", "xhigh"}:
            return "medium"
        return value

    def _normalize_model_name(self, model_name):
        model = str(model_name or "").strip()
        if not model:
            return "gpt-5.4"
        if model.lower() in {"llm", "model", "empty"}:
            return "gpt-5.4"
        if re.match(r"^[A-Za-z0-9][A-Za-z0-9._:-]*$", model):
            return model
        return "gpt-5.4"

    def _parse_max_tokens(self, value, default=6000):
        try:
            parsed = int(str(value or "").strip())
            if parsed > 0:
                return parsed
        except Exception:
            pass
        return int(default)

    def generate(self, request):
        if not isinstance(request, LLMRequest):
            request = LLMRequest(prompt=str(getattr(request, "prompt", "") or ""))

        metadata = dict(request.metadata or {})
        provider_hint = str(metadata.get("provider", "") or "")
        provider_name = self._resolve_provider(provider_hint)
        model = self._normalize_model_name(request.model)
        effort = self._normalize_reasoning_effort(request.reasoning_effort)
        prompt = str(request.prompt or "")
        max_tokens = self._parse_max_tokens(request.max_output_tokens, default=6000)

        try:
            if provider_name == "asicloud":
                try:
                    import lib_llm_asicloud
                except Exception:
                    here = os.path.dirname(__file__)
                    repo_root = os.path.dirname(os.path.dirname(os.path.dirname(here)))
                    if repo_root and repo_root not in sys.path:
                        sys.path.append(repo_root)
                    import lib_llm_asicloud

                text = str(lib_llm_asicloud.useMiniMax(prompt) or "")
                return LLMResponse(
                    text=text,
                    provider="asicloud",
                    model="minimax/minimax-m2.5",
                    finish_reason="",
                    raw=None,
                )

            import openai

            client = openai.OpenAI(api_key=str(os.getenv("OPENAI_API_KEY", "") or ""))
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
            return LLMResponse(
                text='((send "LLM backend unavailable. Check provider and credentials."))',
                provider=provider_name,
                model=model,
                finish_reason="error",
                raw=None,
            )
