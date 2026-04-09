"""Skill contract v1."""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Protocol, Sequence, runtime_checkable


@dataclass(frozen=True)
class SkillArgument:
    name: str
    required: bool = True
    description: str = ""


@dataclass(frozen=True)
class SkillDescriptor:
    name: str
    description: str
    required_capability: str
    args: List[SkillArgument] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class SkillCall:
    name: str
    args: Sequence[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class SkillResult:
    output: str
    ok: bool = True
    metadata: Dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class SkillProviderV1(Protocol):
    component_id: str
    api_version: str

    def list_skills(self) -> List[SkillDescriptor]:
        """Return declared skills for prompt generation and policy mapping."""

    def invoke(self, call: SkillCall, context: Dict[str, Any]) -> SkillResult:
        """Execute a skill invocation."""
