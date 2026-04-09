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

    def getHistory(self, max_chars: int = 30000) -> str:
        """Return compact history text."""

    def addToHistory(
        self,
        lastmessage: str,
        response: str,
        sexpr: str = "",
        msgnew: bool = False,
        error_feedback: str = "",
    ) -> bool:
        """Append a formatted interaction to history."""

    def appendToHistory(self, addition: str) -> bool:
        """Append raw text to history."""

    def remember(self, content: str, time_text: str = "") -> str:
        """Persist a memory item and return an item identifier."""

    def query(self, query_text: str, k: int = 20) -> str:
        """Query memory and return compact rendering."""

    def episodes(self, needle_time_str: str, k: int = 20) -> str:
        """Return context lines around a timestamp in history."""

    def query_rows(self, query_text: str, k: int) -> List[MemoryQueryHit]:
        """Return structured query rows."""

    def query_text(self, query_text: str, k: int) -> str:
        """Return compact text rendering of query rows."""
