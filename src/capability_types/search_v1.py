"""Search provider contract v1."""

from typing import Protocol, runtime_checkable


@runtime_checkable
class SearchProviderV1(Protocol):
    component_id: str
    api_version: str

    def search(self, query: str, max_results: int = 10) -> str:
        """Return formatted search results for query."""
