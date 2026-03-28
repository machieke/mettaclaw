import json
import os
import threading
import time
import uuid
from collections import deque

import requests
from channels.evm_protocols import load_plugins as _load_protocol_plugins
from channels.evm_protocols.registry import registry as _protocol_registry

_lock = threading.Lock()
_intents = {}
_trade_timestamps = deque()
_load_protocol_plugins()


def _ok(payload):
    data = {"ok": True}
    data.update(payload)
    return json.dumps(data, separators=(",", ":"))


def _error(code, message, extra=None):
    data = {"ok": False, "error": code, "message": message}
    if extra:
        data.update(extra)
    return json.dumps(data, separators=(",", ":"))


def _env_int(name, default):
    raw = os.getenv(name, str(default)).strip()
    try:
        return int(raw)
    except Exception:
        return int(default)


def _norm_addr(value):
    if value is None:
        return ""
    value = str(value).strip()
    if not value:
        return ""
    if not value.startswith("0x"):
        return ""
    if len(value) != 42:
        return ""
    return value.lower()


def _norm_symbol(value):
    return str(value or "").strip().upper()


def _norm_side(value):
    side = str(value or "").strip().lower()
    if side in ("long", "short", "buy", "sell"):
        return side
    return ""


def _to_int(value):
    if isinstance(value, int):
        return value
    raw = str(value or "").strip()
    if raw.startswith("0x"):
        return int(raw, 16)
    return int(raw)


def _zeroex_base_url(chain_id):
    return {
        1: "https://api.0x.org",
        8453: "https://base.api.0x.org",
        137: "https://polygon.api.0x.org",
        42161: "https://arbitrum.api.0x.org",
    }.get(chain_id, "https://api.0x.org")


def _cfg():
    raw_allowlist = os.getenv("EVM_ALLOWLIST_JSON", "{}")
    try:
        parsed = json.loads(raw_allowlist)
    except Exception:
        parsed = {}
    allowlist = {}
    if isinstance(parsed, dict):
        for symbol, addr in parsed.items():
            sym = _norm_symbol(symbol)
            norm = _norm_addr(addr)
            if sym and norm:
                allowlist[sym] = norm

    chain_id = _env_int("EVM_CHAIN_ID", 1)
    mode = os.getenv("EVM_MODE", "paper").strip().lower() or "paper"
    wallet = _norm_addr(os.getenv("EVM_WALLET_ADDRESS", ""))
    rpc_url = os.getenv("EVM_RPC_URL", "").strip()
    api_key = os.getenv("ZEROX_API_KEY", "").strip()
    included_sources = os.getenv("EVM_INCLUDED_SOURCES", "Uniswap_V3").strip()
    cfg = {
        "mode": mode,
        "chain_id": chain_id,
        "wallet": wallet,
        "rpc_url": rpc_url,
        "private_key": os.getenv("EVM_PRIVATE_KEY", "").strip(),
        "allowlist": allowlist,
        "max_slippage_bps": _env_int("EVM_MAX_SLIPPAGE_BPS", 100),
        "max_trade_wei": _env_int("EVM_MAX_TRADE_WEI", 10**18),
        "intent_ttl_seconds": _env_int("EVM_INTENT_TTL_SECONDS", 120),
        "max_trades_per_hour": _env_int("EVM_MAX_TRADES_PER_HOUR", 3),
        "max_leverage_x": _env_int("EVM_MAX_LEVERAGE_X", 25),
        "adapter_timeout_seconds": _env_int("ADAPTER_TIMEOUT_SECONDS", 20),
        "adapter_api_key": os.getenv("PROTOCOL_ADAPTER_API_KEY", "").strip(),
        "zeroex_base_url": _zeroex_base_url(chain_id),
        "zeroex_api_key": api_key,
        "included_sources": included_sources,
    }

    for plugin in _protocol_registry.iter_plugins():
        cfg[plugin.adapter_config_key] = os.getenv(plugin.adapter_env_var, "").strip()
        for param in plugin.config_params:
            default = param.default(cfg) if callable(param.default) else param.default
            if param.value_type == "int":
                cfg[param.key] = _env_int(param.env_var, default)
            else:
                cfg[param.key] = os.getenv(param.env_var, str(default)).strip()
    return cfg


