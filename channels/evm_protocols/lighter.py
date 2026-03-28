from .registry import ConfigParam, PrepareAction, ProtocolPlugin


def _prepare_order(cfg, params, helper):
    norm_side = helper["norm_side"](params.get("side"))
    if norm_side not in ("buy", "sell"):
        return {"ok": False, "error": "invalid_side", "message": "side must be buy or sell"}

    try:
        size_value = float(str(params.get("size", "")).strip())
        price_value = float(str(params.get("price", "")).strip())
        slippage_bps = helper["to_int"](params.get("max_slippage_bps"))
    except Exception:
        return {"ok": False, "error": "invalid_args", "message": "size/price/slippage format is invalid"}

    if size_value <= 0 or price_value <= 0:
        return {"ok": False, "error": "invalid_order", "message": "size and price must be positive"}
    if int(size_value * price_value) > cfg["lighter_max_notional_usd"]:
        return {
            "ok": False,
            "error": "max_notional_exceeded",
            "message": "Order notional exceeds configured maximum",
        }
    if slippage_bps < 0 or slippage_bps > cfg["max_slippage_bps"]:
        return {
            "ok": False,
            "error": "slippage_exceeded",
            "message": "Slippage exceeds configured maximum",
        }

    payload = {
        "protocol": "lighter",
        "market": str(params.get("market", "")).strip(),
        "side": norm_side,
        "size": str(size_value),
        "price": str(price_value),
        "notional_usd": str(size_value * price_value),
        "max_slippage_bps": slippage_bps,
    }
    return {"ok": True, "intent_kind": "lighter_order", "payload": payload}


def _live_tx_fallback(intent_id, _intent):
    return "lighter:" + intent_id[:16]


def register(registry):
    registry.register(
        ProtocolPlugin(
            name="lighter",
            adapter_env_var="LIGHTER_ADAPTER_URL",
            adapter_config_key="lighter_adapter_url",
            config_params=(
                ConfigParam(
                    key="lighter_max_notional_usd",
                    env_var="LIGHTER_MAX_NOTIONAL_USD",
                    default=10000,
                ),
            ),
            prepare_actions={
                "prepare_order": PrepareAction(
                    name="prepare_order",
                    entrypoint="lighter_prepare_order",
                    param_names=("market", "side", "size", "price", "max_slippage_bps"),
                    success_message="Lighter intent prepared. Call perp_confirm_intent(intent_id). Live mode uses LIGHTER_ADAPTER_URL/confirm.",
                    handler=_prepare_order,
                )
            },
            intent_groups={"lighter_order": "perp"},
            live_tx_hash_fallback=_live_tx_fallback,
        )
    )
