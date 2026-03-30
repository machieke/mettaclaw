import json
from typing import Any, Dict, List

from channels import evmtrade

from .base import VenueAdapter


class EvmPerpAdapter(VenueAdapter):
    def __init__(
        self,
        protocol: str = "gmx",
        collateral_symbol: str = "USDC",
        default_slippage_bps: int = 50,
    ):
        self.protocol = str(protocol or "gmx").strip().lower()
        self.collateral_symbol = str(collateral_symbol or "USDC").strip().upper()
        self.default_slippage_bps = int(default_slippage_bps)

    @property
    def venue_key(self) -> str:
        return "evm_perp"

    def fetch_market_metadata(self, instrument: str) -> Dict[str, Any]:
        return {
            "instrument": str(instrument).upper(),
            "supported_protocols": ["gmx", "gains", "hyperliquid", "aster"],
            "default_protocol": self.protocol,
        }

    def fetch_open_positions(self, user_ref: str) -> List[Dict[str, Any]]:
        return []

    def fetch_account_state(self, user_ref: str) -> Dict[str, Any]:
        return {
            "mode": "intent_based",
            "wallet": user_ref,
        }

    def simulate_or_prevalidate_order(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        side = self._map_side(payload.get("side"))
        leverage_x = int(payload.get("leverage_x", 0))
        notional_wei = int(payload.get("notional_wei", "0"))

        if side not in ("long", "short"):
            return {"ok": False, "error": "invalid_side", "message": "side must resolve to long or short"}
        if leverage_x <= 0:
            return {"ok": False, "error": "invalid_leverage", "message": "leverage must be positive"}
        if notional_wei <= 0:
            return {"ok": False, "error": "invalid_notional", "message": "notional must be positive"}

        return {
            "ok": True,
            "protocol": self.protocol,
            "collateral_symbol": self.collateral_symbol,
            "slippage_bps": self.default_slippage_bps,
        }

    def create_execution_payload(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "protocol": self.protocol,
            "market": str(payload.get("instrument", "")).strip().upper(),
            "side": self._map_side(payload.get("side")),
            "collateral_symbol": self.collateral_symbol,
            "collateral_amount_wei": str(payload.get("notional_wei", "0")),
            "leverage_x": int(payload.get("leverage_x", 1)),
            "max_slippage_bps": self.default_slippage_bps,
        }

    def submit_order_or_signing_request(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        protocol = str(payload.get("protocol", self.protocol)).strip().lower()
        market = str(payload.get("market", "")).strip().upper()
        side = self._map_side(payload.get("side"))
        collateral_symbol = str(payload.get("collateral_symbol", self.collateral_symbol)).strip().upper()
        collateral_amount = str(payload.get("collateral_amount_wei", "0")).strip()
        leverage_x = str(payload.get("leverage_x", "1")).strip()
        max_slippage_bps = str(payload.get("max_slippage_bps", self.default_slippage_bps)).strip()

        if protocol == "gmx":
            prepared_raw = evmtrade.gmx_prepare_order(
                market,
                side,
                collateral_symbol,
                collateral_amount,
                leverage_x,
                max_slippage_bps,
            )
        elif protocol == "gains":
            prepared_raw = evmtrade.gains_prepare_trade(
                market,
                side,
                collateral_symbol,
                collateral_amount,
                leverage_x,
                max_slippage_bps,
            )
        elif protocol == "hyperliquid":
            prepared_raw = evmtrade.hyperliquid_prepare_order(
                market,
                side,
                collateral_symbol,
                collateral_amount,
                leverage_x,
                max_slippage_bps,
            )
        elif protocol == "aster":
            prepared_raw = evmtrade.aster_prepare_order(
                market,
                side,
                collateral_symbol,
                collateral_amount,
                leverage_x,
                max_slippage_bps,
            )
        else:
            raise RuntimeError("unsupported_protocol")

        prepared = self._decode(prepared_raw)
        if not prepared.get("ok"):
            raise RuntimeError(prepared.get("error", "prepare_failed"))

        intent_id = prepared.get("intent_id", "")
        if not intent_id:
            raise RuntimeError("missing_intent_id")

        confirmed = self._decode(evmtrade.perp_confirm_intent(intent_id))
        if not confirmed.get("ok"):
            raise RuntimeError(confirmed.get("error", "confirm_failed"))

        return {
            "status": "submitted",
            "protocol": protocol,
            "tx_hash": confirmed.get("tx_hash", ""),
            "mode": confirmed.get("mode", ""),
            "adapter_response": confirmed,
        }

    def parse_execution_result(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        if str(payload.get("status", "")).lower() != "submitted":
            return {
                "ok": False,
                "status": "failed",
                "tx_hash": "",
                "error_code": "submit_failed",
                "error_message": "order was not submitted",
            }
        tx_hash = str(payload.get("tx_hash", ""))
        if not tx_hash.startswith("0x"):
            return {
                "ok": False,
                "status": "failed",
                "tx_hash": "",
                "error_code": "invalid_tx_hash",
                "error_message": "adapter returned invalid tx hash",
            }
        return {
            "ok": True,
            "status": "executed",
            "tx_hash": tx_hash,
            "mode": payload.get("mode", "unknown"),
        }

    def normalize_error(self, exc: Exception) -> Dict[str, str]:
        return {
            "error_code": "evm_adapter_error",
            "error_message": str(exc),
        }

    def capability_matrix(self) -> Dict[str, bool]:
        return {
            "supports_simulation": True,
            "supports_positions": False,
            "supports_account_state": False,
            "supports_submit": True,
        }

    @staticmethod
    def _decode(payload: str) -> Dict[str, Any]:
        try:
            data = json.loads(payload)
            if isinstance(data, dict):
                return data
        except Exception:
            pass
        return {"ok": False, "error": "adapter_decode_failed"}

    @staticmethod
    def _map_side(side_value: Any) -> str:
        side = str(side_value or "").strip().lower()
        if side in ("long", "buy"):
            return "long"
        if side in ("short", "sell"):
            return "short"
        return side
