"""Runtime infrastructure for versioned, self-registering components."""

from datetime import datetime, timezone
import os
from pathlib import Path
import re

from .defaults import get_default, set_default
from .dispatch.commchannel import (
    get_active_channel,
    initchannels as dispatch_init_channels,
    receive_and_filter as _dispatch_receive_and_filter,
    send_message as dispatch_send_message,
    set_active_channel,
)
from .dispatch.core import dispatch_component, dispatch_default
from .dispatch.search import dispatch_search
from .interfaces import (
    ALL_INTERFACES,
    INTERFACE_AUTHN,
    INTERFACE_AUTHZ,
    SUPPORTED_INTERFACE_MAJORS,
)
from .loader import DEFAULT_COMPONENT_MODULES, load_components
from .orchestrator import (
    call_llm as orchestrate_call_llm,
    execute_skill_command as orchestrate_execute_skill_command,
    get_skills_text as orchestrate_get_skills_text,
    intercept_policy_command as orchestrate_intercept_policy_command,
    initialize as initialize_runtime,
    is_registry_mode,
    memory_query as orchestrate_memory_query,
    memory_remember as orchestrate_memory_remember,
    normalize_skill_output as orchestrate_normalize_skill_output,
    policy_mutate as orchestrate_policy_mutate,
    policy_show as orchestrate_policy_show,
    receive_and_filter,
    reset_runtime_state,
    runtime_mode,
    search as orchestrate_search,
    send_message as orchestrate_send_message,
)
from .registry import (
    ComponentDescriptor,
    ComponentNotFoundError,
    ComponentRegistrationError,
    ComponentRegistry,
    RegisteredComponent,
    get_global_registry,
    register_component,
    reset_global_registry,
)

SKILL_FALLBACK_SENTINEL = "__FALLBACK_EVAL__"


def balance_parentheses(s):
    text = str(s or "")
    depth = 0
    in_string = False
    escaped = False
    for ch in text:
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
            continue
        if ch == "(":
            depth += 1
            continue
        if ch == ")":
            depth -= 1
            if depth < 0:
                return text
    if depth > 0:
        text = text + (")" * depth)
    return text


def get_env_text(name, default=""):
    value = str(os.getenv(str(name or ""), "") or "").strip()
    if value:
        return value
    return str(default or "")


def _runtime_repo_root():
    return Path(__file__).resolve().parents[2]


def get_prompt_text():
    configured = str(os.getenv("METTACLAW_PROMPT_PATH", "") or "").strip()
    if configured:
        path = Path(configured)
    else:
        path = _runtime_repo_root() / "memory" / "prompt.txt"
    try:
        return str(path.read_text(encoding="utf-8") or "")
    except Exception:
        return ""


def normalize_received_message(value):
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        parts = [str(item or "").strip() for item in list(value or [])]
        cleaned = [part for part in parts if part and part not in {'""', "''", "[]", "None", "null"}]
        return " | ".join(cleaned)

    text = str(value or "").strip()
    if text in {'""', "''", "[]", "None", "null"}:
        return ""
    return text


def _normalize_channel(name):
    return str(name or "").strip().lower()


def _effective_channel(source_channel=""):
    channel = _normalize_channel(source_channel)
    if not channel:
        channel = _normalize_channel(get_active_channel())
    if not channel:
        channel = _normalize_channel(os.getenv("METTACLAW_COMMCHANNEL_COMPONENT", ""))
    if not channel:
        channel = _normalize_channel(os.getenv("METTACLAW_COMMCHANNEL", ""))
    if not channel:
        channel = _normalize_channel(get_default("commchannel", auto_load=True))
    if not channel:
        channel = "irc"
    set_active_channel(channel)
    return channel


def dispatch_receive_and_filter(component_id="", source_channel=""):
    initialize_runtime()
    try:
        payload = _dispatch_receive_and_filter(
            component_id=component_id,
            source_channel=_effective_channel(source_channel),
        )
    except Exception:
        payload = ""
    normalized = normalize_received_message(payload)
    return normalized if normalized else "__NO_MESSAGE__"


def get_skills_text():
    initialize_runtime()
    rendered = orchestrate_get_skills_text()
    return str(rendered or "")


def build_context_text(last_results="", max_feedback=50000, max_history=30000):
    prompt = get_prompt_text()
    skills = get_skills_text()

    results_text = str(last_results or "")
    try:
        feedback_limit = int(str(max_feedback).strip())
    except Exception:
        feedback_limit = 50000
    if feedback_limit <= 0:
        feedback_limit = 50000
    if len(results_text) > feedback_limit:
        results_text = results_text[-feedback_limit:]

    try:
        history_limit = int(str(max_history).strip())
    except Exception:
        history_limit = 30000
    if history_limit <= 0:
        history_limit = 30000
    try:
        history_text = dispatch_default("memory.getHistory", history_limit)
    except Exception:
        history_text = ""
    history_text = str(history_text or "")

    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    return (
        "PROMPT: "
        + prompt
        + " SKILLS: "
        + skills
        + " OUTPUT_FORMAT: Output a ((skillName1 args1) (skillName2 args2) "
        + "(skillName3 args3) (skillName4 args4) (skillName5 args5)) S-expression of up to 5 sexpr commands, "
        + "double-check the parentheses it must be (cmd1 ... cmdn)!"
        + " each arg is an explicit string hence needs quotes, and variables are forbidden!"
        + " LAST_SKILL_USE_RESULTS: "
        + results_text
        + " HISTORY: "
        + history_text
        + " TIME: "
        + now
    )