def _policy_check(token_in, token_out, amount_in_wei, slippage_bps, cfg):
    if token_in not in cfg["allowlist"] or token_out not in cfg["allowlist"]:
        return "token_not_allowlisted", "Token is not in EVM allowlist"
    if amount_in_wei <= 0:
        return "invalid_amount", "Amount must be positive"
    if amount_in_wei > cfg["max_trade_wei"]:
        return "max_trade_exceeded", "Amount exceeds max trade size"
    if slippage_bps < 0 or slippage_bps > cfg["max_slippage_bps"]:
        return "slippage_exceeded", "Slippage exceeds configured maximum"
    return None, None


def _prune_trade_window(now_ts):
    cutoff = now_ts - 3600
    while _trade_timestamps and _trade_timestamps[0] < cutoff:
        _trade_timestamps.popleft()


def _check_rate_limit(cfg, now_ts):
    _prune_trade_window(now_ts)
    return len(_trade_timestamps) < cfg["max_trades_per_hour"]


def _rpc_call(cfg, method, params):
    if not cfg["rpc_url"]:
        raise RuntimeError("EVM_RPC_URL is required")
    payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    resp = requests.post(cfg["rpc_url"], json=payload, timeout=15)
    data = resp.json()
    if "error" in data:
        raise RuntimeError(str(data["error"]))
    return data["result"]


def _adapter_url_for_protocol(cfg, protocol):
    plugin = _protocol_registry.get_plugin(protocol)
    if plugin:
        return cfg.get(plugin.adapter_config_key, "")
    return ""


def _call_protocol_prepare(cfg, protocol, payload):
    base_url = _adapter_url_for_protocol(cfg, protocol)
    if not base_url:
        return {"status": "adapter_not_configured"}
    headers = {"Content-Type": "application/json"}
    if cfg["adapter_api_key"]:
        headers["Authorization"] = f"Bearer {cfg['adapter_api_key']}"
    url = base_url.rstrip("/") + "/prepare"
    resp = requests.post(
        url,
        json={"protocol": protocol, "payload": payload, "chain_id": cfg["chain_id"]},
        headers=headers,
        timeout=cfg["adapter_timeout_seconds"],
    )
    if resp.status_code >= 300:
        raise RuntimeError(f"Adapter prepare failed ({resp.status_code}): {resp.text[:300]}")
    return resp.json()


def _call_protocol_confirm(cfg, protocol, payload):
    base_url = _adapter_url_for_protocol(cfg, protocol)
    if not base_url:
        raise RuntimeError("Protocol adapter URL is not configured")
    headers = {"Content-Type": "application/json"}
    if cfg["adapter_api_key"]:
        headers["Authorization"] = f"Bearer {cfg['adapter_api_key']}"
    url = base_url.rstrip("/") + "/confirm"
    resp = requests.post(
        url,
        json={"protocol": protocol, "payload": payload, "chain_id": cfg["chain_id"]},
        headers=headers,
        timeout=cfg["adapter_timeout_seconds"],
    )
    if resp.status_code >= 300:
        raise RuntimeError(f"Adapter confirm failed ({resp.status_code}): {resp.text[:300]}")
    return resp.json()


