from .registry import PrepareAction, ProtocolPlugin


def _prepare_supply(cfg, params, helper):
    asset = helper["norm_symbol"](params.get("asset_symbol"))
    market_id = str(params.get("market_id") or "").strip()
    if asset not in cfg["allowlist"]:
        return {"ok": False, "error": "token_not_allowlisted", "message": "Asset token is not allowlisted"}
    if not market_id:
        return {"ok": False, "error": "invalid_market_id", "message": "market_id is required"}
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
        "protocol": "morpho",
        "action": "supply",
        "asset_symbol": asset,
        "asset_address": cfg["allowlist"][asset],
        "amount_wei": str(amount),
        "market_id": market_id,
    }
    return {"ok": True, "intent_kind": "morpho_supply", "payload": payload}


def _prepare_borrow(cfg, params, helper):
    asset = helper["norm_symbol"](params.get("asset_symbol"))
    market_id = str(params.get("market_id") or "").strip()
    if asset not in cfg["allowlist"]:
        return {"ok": False, "error": "token_not_allowlisted", "message": "Asset token is not allowlisted"}
    if not market_id:
        return {"ok": False, "error": "invalid_market_id", "message": "market_id is required"}
    try:
        amount = helper["to_int"](params.get("amount_wei"))
        max_rate = helper["to_int"](params.get("max_rate_bps"))
    except Exception:
        return {
            "ok": False,
            "error": "invalid_args",
            "message": "amount_wei and max_rate_bps must be integer strings",
        }
    if amount <= 0:
        return {"ok": False, "error": "invalid_amount", "message": "Borrow amount must be positive"}
    if max_rate < 0:
        return {"ok": False, "error": "invalid_rate_limit", "message": "max_rate_bps must be non-negative"}
    if amount > cfg["lending_max_borrow_wei"]:
        return {
            "ok": False,
            "error": "max_borrow_exceeded",
            "message": "Borrow amount exceeds configured maximum",
        }
    payload = {
        "protocol": "morpho",
        "action": "borrow",
        "asset_symbol": asset,
        "asset_address": cfg["allowlist"][asset],
        "amount_wei": str(amount),
        "market_id": market_id,
        "max_rate_bps": max_rate,
    }
    return {"ok": True, "intent_kind": "morpho_borrow", "payload": payload}


def register(registry):
    registry.register(
        ProtocolPlugin(
            name="morpho",
            adapter_env_var="MORPHO_ADAPTER_URL",
            adapter_config_key="morpho_adapter_url",
            prepare_actions={
                "prepare_supply": PrepareAction(
                    name="prepare_supply",
                    entrypoint="morpho_prepare_supply",
                    param_names=("asset_symbol", "amount_wei", "market_id"),
                    success_message="Morpho supply intent prepared. Call lending_confirm_intent(intent_id).",
                    handler=_prepare_supply,
                ),
                "prepare_borrow": PrepareAction(
                    name="prepare_borrow",
                    entrypoint="morpho_prepare_borrow",
                    param_names=("asset_symbol", "amount_wei", "market_id", "max_rate_bps"),
                    success_message="Morpho borrow intent prepared. Call lending_confirm_intent(intent_id).",
                    handler=_prepare_borrow,
                ),
            },
            intent_groups={
                "morpho_supply": "lending",
                "morpho_borrow": "lending",
            },
        )
    )
