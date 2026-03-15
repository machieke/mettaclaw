import json
import os
import threading
import time
import uuid
from collections import deque

import requests

_lock = threading.Lock()
_intents = {}
_trade_timestamps = deque()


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
    return {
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
        "zeroex_base_url": _zeroex_base_url(chain_id),
        "zeroex_api_key": api_key,
        "included_sources": included_sources,
    }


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

    if not cfg["private_key"]:
        return _error("missing_private_key", "EVM_PRIVATE_KEY is required for live mode")

    try:
        from eth_account import Account
    except Exception:
        return _error("missing_dependency", "eth-account is required for live mode")

    try:
        tx = _build_live_tx(cfg, intent)
        signed = Account.sign_transaction(tx, cfg["private_key"])
        tx_hash = _rpc_call(cfg, "eth_sendRawTransaction", [signed.raw_transaction.hex()])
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
