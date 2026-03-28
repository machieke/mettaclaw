from .registry import ConfigParam, PrepareAction, ProtocolPlugin


def _prepare_supply(cfg, params, helper):
    asset = helper["norm_symbol"](params.get("asset_symbol"))
    if asset not in cfg["allowlist"]:
        return {"ok": False, "error": "token_not_allowlisted", "message": "Asset token is not allowlisted"}
    try:
        amount = helper["to_int"](params.get("amount_wei"))
    except Exception:
        return {"ok": False, "error": "invalid_amount", "message": "amount_wei must be an integer string"}
    if amount <= 0:
        return {"ok": False, "error": "invalid_amount", "message": "Supply amount must be positive"}
    if amount > cfg["lending_max_supply_wei"]:
        return {
            "ok": False,
            "error": "max_supply_exceeded",
            "message": "Supply amount exceeds configured maximum",
        }
    payload = {
        "protocol": "aave",
        "action": "supply",
        "asset_symbol": asset,
        "asset_address": cfg["allowlist"][asset],
        "amount_wei": str(amount),
    }
    return {"ok": True, "intent_kind": "aave_supply", "payload": payload}


def _prepare_borrow(cfg, params, helper):
    asset = helper["norm_symbol"](params.get("asset_symbol"))
    rate_mode = str(params.get("rate_mode") or "").strip().lower()
    if asset not in cfg["allowlist"]:
        return {"ok": False, "error": "token_not_allowlisted", "message": "Asset token is not allowlisted"}
    if rate_mode not in ("stable", "variable"):
        return {"ok": False, "error": "invalid_rate_mode", "message": "rate_mode must be stable or variable"}
    try:
        amount = helper["to_int"](params.get("amount_wei"))
    except Exception:
        return {"ok": False, "error": "invalid_amount", "message": "amount_wei must be an integer string"}
    if amount <= 0:
        return {"ok": False, "error": "invalid_amount", "message": "Borrow amount must be positive"}
    if amount > cfg["lending_max_borrow_wei"]:
        return {
            "ok": False,
            "error": "max_borrow_exceeded",
            "message": "Borrow amount exceeds configured maximum",
        }
    payload = {
        "protocol": "aave",
        "action": "borrow",
        "asset_symbol": asset,
        "asset_address": cfg["allowlist"][asset],
        "amount_wei": str(amount),
        "rate_mode": rate_mode,
    }
    return {"ok": True, "intent_kind": "aave_borrow", "payload": payload}


def register(registry):
    registry.register(
        ProtocolPlugin(
            name="aave",
            adapter_env_var="AAVE_ADAPTER_URL",
            adapter_config_key="aave_adapter_url",
            config_params=(
                ConfigParam(
                    key="lending_max_supply_wei",
                    env_var="LENDING_MAX_SUPPLY_WEI",
                    default=lambda cfg: cfg["max_trade_wei"],
                ),
                ConfigParam(
                    key="lending_max_borrow_wei",
                    env_var="LENDING_MAX_BORROW_WEI",
                    default=lambda cfg: cfg["max_trade_wei"],
                ),
            ),
            prepare_actions={
                "prepare_supply": PrepareAction(
                    name="prepare_supply",
                    entrypoint="aave_prepare_supply",
                    param_names=("asset_symbol", "amount_wei"),
                    success_message="Aave supply intent prepared. Call lending_confirm_intent(intent_id).",
                    handler=_prepare_supply,
                ),
                "prepare_borrow": PrepareAction(
                    name="prepare_borrow",
                    entrypoint="aave_prepare_borrow",
                    param_names=("asset_symbol", "amount_wei", "rate_mode"),
                    success_message="Aave borrow intent prepared. Call lending_confirm_intent(intent_id).",
                    handler=_prepare_borrow,
                ),
            },
            intent_groups={
                "aave_supply": "lending",
                "aave_borrow": "lending",
            },
        )
    )
