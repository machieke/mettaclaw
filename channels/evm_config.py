import json
import os


CORE_CONFIG_SCHEMA = (
    ("mode", "EVM_MODE", "paper", "lower"),
    ("chain_id", "EVM_CHAIN_ID", 1, "int"),
    ("wallet", "EVM_WALLET_ADDRESS", "", "norm_addr"),
    ("rpc_url", "EVM_RPC_URL", "", "str"),
    ("private_key", "EVM_PRIVATE_KEY", "", "str"),
    ("max_slippage_bps", "EVM_MAX_SLIPPAGE_BPS", 100, "int"),
    ("max_trade_wei", "EVM_MAX_TRADE_WEI", 10**18, "int"),
    ("intent_ttl_seconds", "EVM_INTENT_TTL_SECONDS", 120, "int"),
    ("max_trades_per_hour", "EVM_MAX_TRADES_PER_HOUR", 3, "int"),
    ("max_leverage_x", "EVM_MAX_LEVERAGE_X", 25, "int"),
    ("adapter_timeout_seconds", "ADAPTER_TIMEOUT_SECONDS", 20, "int"),
    ("adapter_api_key", "PROTOCOL_ADAPTER_API_KEY", "", "str"),
)


def _resolve_schema_value(cfg, env_int, norm_addr, key, env_var, default, value_type):
    resolved_default = default(cfg) if callable(default) else default
    if value_type == "int":
        return env_int(env_var, resolved_default)
    if value_type == "norm_addr":
        return norm_addr(os.getenv(env_var, str(resolved_default)))
    if value_type == "lower":
        raw = os.getenv(env_var, str(resolved_default)).strip().lower()
        return raw or str(resolved_default).strip().lower()
    return os.getenv(env_var, str(resolved_default)).strip()


def _load_allowlist(norm_symbol, norm_addr):
    raw_allowlist = os.getenv("EVM_ALLOWLIST_JSON", "{}")
    try:
        parsed = json.loads(raw_allowlist)
    except Exception:
        parsed = {}
    allowlist = {}
    if isinstance(parsed, dict):
        for symbol, addr in parsed.items():
            sym = norm_symbol(symbol)
            norm = norm_addr(addr)
            if sym and norm:
                allowlist[sym] = norm
    return allowlist


def apply_config_schema(cfg, schema, env_int, norm_addr):
    for key, env_var, default, value_type in schema:
        cfg[key] = _resolve_schema_value(cfg, env_int, norm_addr, key, env_var, default, value_type)


def build_runtime_config(protocol_registry, env_int, norm_symbol, norm_addr, extra_schemas=()):
    cfg = {"allowlist": _load_allowlist(norm_symbol, norm_addr)}

    apply_config_schema(cfg, CORE_CONFIG_SCHEMA, env_int, norm_addr)
    for schema in extra_schemas:
        apply_config_schema(cfg, schema, env_int, norm_addr)

    for plugin in protocol_registry.iter_plugins():
        if plugin.adapter_config_key:
            cfg[plugin.adapter_config_key] = os.getenv(plugin.adapter_env_var, "").strip()
        for param in plugin.config_params:
            default = param.default(cfg) if callable(param.default) else param.default
            if param.value_type == "int":
                cfg[param.key] = env_int(param.env_var, default)
            else:
                cfg[param.key] = os.getenv(param.env_var, str(default)).strip()
    return cfg
