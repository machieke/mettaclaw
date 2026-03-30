import hashlib
import json
import time
from typing import Any, Dict, List

from .base import VenueAdapter


class MockVenueAdapter(VenueAdapter):
    def __init__(self, venue_key: str = "mock_perp", fail_on_submit: bool = False):
        self._venue_key = venue_key
        self.fail_on_submit = fail_on_submit

    @property
    def venue_key(self) -> str:
        return self._venue_key

    def fetch_market_metadata(self, instrument: str) -> Dict[str, Any]:
        return {
            "instrument": str(instrument).upper(),
            "min_notional_wei": "1000000000000000",
            "max_leverage_x": 50,
            "tick_size": "0.1",
        }

    def fetch_open_positions(self, user_ref: str) -> List[Dict[str, Any]]:
        return []

    def fetch_account_state(self, user_ref: str) -> Dict[str, Any]:
        return {
            "user_ref": user_ref,
            "equity_usd": 10000.0,
            "margin_used_usd": 0.0,
            "available_margin_usd": 10000.0,
        }

    def simulate_or_prevalidate_order(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        notional = int(payload.get("notional_wei", "0"))
        leverage = int(payload.get("leverage_x", 0))
        if notional <= 0:
            return {"ok": False, "error": "invalid_notional", "message": "notional must be positive"}
        if leverage <= 0:
            return {"ok": False, "error": "invalid_leverage", "message": "leverage must be positive"}
        if leverage > 50:
            return {"ok": False, "error": "invalid_leverage", "message": "leverage exceeds adapter max"}
        return {"ok": True, "estimated_fee_bps": 4}

    def create_execution_payload(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "adapter": self.venue_key,
            "instrument": payload["instrument"],
            "side": payload["side"],
            "notional_wei": str(payload["notional_wei"]),
            "leverage_x": int(payload["leverage_x"]),
            "client_ts": int(time.time()),
        }

    def submit_order_or_signing_request(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        if self.fail_on_submit:
            raise RuntimeError("mock submit failed")
        blob = json.dumps(payload, sort_keys=True).encode("utf-8")
        tx_hash = "0x" + hashlib.sha256(blob).hexdigest()
        return {
            "status": "submitted",
            "tx_hash": tx_hash,
            "mode": "assisted",
        }

    def parse_execution_result(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        status = str(payload.get("status", "")).lower()
        if status != "submitted":
            return {
                "ok": False,
                "status": "failed",
                "tx_hash": "",
                "error_code": "submit_failed",
                "error_message": "adapter did not return submitted status",
            }
        return {
            "ok": True,
            "status": "executed",
            "tx_hash": payload.get("tx_hash", ""),
        }

    def normalize_error(self, exc: Exception) -> Dict[str, str]:
        return {
            "error_code": "adapter_error",
            "error_message": str(exc),
        }

    def capability_matrix(self) -> Dict[str, bool]:
        return {
            "supports_simulation": True,
            "supports_positions": True,
            "supports_account_state": True,
            "supports_submit": True,
        }
