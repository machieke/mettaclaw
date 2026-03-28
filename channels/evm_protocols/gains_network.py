from .registry import ConfigParam, PrepareAction, ProtocolPlugin


def _prepare_trade(cfg, params, helper):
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
    if leverage <= 0 or leverage > cfg["gains_max_leverage_x"]:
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

    payload = {
        "protocol": "gains_network",
        "pair": str(params.get("pair", "")).strip(),
        "side": norm_side,
        "collateral_symbol": collateral,
        "collateral_address": cfg["allowlist"][collateral],
        "collateral_amount_wei": str(collateral_amount),
        "leverage_x": leverage,
        "max_slippage_bps": slippage_bps,
    }
    return {"ok": True, "intent_kind": "gains_trade", "payload": payload}


def register(registry):
    registry.register(
        ProtocolPlugin(
            name="gains_network",
            adapter_env_var="GAINS_ADAPTER_URL",
            adapter_config_key="gains_adapter_url",
            config_params=(
                ConfigParam(
                    key="gains_max_leverage_x",
                    env_var="GAINS_MAX_LEVERAGE_X",
                    default=lambda cfg: cfg["max_leverage_x"],
                ),
            ),
            prepare_actions={
                "prepare_trade": PrepareAction(
                    name="prepare_trade",
                    entrypoint="gains_prepare_trade",
                    param_names=(
                        "pair",
                        "side",
                        "collateral_symbol",
                        "collateral_amount_wei",
                        "leverage_x",
                        "max_slippage_bps",
                    ),
                    success_message="Gains intent prepared. Call perp_confirm_intent(intent_id). Live mode uses GAINS_ADAPTER_URL/confirm.",
                    handler=_prepare_trade,
                )
            },
            intent_groups={"gains_trade": "perp"},
        )
    )
