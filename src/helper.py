"""Integration helpers that bridge MeTTa loop calls with auth and capability runtimes."""

import os
import re
import sys
from datetime import datetime

try:
    import auth_runtime
except Exception:
    here = os.path.dirname(__file__)
    if here and here not in sys.path:
        sys.path.append(here)
    import auth_runtime

try:
    import capabilities_runtime
except Exception:
    here = os.path.dirname(__file__)
    if here and here not in sys.path:
        sys.path.append(here)
    import capabilities_runtime

try:
    from runtime import orchestrator as runtime_orchestrator
except Exception:
    runtime_orchestrator = None

TS_RE = re.compile(r'^\("(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})"')

_LEGACY_SKILLS_TEXT = "\n".join(
    [
        '- Remember a particular string such as skills and memories: (remember "text")',
        '- Query long-term embedding memory for skills and memories with short phrases only: (query "text")',
        '- Episodes searches history for episodes around a timestamp: (episodes "YYYY-MM-DD HH:MM:SS")',
        '- Pin short-term working memory item: (pin "text")',
        '- Execute shell command: (shell "command")',
        '- Read file to string: (read-file "path")',
        '- Write string to file: (write-file "path" "content")',
        '- Append line to file: (append-file "path" "content")',
        '- Send message to user: (send "text")',
        '- Search the web: (search "query")',
        '- Show current policy summary: (policy-show)',
        '- Allow capability for role: (policy-allow "role" "capability")',
        '- Deny capability for role: (policy-deny "role" "capability")',
        '- Remove dynamic allow for role/capability: (policy-unallow "role" "capability")',
        '- Remove dynamic deny for role/capability: (policy-undeny "role" "capability")',
        '- Set user role in active channel: (policy-set-role "user" "role")',
        '- Unset user role in active channel: (policy-unset-role "user")',
        '- Set role-admin role for a target role: (policy-set-role-admin "target_role" "admin_role")',
        '- Unset role-admin role for a target role: (policy-unset-role-admin "target_role" "admin_role")',
        '- Set policy-admin role for a target role: (policy-set-policy-admin "target_role" "admin_role")',
        '- Unset policy-admin role for a target role: (policy-unset-policy-admin "target_role" "admin_role")',
        '- Renounce your own dynamic role in this channel: (policy-renounce-role)',
        '- Execute MeTTa expression: (metta "sexpression")',
    ]
)
SKILL_FALLBACK_SENTINEL = "__FALLBACK_EVAL__"


def extract_timestamp(line):
    m = TS_RE.search(line)
    if not m:
        return None
    try:
        return datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def around_time(needle_time_str, k):
    filename = os.getenv("METTACLAW_HISTORY_PATH", "repos/mettaclaw/memory/history.metta")
    target = datetime.strptime(needle_time_str, "%Y-%m-%d %H:%M:%S")
    best_lineno = None
    best_diff = None
    buffer = []
    best_idx = None

    with open(filename, "r", encoding="utf-8", errors="replace") as handle:
        for lineno, line in enumerate(handle, 1):
            buffer.append((lineno, line))
            ts = extract_timestamp(line)
            if ts is None:
                continue
            diff = abs((ts - target).total_seconds())
            if best_diff is None or diff < best_diff:
                best_diff = diff
                best_lineno = lineno
                best_idx = len(buffer) - 1

    if best_lineno is None:
        return ""

    start = max(0, best_idx - k)
    end = min(len(buffer), best_idx + k + 1)
    out = ""
    for lineno, line in buffer[start:end]:
        out += f"{lineno}:{line}"
    return out


def balance_parentheses(s):
    return capabilities_runtime.balance_parentheses(s)


def get_env_text(name, default=""):
    return capabilities_runtime.get_env_text(name, default)


def set_active_commchannel(name):
    return capabilities_runtime.set_active_commchannel(name)


def get_active_commchannel_name():
    return capabilities_runtime.get_active_commchannel_name()


def announce_auth_notice(channel):
    return bool(auth_runtime.announce_auth_notice(channel))