def _zeroex_quote(cfg, sell_token_addr, buy_token_addr, sell_amount_wei, slippage_bps):
    if not cfg["wallet"]:
        raise RuntimeError("EVM_WALLET_ADDRESS is required")
    params = {
        "chainId": cfg["chain_id"],
        "sellToken": sell_token_addr,
        "buyToken": buy_token_addr,
        "sellAmount": str(sell_amount_wei),
        "taker": cfg["wallet"],
        "slippageBps": int(slippage_bps),
    }
    if cfg["included_sources"]:
        params["includedSources"] = cfg["included_sources"]
    headers = {"0x-version": "v2"}
    if cfg["zeroex_api_key"]:
        headers["0x-api-key"] = cfg["zeroex_api_key"]
    url = f"{cfg['zeroex_base_url']}/swap/allowance-holder/quote"
    resp = requests.get(url, params=params, headers=headers, timeout=20)
    if resp.status_code != 200:
        raise RuntimeError(f"Quote failed ({resp.status_code}): {resp.text[:300]}")
    return resp.json()


def _intent_summary(intent):
    quote = intent["quote"]
    buy_amount = _to_int(quote.get("buyAmount", "0"))
    min_buy = buy_amount * (10000 - intent["slippage_bps"]) // 10000
    return {
        "intent_id": intent["intent_id"],
        "status": intent["status"],
        "mode": intent["mode"],
        "chain_id": intent["chain_id"],
        "token_in": intent["token_in"],
        "token_out": intent["token_out"],
        "amount_in_wei": str(intent["amount_in_wei"]),
        "expected_buy_amount_wei": str(buy_amount),
        "min_buy_amount_wei": str(min_buy),
        "expires_at": intent["expires_at"],
    }


def _perp_intent_summary(intent):
    return {
        "intent_id": intent["intent_id"],
        "status": intent["status"],
        "mode": intent["mode"],
        "chain_id": intent["chain_id"],
        "intent_kind": intent["intent_kind"],
        "expires_at": intent["expires_at"],
        "payload": intent["payload"],
    }


def _prepare_perp_intent(intent_kind, payload, cfg):
    now_ts = int(time.time())
    with _lock:
        if not _check_rate_limit(cfg, now_ts):
            return None, _error("rate_limited", "Trade rate limit exceeded")
    intent_id = uuid.uuid4().hex
    intent = {
        "intent_id": intent_id,
        "created_at": now_ts,
        "expires_at": now_ts + cfg["intent_ttl_seconds"],
        "status": "prepared",
        "mode": cfg["mode"],
        "chain_id": cfg["chain_id"],
        "intent_kind": intent_kind,
        "payload": payload,
        "tx_hash": "",
    }
    with _lock:
        _intents[intent_id] = intent
    return intent, None


def _plugin_prepare_context():
    return {
        "norm_side": _norm_side,
        "norm_symbol": _norm_symbol,
        "to_int": _to_int,
    }


def _prepare_protocol_action(protocol, action_name, params, skill_name, success_message):
    cfg = _cfg()
    handler = _protocol_registry.get_prepare_handler(protocol, action_name)
    if not handler:
        return _error("unsupported_action", f"Unsupported protocol action: {protocol}.{action_name}")

    result = handler(cfg, params, _plugin_prepare_context())
    if not isinstance(result, dict) or not result.get("ok"):
        if isinstance(result, dict):
            return _error(result.get("error", "prepare_failed"), result.get("message", "Prepare failed"))
        return _error("prepare_failed", "Prepare action failed")

    payload = result["payload"]
    intent_kind = result["intent_kind"]
    try:
        payload["adapter_prepare"] = _call_protocol_prepare(cfg, protocol, payload)
    except Exception as exc:
        return _error("adapter_prepare_failed", str(exc), {"skill": skill_name})

    intent, err = _prepare_perp_intent(intent_kind, payload, cfg)
    if err:
        return err
    return _ok(
        {
            "skill": skill_name,
            "message": success_message,
            **_perp_intent_summary(intent),
        }
    )


