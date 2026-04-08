"""Authorization provider contract v1."""

from dataclasses import dataclass
from typing import Protocol, Tuple, runtime_checkable


@dataclass(frozen=True)
class AuthZDecision:
    capability: str
    allowed: bool
    role: str
    reason: str


@runtime_checkable
class AuthZProviderV1(Protocol):
    component_id: str
    api_version: str

    def decide(self, capability: str, actor: str = "", channel: str = "", target: str = "") -> AuthZDecision:
        """Decide whether actor can use capability in channel context."""

    def describe_policy(self, actor: str = "", channel: str = "") -> str:
        """Render effective policy summary for actor/channel context."""

    def mutate(
        self,
        actor: str,
        channel: str,
        action: str,
        role: str = "",
        capability: str = "",
        user: str = "",
    ) -> Tuple[bool, str]:
        """Mutate dynamic authorization state."""