def execute_skill_command(command_text, user_msg="", source_channel=""):
    initialize_runtime()
    routed = orchestrate_execute_skill_command(
        command_text=command_text,
        user_msg=user_msg,
        source_channel=_effective_channel(source_channel),
    )
    if routed is None:
        return SKILL_FALLBACK_SENTINEL
    return str(routed or "")


def normalize_skill_output(s, user_msg="", msg_new=False, max_send_chars=None):
    initialize_runtime()
    routed = orchestrate_normalize_skill_output(
        s,
        user_msg=user_msg,
        msg_new=msg_new,
        max_send_chars=max_send_chars,
    )
    if routed is None:
        return balance_parentheses(str(s or ""))
    return str(routed or "")


def policy_show(user_msg="", max_send_chars=None):
    initialize_runtime()
    routed = orchestrate_policy_show(
        user_msg=user_msg,
        max_send_chars=max_send_chars,
    )
    return str(routed or "")


def policy_mutate(action, role="", capability="", user="", user_msg="", max_send_chars=None):
    initialize_runtime()
    routed = orchestrate_policy_mutate(
        action=action,
        role=role,
        capability=capability,
        user=user,
        user_msg=user_msg,
        max_send_chars=max_send_chars,
    )
    return str(routed or "")


def memory_remember(content, time_text=""):
    initialize_runtime()
    routed = orchestrate_memory_remember(content, time_text=time_text)
    return str(routed or "")


def memory_query(query_text, k=20):
    initialize_runtime()
    routed = orchestrate_memory_query(query_text, k=k)
    return str(routed or "")


def _normalize_provider(value):
    raw = str(value or "").strip()
    for _ in range(2):
        if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in {"'", '"'}:
            raw = raw[1:-1].strip()

    lowered = raw.lower()
    if not lowered:
        return ""
    if lowered in {"codex"}:
        return "openai"
    if lowered in {"asicloud", "asi", "minimax"}:
        return "asicloud"
    if lowered in {"openai", "gpt"}:
        return "openai"
    if "codex" in lowered:
        return "openai"
    if "openai" in lowered:
        return "openai"
    if re.search(r"\basi(cloud)?\b|\bminimax\b", lowered):
        return "asicloud"
    return ""


def _resolve_provider(provider_value):
    env_provider = _normalize_provider(get_env_text("METTACLAW_PROVIDER", ""))
    if env_provider:
        return env_provider
    arg_provider = _normalize_provider(provider_value)
    if arg_provider:
        return arg_provider
    return "openai"


def _normalize_reasoning_effort(value):
    effort = str(value or "").strip()
    if len(effort) >= 2 and effort[0] == "[" and effort[-1] == "]":
        inner = effort[1:-1].strip()
        if len(inner) >= 2 and inner[0] == inner[-1] and inner[0] in {"'", '"'}:
            effort = inner[1:-1].strip()
    effort = effort.lower()
    if effort not in {"low", "medium", "high", "xhigh"}:
        return "medium"
    return effort


def _normalize_model_name(value, default="gpt-5.4"):
    model = str(value or "").strip()
    if len(model) >= 2 and model[0] == "[" and model[-1] == "]":
        inner = model[1:-1].strip()
        if len(inner) >= 2 and inner[0] == inner[-1] and inner[0] in {"'", '"'}:
            model = inner[1:-1].strip()
        elif inner:
            model = inner

    if len(model) >= 2 and model[0] == model[-1] and model[0] in {"'", '"'}:
        model = model[1:-1].strip()

    if not model:
        return default
    if model.lower() in {"llm", "model", "empty"}:
        return default
    if re.match(r"^[A-Za-z0-9][A-Za-z0-9._:-]*$", model):
        return model
    return default


def _parse_max_tokens(value, default=6000):
    try:
        parsed = int(str(value or "").strip())
        if parsed > 0:
            return parsed
    except Exception:
        pass
    return int(default)


def call_llm(prompt, model_name="", max_tokens=6000, effort="medium", provider=""):
    initialize_runtime()
    routed = orchestrate_call_llm(
        prompt=prompt,
        model_name=_normalize_model_name(model_name, default="gpt-5.4"),
        max_tokens=_parse_max_tokens(max_tokens, default=6000),
        effort=_normalize_reasoning_effort(effort),
        provider=_resolve_provider(provider),
    )
    if routed is not None:
        return str(routed or "")
    return '((send "LLM backend unavailable. Check provider and credentials."))'


def _consume_registration(authn, fallback_channel):
    if authn is None or not hasattr(authn, "consume_registration_event"):
        return "", ""
    try:
        user, channel = authn.consume_registration_event()
    except Exception:
        return "", ""
    user_name = str(user or "").strip()
    channel_name = _normalize_channel(channel) or _normalize_channel(fallback_channel)
    return user_name, channel_name