def _confirm_protocol_intent(
    intent_id,
    expected_group,
    wrong_group_message,
    skill_name,
    live_status,
    paper_status,
    paper_hash_fill,
):
    cfg = _cfg()
    iid = str(intent_id or "").strip()
    if not iid:
        return _error("invalid_intent", "intent_id is required")

    now_ts = int(time.time())
    with _lock:
        intent = _intents.get(iid)
        if not intent:
            return _error("intent_not_found", "Unknown intent_id")
        plugin, group = _protocol_registry.resolve_intent_kind(intent.get("intent_kind"))
        if not plugin or group != expected_group:
            return _error("wrong_intent_kind", wrong_group_message)
        if intent["status"] != "prepared":
            return _error("intent_not_prepared", f"Intent status: {intent['status']}")
        if now_ts > intent["expires_at"]:
            intent["status"] = "expired"
            return _error("intent_expired", "Intent expired")
        if not _check_rate_limit(cfg, now_ts):
            return _error("rate_limited", "Trade rate limit exceeded")

    if cfg["mode"] != "paper":
        try:
            confirm_resp = _call_protocol_confirm(cfg, plugin.name, intent["payload"])
            tx_hash = ""
            if isinstance(confirm_resp, dict) and confirm_resp.get("tx_hash"):
                tx_hash = str(confirm_resp["tx_hash"])
            elif isinstance(confirm_resp, dict) and confirm_resp.get("tx"):
                tx = _build_live_tx_from_adapter(cfg, confirm_resp["tx"])
                tx_hash = _sign_and_send_live_tx(cfg, tx)
            elif plugin.live_tx_hash_fallback:
                tx_hash = plugin.live_tx_hash_fallback(iid, intent)
            else:
                return _error("adapter_confirm_invalid", "Adapter confirm response missing tx data")

            with _lock:
                intent["status"] = live_status
                intent["tx_hash"] = tx_hash
                intent["payload"]["adapter_confirm"] = confirm_resp
                _trade_timestamps.append(now_ts)
            return _ok(
                {
                    "skill": skill_name,
                    "mode": "live",
                    "tx_hash": tx_hash,
                    **_perp_intent_summary(intent),
                }
            )
        except Exception as exc:
            return _error("live_confirm_failed", str(exc), {"skill": skill_name})

    fake_hash = "0x" + (paper_hash_fill * 56) + iid[:8]
    with _lock:
        intent["status"] = paper_status
        intent["tx_hash"] = fake_hash
        _trade_timestamps.append(now_ts)
    return _ok(
        {
            "skill": skill_name,
            "mode": "paper",
            "tx_hash": fake_hash,
            **_perp_intent_summary(intent),
        }
    )


def evm_balance(token_symbol):
    cfg = _cfg()
    symbol = _norm_symbol(token_symbol)
    token_addr = cfg["allowlist"].get(symbol)
    if not token_addr:
        return _error("token_not_allowlisted", f"Token not allowlisted: {symbol}")
    if not cfg["wallet"]:
        return _error("missing_wallet", "EVM_WALLET_ADDRESS is required")
    try:
        call_data = "0x70a08231" + cfg["wallet"][2:].rjust(64, "0")
        balance_hex = _rpc_call(
            cfg,
            "eth_call",
            [{"to": token_addr, "data": call_data}, "latest"],
        )
        balance = int(balance_hex, 16)
        return _ok(
            {
                "skill": "evm_balance",
                "symbol": symbol,
                "token_address": token_addr,
                "wallet": cfg["wallet"],
                "balance_wei": str(balance),
                "chain_id": cfg["chain_id"],
            }
        )
    except Exception as exc:
        return _error("balance_failed", str(exc), {"skill": "evm_balance"})


