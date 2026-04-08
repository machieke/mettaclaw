"""Authentication provider contract v1."""

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class AuthNResult:
    accepted_payload: str
    actor: str = ""
    channel: str = ""
    consumed: bool = False
    authenticated: bool = False


@runtime_checkable
class AuthNProviderV1(Protocol):
    component_id: str
    api_version: str

    def bootstrap(self):
        """Initialize provider state before message processing."""

    def authenticate(self, raw_msg: str, source_channel: str) -> AuthNResult:
        """Filter/authenticate inbound payload."""