def get_skills_text():
    if runtime_orchestrator is not None and runtime_orchestrator.is_registry_mode():
        routed = runtime_orchestrator.get_skills_text()
        if routed not in (None, ""):
            return str(routed)
    return _LEGACY_SKILLS_TEXT


def filter_incoming_by_auth(raw_msg, source_channel):
    if callable(raw_msg):
        try:
            raw_msg = raw_msg()
        except Exception:
            raw_msg = ""
    channel = capabilities_runtime._normalize_commchannel(source_channel)
    if channel:
        capabilities_runtime.set_active_commchannel(channel)
    filtered = auth_runtime.filter_incoming_by_auth(raw_msg, source_channel)
    user, reg_channel = auth_runtime.consume_registration_event()
    capabilities_runtime.sync_policy_bootstrap_admin(user, reg_channel)
    if filtered:
        if runtime_orchestrator is not None and runtime_orchestrator.is_registry_mode():
            consumed = runtime_orchestrator.intercept_policy_command(filtered, source_channel)
            if consumed:
                return ""
        if capabilities_runtime.intercept_policy_command(filtered, source_channel):
            return ""
    return filtered


def _receive_from_channel(source_channel):
    channel = capabilities_runtime._normalize_commchannel(source_channel)
    if not channel:
        channel = capabilities_runtime.get_active_commchannel_name()
    if channel:
        capabilities_runtime.set_active_commchannel(channel)

    entry = capabilities_runtime.commchannel_registry.get_commchannel(channel) or {}
    module_name = str(entry.get("module_name") or channel).strip()
    if not module_name:
        return ""
    backend = capabilities_runtime._load_channel_backend(module_name)
    if backend is None or not hasattr(backend, "getLastMessage"):
        return ""
    try:
        return str(backend.getLastMessage() or "")
    except Exception:
        return ""


def receive_and_filter(source_channel):
    if runtime_orchestrator is not None and runtime_orchestrator.is_registry_mode():
        routed = runtime_orchestrator.receive_and_filter(source_channel)
        if routed is not None:
            return str(routed or "")

    channel = capabilities_runtime._normalize_commchannel(source_channel)
    if not channel:
        channel = capabilities_runtime.get_active_commchannel_name()
    raw = _receive_from_channel(channel)
    return filter_incoming_by_auth(raw, channel)


def send_message(text, source_channel=""):
    channel = capabilities_runtime._normalize_commchannel(source_channel)
    if not channel:
        channel = capabilities_runtime.get_active_commchannel_name()
    if channel:
        capabilities_runtime.set_active_commchannel(channel)

    if runtime_orchestrator is not None and runtime_orchestrator.is_registry_mode():
        routed = runtime_orchestrator.send_message(text, source_channel=channel)
        if routed is not None:
            return bool(routed)

    return bool(capabilities_runtime._dispatch_to_channel(channel, str(text or "")))


def execute_skill_command(command_text, user_msg="", source_channel=""):
    channel = capabilities_runtime._normalize_commchannel(source_channel)
    if not channel:
        channel = capabilities_runtime.get_active_commchannel_name()
    if channel:
        capabilities_runtime.set_active_commchannel(channel)

    if runtime_orchestrator is not None and runtime_orchestrator.is_registry_mode():
        routed = runtime_orchestrator.execute_skill_command(
            command_text=command_text,
            user_msg=user_msg,
            source_channel=channel,
        )
        if routed is not None:
            return str(routed or "")

    return SKILL_FALLBACK_SENTINEL


def normalize_skill_output(s, user_msg="", msg_new=False, max_send_chars=None):
    if runtime_orchestrator is not None and runtime_orchestrator.is_registry_mode():
        routed = runtime_orchestrator.normalize_skill_output(
            s,
            user_msg=user_msg,
            msg_new=msg_new,
            max_send_chars=max_send_chars,
        )
        if routed is not None:
            return str(routed or "")

    return capabilities_runtime.normalize_skill_output(
        s,
        user_msg=user_msg,
        msg_new=msg_new,
        max_send_chars=max_send_chars,
    )


def policy_show(user_msg="", max_send_chars=None):
    if runtime_orchestrator is not None and runtime_orchestrator.is_registry_mode():
        routed = runtime_orchestrator.policy_show(
            user_msg=user_msg,
            max_send_chars=max_send_chars,
        )
        if routed is not None:
            return str(routed or "")

    return capabilities_runtime.policy_show(
        user_msg=user_msg,
        max_send_chars=max_send_chars,
    )