def evm_quote(token_in_symbol, token_out_symbol, amount_in_wei):
    cfg = _cfg()
    token_in = _norm_symbol(token_in_symbol)
    token_out = _norm_symbol(token_out_symbol)
    try:
        amount_in = _to_int(amount_in_wei)
    except Exception:
        return _error("invalid_amount", "amount_in_wei must be an integer string")
    slippage_bps = cfg["max_slippage_bps"]
    code, message = _policy_check(token_in, token_out, amount_in, slippage_bps, cfg)
    if code:
        return _error(code, message, {"skill": "evm_quote"})

    try:
        quote = _zeroex_quote(
            cfg,
            cfg["allowlist"][token_in],
            cfg["allowlist"][token_out],
            amount_in,
            slippage_bps,
        )
        buy_amount = _to_int(quote.get("buyAmount", "0"))
        min_buy = buy_amount * (10000 - slippage_bps) // 10000
        return _ok(
            {
                "skill": "evm_quote",
                "chain_id": cfg["chain_id"],
                "token_in": token_in,
                "token_out": token_out,
                "amount_in_wei": str(amount_in),
                "expected_buy_amount_wei": str(buy_amount),
                "min_buy_amount_wei": str(min_buy),
                "slippage_bps": slippage_bps,
                "source": "0x_allowance_holder_quote",
            }
        )
    except Exception as exc:
        return _error("quote_failed", str(exc), {"skill": "evm_quote"})


def evm_prepare_swap(token_in_symbol, token_out_symbol, amount_in_wei, max_slippage_bps):
    cfg = _cfg()
    token_in = _norm_symbol(token_in_symbol)
    token_out = _norm_symbol(token_out_symbol)
    try:
        amount_in = _to_int(amount_in_wei)
        slippage_bps = _to_int(max_slippage_bps)
    except Exception:
        return _error("invalid_args", "amount and slippage must be integer strings")

    code, message = _policy_check(token_in, token_out, amount_in, slippage_bps, cfg)
    if code:
        return _error(code, message, {"skill": "evm_prepare_swap"})

    now_ts = int(time.time())
    with _lock:
        if not _check_rate_limit(cfg, now_ts):
            return _error("rate_limited", "Trade rate limit exceeded")

    try:
        quote = _zeroex_quote(
            cfg,
            cfg["allowlist"][token_in],
            cfg["allowlist"][token_out],
            amount_in,
            slippage_bps,
        )
    except Exception as exc:
        return _error("quote_failed", str(exc), {"skill": "evm_prepare_swap"})

    intent_id = uuid.uuid4().hex
    intent = {
        "intent_id": intent_id,
        "created_at": now_ts,
        "expires_at": now_ts + cfg["intent_ttl_seconds"],
        "status": "prepared",
        "mode": cfg["mode"],
        "chain_id": cfg["chain_id"],
        "token_in": token_in,
        "token_out": token_out,
        "amount_in_wei": amount_in,
        "slippage_bps": slippage_bps,
        "quote": quote,
        "tx_hash": "",
    }
    with _lock:
        _intents[intent_id] = intent

    return _ok(
        {
            "skill": "evm_prepare_swap",
            "message": "Swap intent prepared. Call evm_confirm_swap(intent_id) to execute.",
            **_intent_summary(intent),
        }
    )


def gmx_prepare_order(
    market,
    side,
    collateral_symbol,
    collateral_amount_wei,
    leverage_x,
    max_slippage_bps,
):
    return _prepare_protocol_action(
        protocol="gmx",
        action_name="prepare_order",
        params={
            "market": market,
            "side": side,
            "collateral_symbol": collateral_symbol,
            "collateral_amount_wei": collateral_amount_wei,
            "leverage_x": leverage_x,
            "max_slippage_bps": max_slippage_bps,
        },
        skill_name="gmx_prepare_order",
        success_message="GMX intent prepared. Call perp_confirm_intent(intent_id). Live mode uses GMX_ADAPTER_URL/confirm.",
    )


def gains_prepare_trade(
    pair,
    side,
    collateral_symbol,
    collateral_amount_wei,
    leverage_x,
    max_slippage_bps,
):
    return _prepare_protocol_action(
        protocol="gains_network",
        action_name="prepare_trade",
        params={
            "pair": pair,
            "side": side,
            "collateral_symbol": collateral_symbol,
            "collateral_amount_wei": collateral_amount_wei,
            "leverage_x": leverage_x,
            "max_slippage_bps": max_slippage_bps,
        },
        skill_name="gains_prepare_trade",
        success_message="Gains intent prepared. Call perp_confirm_intent(intent_id). Live mode uses GAINS_ADAPTER_URL/confirm.",
    )


