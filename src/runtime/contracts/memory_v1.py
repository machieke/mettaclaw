"""Memory provider contract v1."""

from dataclasses import dataclass
from typing import List, Protocol, runtime_checkable


@dataclass(frozen=True)
class MemoryQueryHit:
    time_text: str
    document: str
    distance: float = 0.0


@runtime_checkable
class MemoryProviderV1(Protocol):
    component_id: str
    api_version: str

    def remember(self, content: str, time_text: str = "") -> str:
        """Persist a memory item and return an item identifier."""

    def query_rows(self, query_text: str, k: int) -> List[MemoryQueryHit]:
        """Return structured query rows."""

    def query_text(self, query_text: str, k: int) -> str:
        """Return compact text rendering of query rows."""
