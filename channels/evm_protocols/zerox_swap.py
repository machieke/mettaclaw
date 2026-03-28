import requests


ZEROX_CONFIG_SCHEMA = (
    ("zeroex_api_key", "ZEROX_API_KEY", "", "str"),
    ("included_sources", "EVM_INCLUDED_SOURCES", "Uniswap_V3", "str"),
    ("zeroex_timeout_seconds", "ZEROX_TIMEOUT_SECONDS", 20, "int"),
)


def _base_url(chain_id):
    return {
        1: "https://api.0x.org",
        8453: "https://base.api.0x.org",
        137: "https://polygon.api.0x.org",
        42161: "https://arbitrum.api.0x.org",
    }.get(chain_id, "https://api.0x.org")


def quote(cfg, sell_token_addr, buy_token_addr, sell_amount_wei, slippage_bps):
    if not cfg.get("wallet"):
        raise RuntimeError("EVM_WALLET_ADDRESS is required")
    params = {
        "chainId": cfg["chain_id"],
        "sellToken": sell_token_addr,
        "buyToken": buy_token_addr,
        "sellAmount": str(sell_amount_wei),
        "taker": cfg["wallet"],
        "slippageBps": int(slippage_bps),
    }
    if cfg.get("included_sources"):
        params["includedSources"] = cfg["included_sources"]
    headers = {"0x-version": "v2"}
    if cfg.get("zeroex_api_key"):
        headers["0x-api-key"] = cfg["zeroex_api_key"]
    url = f"{_base_url(cfg['chain_id'])}/swap/allowance-holder/quote"
    resp = requests.get(url, params=params, headers=headers, timeout=cfg.get("zeroex_timeout_seconds", 20))
    if resp.status_code != 200:
        raise RuntimeError(f"Quote failed ({resp.status_code}): {resp.text[:300]}")
    return resp.json()


def build_live_tx(cfg, intent, to_int, norm_addr, rpc_call):
    quote_payload = intent["quote"]
    to_addr = norm_addr(quote_payload.get("to", ""))
    data = str(quote_payload.get("data", "0x"))
    if not to_addr or not data.startswith("0x"):
        raise RuntimeError("Invalid quote tx payload")

    nonce = to_int(rpc_call(cfg, "eth_getTransactionCount", [cfg["wallet"], "pending"]))
    tx = {
        "chainId": cfg["chain_id"],
        "to": to_addr,
        "data": data,
        "value": to_int(quote_payload.get("value", "0")),
        "nonce": nonce,
        "gas": to_int(quote_payload.get("gas", "0")) or 300000,
    }
    if quote_payload.get("maxFeePerGas") and quote_payload.get("maxPriorityFeePerGas"):
        tx["maxFeePerGas"] = to_int(quote_payload["maxFeePerGas"])
        tx["maxPriorityFeePerGas"] = to_int(quote_payload["maxPriorityFeePerGas"])
    else:
        gas_price = quote_payload.get("gasPrice")
        if gas_price:
            tx["gasPrice"] = to_int(gas_price)
    return tx