def _bootstrap_admin(user, channel):
    from . import orchestrator as _orchestrator

    user_name = str(user or "").strip()
    if not user_name:
        return False
    authz = _orchestrator._resolve_component(INTERFACE_AUTHZ)
    if authz is None or not hasattr(authz, "mutate"):
        return False
    try:
        ok, _ = authz.mutate(
            actor=user_name,
            channel=_normalize_channel(channel),
            action="bootstrap-secret-admin",
            role="trusted-admin",
            capability="",
            user=user_name,
        )
        return bool(ok)
    except Exception:
        return False


def filter_incoming_by_auth(raw_msg, source_channel):
    from . import orchestrator as _orchestrator

    if callable(raw_msg):
        try:
            raw_msg = raw_msg()
        except Exception:
            raw_msg = ""

    initialize_runtime()
    channel = _effective_channel(source_channel)
    authn = _orchestrator._resolve_component(INTERFACE_AUTHN)
    if authn is None or not hasattr(authn, "authenticate"):
        return str(raw_msg or "")

    try:
        result = authn.authenticate(str(raw_msg or ""), channel)
    except Exception:
        return ""

    accepted_payload = str(getattr(result, "accepted_payload", "") or "")
    user, reg_channel = _consume_registration(authn, channel)
    if user:
        _bootstrap_admin(user, reg_channel or channel)

    if accepted_payload and _orchestrator.intercept_policy_command(accepted_payload, channel):
        return ""
    return accepted_payload


def send_message(text, source_channel=""):
    initialize_runtime()
    return bool(dispatch_send_message(component_id="", text=text, source_channel=_effective_channel(source_channel)))


def capcfg_is_string(value):
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return False
    return True


def _capcfg_unwrap_scalar(value):
    raw = str(value if value is not None else "").strip()
    for _ in range(2):
        if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in {"'", '"'}:
            raw = raw[1:-1].strip()
    return raw


def capcfg_is_number(value):
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return True
    raw = _capcfg_unwrap_scalar(value)
    if not raw:
        return False
    try:
        float(raw)
        return True
    except Exception:
        return False


def capcfg_is_boolean(value):
    if isinstance(value, bool):
        return True
    raw = _capcfg_unwrap_scalar(value).lower()
    return raw in {"true", "false"}


def _capcfg_as_number(value):
    if isinstance(value, bool):
        raise ValueError("bool is not a numeric config value")
    if isinstance(value, (int, float)):
        return float(value)
    return float(_capcfg_unwrap_scalar(value))


def capcfg_number_gte(value, minimum):
    try:
        return _capcfg_as_number(value) >= _capcfg_as_number(minimum)
    except Exception:
        return False


def capcfg_number_lte(value, maximum):
    try:
        return _capcfg_as_number(value) <= _capcfg_as_number(maximum)
    except Exception:
        return False


def getDefault(interface_name, auto_load=True):
    return get_default(interface_name, auto_load=auto_load)


def setDefault(interface_name, component_id, validate=True, auto_load=True):
    return set_default(
        interface_name,
        component_id,
        validate=validate,
        auto_load=auto_load,
    )


__all__ = [
    "ALL_INTERFACES",
    "DEFAULT_COMPONENT_MODULES",
    "SUPPORTED_INTERFACE_MAJORS",
    "ComponentDescriptor",
    "ComponentNotFoundError",
    "ComponentRegistrationError",
    "ComponentRegistry",
    "RegisteredComponent",
    "initialize_runtime",
    "is_registry_mode",
    "orchestrate_call_llm",
    "orchestrate_execute_skill_command",
    "orchestrate_get_skills_text",
    "orchestrate_intercept_policy_command",
    "orchestrate_normalize_skill_output",
    "orchestrate_memory_query",
    "orchestrate_memory_remember",
    "orchestrate_search",
    "dispatch_init_channels",
    "dispatch_receive_and_filter",
    "dispatch_send_message",
    "dispatch_component",
    "dispatch_default",
    "dispatch_search",
    "orchestrate_policy_mutate",
    "orchestrate_policy_show",
    "orchestrate_send_message",
    "get_default",
    "set_default",
    "getDefault",
    "setDefault",
    "get_global_registry",
    "load_components",
    "balance_parentheses",
    "get_env_text",
    "get_prompt_text",
    "build_context_text",
    "get_skills_text",
    "execute_skill_command",
    "normalize_skill_output",
    "policy_show",
    "policy_mutate",
    "memory_remember",
    "memory_query",
    "call_llm",
    "filter_incoming_by_auth",
    "send_message",
    "capcfg_is_string",
    "capcfg_is_number",
    "capcfg_is_boolean",
    "capcfg_number_gte",
    "capcfg_number_lte",
    "normalize_received_message",
    "SKILL_FALLBACK_SENTINEL",
    "receive_and_filter",
    "register_component",
    "reset_runtime_state",
    "reset_global_registry",
    "runtime_mode",
]
