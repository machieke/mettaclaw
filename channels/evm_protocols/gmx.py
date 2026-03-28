from .registry import ConfigParam, PrepareAction, ProtocolPlugin


def _prepare_order(cfg, params, helper):
    norm_side = helper["norm_side"](params.get("side"))
    if norm_side not in ("long", "short"):
        return {"ok": False, "error": "invalid_side", "message": "side must be long or short"}

    collateral = helper["norm_symbol"](params.get("collateral_symbol"))
    if collateral not in cfg["allowlist"]:
        return {
            "ok": False,
            "error": "token_not_allowlisted",
            "message": "Collateral token is not allowlisted",
        }

    try:
        collateral_amount = helper["to_int"](params.get("collateral_amount_wei"))
        leverage = helper["to_int"](params.get("leverage_x"))
        slippage_bps = helper["to_int"](params.get("max_slippage_bps"))
    except Exception:
        return {
            "ok": False,
            "error": "invalid_args",
            "message": "amount/leverage/slippage must be integer strings",
        }

    if collateral_amount <= 0:
        return {"ok": False, "error": "invalid_amount", "message": "Collateral amount must be positive"}
    if collateral_amount > cfg["max_trade_wei"]:
        return {
            "ok": False,
            "error": "max_trade_exceeded",
            "message": "Collateral exceeds max trade size",
        }
    if leverage <= 0 or leverage > cfg["gmx_max_leverage_x"]:
        return {
            "ok": False,
            "error": "invalid_leverage",
            "message": "Leverage exceeds configured maximum",
        }
    if slippage_bps < 0 or slippage_bps > cfg["max_slippage_bps"]:
        return {
            "ok": False,
            "error": "slippage_exceeded",
            "message": "Slippage exceeds configured maximum",
        }
    if cfg["chain_id"] not in (42161, 43114):
        return {
            "ok": False,
            "error": "unsupported_chain",
            "message": "GMX skill expects chain 42161 or 43114",
        }

    payload = {
        "protocol": "gmx",
        "market": str(params.get("market", "")).strip(),
        "side": norm_side,
        "collateral_symbol": collateral,
        "collateral_address": cfg["allowlist"][collateral],
        "collateral_amount_wei": str(collateral_amount),
        "leverage_x": leverage,
        "max_slippage_bps": slippage_bps,
    }
    return {"ok": True, "intent_kind": "gmx_order", "payload": payload}


def register(registry):
    registry.register(
        ProtocolPlugin(
            name="gmx",
            adapter_env_var="GMX_ADAPTER_URL",
            adapter_config_key="gmx_adapter_url",
            config_params=(
                ConfigParam(
                    key="gmx_max_leverage_x",
                    env_var="GMX_MAX_LEVERAGE_X",
                    default=lambda cfg: cfg["max_leverage_x"],
                ),
            ),
            prepare_actions={
                "prepare_order": PrepareAction(
                    name="prepare_order",
                    entrypoint="gmx_prepare_order",
                    param_names=(
                        "market",
                        "side",
                        "collateral_symbol",
                        "collateral_amount_wei",
                        "leverage_x",
                        "max_slippage_bps",
                    ),
                    success_message="GMX intent prepared. Call perp_confirm_intent(intent_id). Live mode uses GMX_ADAPTER_URL/confirm.",
                    handler=_prepare_order,
                )
            },
            intent_groups={"gmx_order": "perp"},
        )
    )
