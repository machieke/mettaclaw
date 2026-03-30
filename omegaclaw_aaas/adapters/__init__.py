from typing import Dict, Optional

from .base import VenueAdapter


class AdapterRegistry:
    def __init__(self):
        self._adapters: Dict[str, VenueAdapter] = {}

    def register(self, adapter: VenueAdapter):
        self._adapters[adapter.venue_key] = adapter

    def get(self, venue_key: str) -> Optional[VenueAdapter]:
        return self._adapters.get(str(venue_key).strip().lower())

    def capability_matrix(self):
        return {
            venue_key: adapter.capability_matrix()
            for venue_key, adapter in self._adapters.items()
        }


__all__ = [
    "AdapterRegistry",
    "VenueAdapter",
]
