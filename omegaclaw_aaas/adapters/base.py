from abc import ABC, abstractmethod
from typing import Any, Dict, List


class VenueAdapter(ABC):
    @property
    @abstractmethod
    def venue_key(self) -> str:
        raise NotImplementedError

    @abstractmethod
    def fetch_market_metadata(self, instrument: str) -> Dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def fetch_open_positions(self, user_ref: str) -> List[Dict[str, Any]]:
        raise NotImplementedError

    @abstractmethod
    def fetch_account_state(self, user_ref: str) -> Dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def simulate_or_prevalidate_order(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def create_execution_payload(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def submit_order_or_signing_request(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def parse_execution_result(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def normalize_error(self, exc: Exception) -> Dict[str, str]:
        raise NotImplementedError

    @abstractmethod
    def capability_matrix(self) -> Dict[str, bool]:
        raise NotImplementedError
