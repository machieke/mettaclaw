"""Communication channel contract v1."""

from typing import List, Protocol, runtime_checkable


@runtime_checkable
class CommChannelV1(Protocol):
    component_id: str
    api_version: str

    def start(self):
        """Start channel resources and background workers."""

    def stop(self):
        """Stop channel resources and background workers."""

    def poll(self) -> List[str]:
        """Read pending inbound payloads."""

    def send(self, text: str) -> bool:
        """Send a payload to the active destination."""