def policy_mutate(action, role="", capability="", user="", user_msg="", max_send_chars=None):
    if runtime_orchestrator is not None and runtime_orchestrator.is_registry_mode():
        routed = runtime_orchestrator.policy_mutate(
            action=action,
            role=role,
            capability=capability,
            user=user,
            user_msg=user_msg,
            max_send_chars=max_send_chars,
        )
        if routed is not None:
            return str(routed or "")

    return capabilities_runtime.policy_mutate(
        action=action,
        role=role,
        capability=capability,
        user=user,
        user_msg=user_msg,
        max_send_chars=max_send_chars,
    )


def _import_repo_module(module_name):
    try:
        return __import__(module_name)
    except Exception:
        repo_root = os.path.dirname(os.path.dirname(__file__))
        if repo_root and repo_root not in sys.path:
            sys.path.append(repo_root)
        return __import__(module_name)


def memory_remember(content, time_text=""):
    if runtime_orchestrator is not None and runtime_orchestrator.is_registry_mode():
        routed = runtime_orchestrator.memory_remember(content, time_text=time_text)
        if routed is not None:
            return str(routed or "")

    store = _import_repo_module("memory_store")
    return store.remember_text(str(content or ""), str(time_text or ""))


def memory_query(query_text, k=20):
    if runtime_orchestrator is not None and runtime_orchestrator.is_registry_mode():
        routed = runtime_orchestrator.memory_query(query_text, k=k)
        if routed is not None:
            return str(routed or "")

    store = _import_repo_module("memory_store")
    return store.query_text(str(query_text or ""), k)


def _normalize_provider(value):
    raw = str(value or "").strip()
    # MeTTa atoms may arrive with wrapping quotes; normalize those first.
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
    if runtime_orchestrator is not None and runtime_orchestrator.is_registry_mode():
        routed = runtime_orchestrator.call_llm(
            prompt=prompt,
            model_name=model_name,
            max_tokens=max_tokens,
            effort=effort,
            provider=provider,
        )
        if routed is not None:
            return str(routed or "")

    provider_name = _resolve_provider(provider)
    model = _normalize_model_name(model_name, default="gpt-5.4")
    reasoning = _normalize_reasoning_effort(effort)
    text = str(prompt or "")
    try:
        if provider_name == "asicloud":
            asicloud = _import_repo_module("lib_llm_asicloud")
            return asicloud.useMiniMax(text)

        import openai

        client = openai.OpenAI(api_key=str(os.getenv("OPENAI_API_KEY", "") or ""))
        response = client.responses.create(
            model=model,
            input=text,
            max_output_tokens=_parse_max_tokens(max_tokens, default=6000),
            reasoning={"effort": reasoning},
        )
        return str(getattr(response, "output_text", "") or "")
    except Exception as exc:
        print(f"[llm] provider={provider_name} error={exc.__class__.__name__}", flush=True)
        return '((send "LLM backend unavailable. Check provider and credentials."))'


def _configure_auth_runtime():
    auth_runtime.configure(
        is_true_fn=capabilities_runtime._is_true,
        int_env_fn=capabilities_runtime._int_env,
        decode_special_tokens_fn=capabilities_runtime._decode_special_tokens,
        extract_user_parts_fn=capabilities_runtime._extract_user_parts,
        split_sender_and_text_fn=capabilities_runtime._split_sender_and_text,
        normalize_commchannel_fn=capabilities_runtime._normalize_commchannel,
        get_active_commchannel_fn=capabilities_runtime._get_active_commchannel,
        dispatch_to_channel_fn=capabilities_runtime._dispatch_to_channel,
    )


try:
    capabilities_runtime.initialize()
except Exception as exc:
    print(f"[policy] configure failed: {exc}", flush=True)

try:
    _configure_auth_runtime()
except Exception as exc:
    print(f"[auth] configure failed: {exc}", flush=True)

try:
    auth_runtime.bootstrap_auth_state()
except Exception:
    pass