def dydx_prepare_order(market, side, size, price, max_slippage_bps):
    return _prepare_protocol_action(
        protocol="dydx",
        action_name="prepare_order",
        params={
            "market": market,
            "side": side,
            "size": size,
            "price": price,
            "max_slippage_bps": max_slippage_bps,
        },
        skill_name="dydx_prepare_order",
        success_message="dYdX intent prepared. Call perp_confirm_intent(intent_id). Live mode uses DYDX_ADAPTER_URL/confirm.",
    )


def aave_prepare_supply(asset_symbol, amount_wei):
    return _prepare_protocol_action(
        protocol="aave",
        action_name="prepare_supply",
        params={
            "asset_symbol": asset_symbol,
            "amount_wei": amount_wei,
        },
        skill_name="aave_prepare_supply",
        success_message="Aave supply intent prepared. Call lending_confirm_intent(intent_id).",
    )


def aave_prepare_borrow(asset_symbol, amount_wei, rate_mode):
    return _prepare_protocol_action(
        protocol="aave",
        action_name="prepare_borrow",
        params={
            "asset_symbol": asset_symbol,
            "amount_wei": amount_wei,
            "rate_mode": rate_mode,
        },
        skill_name="aave_prepare_borrow",
        success_message="Aave borrow intent prepared. Call lending_confirm_intent(intent_id).",
    )


def morpho_prepare_supply(asset_symbol, amount_wei, market_id):
    return _prepare_protocol_action(
        protocol="morpho",
        action_name="prepare_supply",
        params={
            "asset_symbol": asset_symbol,
            "amount_wei": amount_wei,
            "market_id": market_id,
        },
        skill_name="morpho_prepare_supply",
        success_message="Morpho supply intent prepared. Call lending_confirm_intent(intent_id).",
    )


def morpho_prepare_borrow(asset_symbol, amount_wei, market_id, max_rate_bps):
    return _prepare_protocol_action(
        protocol="morpho",
        action_name="prepare_borrow",
        params={
            "asset_symbol": asset_symbol,
            "amount_wei": amount_wei,
            "market_id": market_id,
            "max_rate_bps": max_rate_bps,
        },
        skill_name="morpho_prepare_borrow",
        success_message="Morpho borrow intent prepared. Call lending_confirm_intent(intent_id).",
    )


def lending_confirm_intent(intent_id):
    return _confirm_protocol_intent(
        intent_id=intent_id,
        expected_group="lending",
        wrong_group_message="Intent is not a lending intent",
        skill_name="lending_confirm_intent",
        live_status="executed_live_lending",
        paper_status="executed_paper_lending",
        paper_hash_fill="d",
    )


def perp_confirm_intent(intent_id):
    return _confirm_protocol_intent(
        intent_id=intent_id,
        expected_group="perp",
        wrong_group_message="Intent is not a perp intent",
        skill_name="perp_confirm_intent",
        live_status="executed_live_perp",
        paper_status="executed_paper_perp",
        paper_hash_fill="e",
    )


def _build_live_tx(cfg, intent):
    quote = intent["quote"]
    to_addr = _norm_addr(quote.get("to", ""))
    data = str(quote.get("data", "0x"))
    if not to_addr or not data.startswith("0x"):
        raise RuntimeError("Invalid quote tx payload")

    nonce = _to_int(_rpc_call(cfg, "eth_getTransactionCount", [cfg["wallet"], "pending"]))
    tx = {
        "chainId": cfg["chain_id"],
        "to": to_addr,
        "data": data,
        "value": _to_int(quote.get("value", "0")),
        "nonce": nonce,
        "gas": _to_int(quote.get("gas", "0")) or 300000,
    }
    if quote.get("maxFeePerGas") and quote.get("maxPriorityFeePerGas"):
        tx["maxFeePerGas"] = _to_int(quote["maxFeePerGas"])
        tx["maxPriorityFeePerGas"] = _to_int(quote["maxPriorityFeePerGas"])
    else:
        gas_price = quote.get("gasPrice")
        if gas_price:
            tx["gasPrice"] = _to_int(gas_price)
    return tx


