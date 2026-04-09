"""LLM provider contract v1."""

from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Protocol, runtime_checkable


@dataclass(frozen=True)
class LLMRequest:
    prompt: str
    model: str = "gpt-5.4"
    max_output_tokens: int = 6000
    reasoning_effort: str = "medium"
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class LLMResponse:
    text: str
    provider: str = ""
    model: str = ""
    finish_reason: str = ""
    raw: Optional[Any] = None


@runtime_checkable
class LLMProviderV1(Protocol):
    component_id: str
    api_version: str

    def generate(self, request: LLMRequest) -> LLMResponse:
        """Generate an LLM response from an input request."""
