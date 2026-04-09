"""Shared normalization helpers for LLM v1 adapters."""

import re

from capability_types.llm_v1 import LLMRequest, LLMResponse


_ATOM_WRAPPER_RE = re.compile(r"^(?:Atom|Symbol)\((.+)\)$", re.IGNORECASE)


def ensure_request(request):
    if isinstance(request, LLMRequest):
        return request
    return LLMRequest(prompt=str(getattr(request, "prompt", "") or ""))


def _strip_outer_quotes(value):
    raw = str(value or "").strip()
    for _ in range(2):
        if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in {"'", '"'}:
            raw = raw[1:-1].strip()
    wrapped = _ATOM_WRAPPER_RE.match(raw)
    if wrapped:
        raw = wrapped.group(1).strip()
        if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in {"'", '"'}:
            raw = raw[1:-1].strip()
    return raw


def normalize_reasoning_effort(effort):
    value = str(effort or "").strip().lower()
    if value not in {"low", "medium", "high", "xhigh"}:
        return "medium"
    return value


def normalize_model_name(model_name, default_model):
    model = _strip_outer_quotes(model_name)
    if not model:
        return str(default_model or "")
    if model.lower() in {"llm", "model", "empty"}:
        return str(default_model or "")
    if re.match(r"^[A-Za-z0-9][A-Za-z0-9._:-]*$", model):
        return model
    return str(default_model or "")


def parse_max_tokens(value, default=6000):
    try:
        parsed = int(str(value or "").strip())
        if parsed > 0:
            return parsed
    except Exception:
        pass
    return int(default)


def fallback_response(provider_name, model_name):
    return LLMResponse(
        text='((send "LLM backend unavailable. Check provider and credentials."))',
        provider=str(provider_name or ""),
        model=str(model_name or ""),
        finish_reason="error",
        raw=None,
    )