def _build_live_tx_from_adapter(cfg, tx_payload):
    to_addr = _norm_addr(tx_payload.get("to", ""))
    data = str(tx_payload.get("data", "0x"))
    if not to_addr or not data.startswith("0x"):
        raise RuntimeError("Adapter tx payload must include to/data")
    if tx_payload.get("nonce") is None:
        nonce = _to_int(_rpc_call(cfg, "eth_getTransactionCount", [cfg["wallet"], "pending"]))
    else:
        nonce = _to_int(tx_payload["nonce"])
    tx = {
        "chainId": cfg["chain_id"],
        "to": to_addr,
        "data": data,
        "value": _to_int(tx_payload.get("value", "0")),
        "nonce": nonce,
        "gas": _to_int(tx_payload.get("gas", "0")) or 600000,
    }
    if tx_payload.get("maxFeePerGas") and tx_payload.get("maxPriorityFeePerGas"):
        tx["maxFeePerGas"] = _to_int(tx_payload["maxFeePerGas"])
        tx["maxPriorityFeePerGas"] = _to_int(tx_payload["maxPriorityFeePerGas"])
    elif tx_payload.get("gasPrice"):
        tx["gasPrice"] = _to_int(tx_payload["gasPrice"])
    return tx


def _sign_and_send_live_tx(cfg, tx):
    if not cfg["private_key"]:
        raise RuntimeError("EVM_PRIVATE_KEY is required for live mode")
    try:
        from eth_account import Account
    except Exception:
        raise RuntimeError("eth-account is required for live mode")
    signed = Account.sign_transaction(tx, cfg["private_key"])
    return _rpc_call(cfg, "eth_sendRawTransaction", [signed.raw_transaction.hex()])


def evm_confirm_swap(intent_id):
    cfg = _cfg()
    iid = str(intent_id or "").strip()
    if not iid:
        return _error("invalid_intent", "intent_id is required")

    now_ts = int(time.time())
    with _lock:
        intent = _intents.get(iid)
        if not intent:
            return _error("intent_not_found", "Unknown intent_id")
        if intent["status"] != "prepared":
            return _error("intent_not_prepared", f"Intent status: {intent['status']}")
        if now_ts > intent["expires_at"]:
            intent["status"] = "expired"
            return _error("intent_expired", "Intent expired")
        if not _check_rate_limit(cfg, now_ts):
            return _error("rate_limited", "Trade rate limit exceeded")

    if cfg["mode"] != "live":
        fake_hash = "0x" + ("f" * 56) + iid[:8]
        with _lock:
            intent["status"] = "executed_paper"
            intent["tx_hash"] = fake_hash
            _trade_timestamps.append(now_ts)
        return _ok(
            {
                "skill": "evm_confirm_swap",
                "mode": "paper",
                "tx_hash": fake_hash,
                **_intent_summary(intent),
            }
        )

    try:
        tx = _build_live_tx(cfg, intent)
        tx_hash = _sign_and_send_live_tx(cfg, tx)
        with _lock:
            intent["status"] = "executed_live"
            intent["tx_hash"] = tx_hash
            _trade_timestamps.append(now_ts)
        return _ok(
            {
                "skill": "evm_confirm_swap",
                "mode": "live",
                "tx_hash": tx_hash,
                **_intent_summary(intent),
            }
        )
    except Exception as exc:
        return _error("send_failed", str(exc), {"skill": "evm_confirm_swap"})
