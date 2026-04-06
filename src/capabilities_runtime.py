"""Capabilities runtime orchestration: engine lifecycle, channel context, and dispatch."""

import json
import os
import sys
import threading

try:
    import capability_policy
except Exception:
    here = os.path.dirname(__file__)
    if here and here not in sys.path:
        sys.path.append(here)
    import capability_policy

try:
    import capability_registry
except Exception:
    here = os.path.dirname(__file__)
    if here and here not in sys.path:
        sys.path.append(here)
    import capability_registry

try:
    import commchannel_registry
except Exception:
    here = os.path.dirname(__file__)
    if here and here not in sys.path:
        sys.path.append(here)
    import commchannel_registry

try:
    import policy_enforcement
except Exception:
    here = os.path.dirname(__file__)
    if here and here not in sys.path:
        sys.path.append(here)
    import policy_enforcement

try:
    import policy_management
except Exception:
    here = os.path.dirname(__file__)
    if here and here not in sys.path:
        sys.path.append(here)
    import policy_management

_ACTIVE_COMMCHANNEL_LOCK = threading.Lock()
_ACTIVE_COMMCHANNEL = str(os.getenv("METTACLAW_COMMCHANNEL", "irc") or "").strip().lower()

_CAPABILITY_POLICY_LOCK = threading.Lock()
_CAPABILITY_POLICY_READY = False
_CAPABILITY_POLICY_ENGINE = None
_CAPABILITY_POLICY_SIGNATURE = None


def _is_true(value):
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _int_env(name, default):
    raw = str(os.getenv(name, str(default)) or "").strip()
    try:
        return int(raw)
    except Exception:
        return int(default)


def _json_quote(text):
    return json.dumps(str(text), ensure_ascii=False)


def _shorten_text(text, max_chars):
    compact = " ".join(str(text or "").split())
    if len(compact) <= max_chars:
        return compact
    if max_chars <= 3:
        return compact[:max_chars]
    return compact[: max_chars - 3] + "..."


def _decode_special_tokens(text):
    return (
        str(text or "")
        .replace("_apostrophe_", "'")
        .replace("_quote_", '"')
        .replace("_newline_", "\n")
    )


def _extract_user_parts(user_msg):
    text = str(user_msg or "").strip()
    if not text:
        return []
    parts = [p.strip() for p in text.split(" | ") if p.strip()]
    return parts if parts else [text]


def _split_sender_and_text(msg):
    text = str(msg or "").strip()
    if ": " in text:
        head, tail = text.split(": ", 1)
        if head and " " not in head:
            return head.strip(), tail.strip()
    return "", text


def balance_parentheses(s):
    s = _decode_special_tokens(s).strip()
    left = 0
    while left < len(s) and s[left] == '(':
        left += 1
    right = 0
    while right < len(s) and s[len(s) - 1 - right] == ')':
        right += 1
    core = s[left : len(s) - right if right else len(s)].strip()
    return f"(({core}))"


def _normalize_commchannel(name):
    channel = str(name or "").strip().lower()
    if not channel:
        return ""
    entry = commchannel_registry.get_commchannel(channel)
    if entry and bool(entry.get("enabled", True)):
        return channel
    return ""


def _set_active_commchannel(name):
    normalized = _normalize_commchannel(name)
    if not normalized:
        return False
    global _ACTIVE_COMMCHANNEL
    with _ACTIVE_COMMCHANNEL_LOCK:
        _ACTIVE_COMMCHANNEL = normalized
    return True


def _get_active_commchannel():
    global _ACTIVE_COMMCHANNEL
    with _ACTIVE_COMMCHANNEL_LOCK:
        normalized = _normalize_commchannel(_ACTIVE_COMMCHANNEL)
        if not normalized:
            normalized = _normalize_commchannel(os.getenv("METTACLAW_COMMCHANNEL", "irc")) or _normalize_commchannel("irc")
        if not normalized:
            for candidate in commchannel_registry.list_commchannels():
                if _normalize_commchannel(candidate):
                    normalized = candidate
                    break
        if not normalized:
            normalized = "irc"
            _ACTIVE_COMMCHANNEL = normalized
        else:
            _ACTIVE_COMMCHANNEL = normalized
        return normalized


def set_active_commchannel(name):
    return _set_active_commchannel(name)


def get_active_commchannel_name():
    return _get_active_commchannel()


def get_env_text(name, default=""):
    return str(os.getenv(str(name), str(default)) or "").strip()


def _load_channel_backend(module_name):
    try:
        return __import__(module_name)
    except Exception:
        pass
    here = os.path.dirname(__file__)
    channels_dir = os.path.join(os.path.dirname(here), "channels")
    if channels_dir and channels_dir not in sys.path:
        sys.path.append(channels_dir)
    try:
        return __import__(module_name)
    except Exception:
        return None


def _discover_commchannel_backends():
    here = os.path.dirname(__file__)
    channels_dir = os.path.join(os.path.dirname(here), "channels")
    try:
        entries = os.listdir(channels_dir)
    except Exception:
        entries = []
    for entry in entries:
        filename = str(entry or "").strip()
        if not filename.endswith(".py") or filename.startswith("_"):
            continue
        module_name = filename[:-3]
        if not module_name:
            continue
        _load_channel_backend(module_name)


_discover_commchannel_backends()


def _dispatch_to_channel(channel, msg):
    target = _normalize_commchannel(channel)
    if not target:
        return False
    entry = commchannel_registry.get_commchannel(target) or {}
    module_name = str(entry.get("module_name") or target).strip()
    if not module_name:
        return False
    backend = _load_channel_backend(module_name)
    if backend is None or not hasattr(backend, "send_message"):
        return False
    try:
        backend.send_message(str(msg or ""))
        return True
    except Exception:
        return False


def _norm_capability_name(name):
    return str(name or "").strip().lower()


def _policy_config_signature():
    keys = (
        "CAPABILITY_STATIC_ROLES_PATH",
        "CAPABILITY_DYNAMIC_ROLES_PATH",
        "CAPABILITY_STATIC_POLICIES_PATH",
        "CAPABILITY_DYNAMIC_POLICIES_PATH",
    )
    return tuple(str(os.getenv(key, "") or "").strip() for key in keys)


def register_capability(name, description="", side_effecting=True):
    cap_name = _norm_capability_name(name)
    if not cap_name or cap_name == "*":
        return False

    if not capability_registry.register_capability(
        cap_name,
        description=description,
        side_effecting=side_effecting,
    ):
        return False

    try:
        engine = _ensure_capability_policy_ready()
        definition = capability_registry.get_capability(cap_name)
        if definition:
            engine.register_capability(
                capability_policy.CapabilityDefinition(
                    name=definition["name"],
                    description=str(definition.get("description") or definition["name"]),
                    side_effecting=bool(definition.get("side_effecting", True)),
                )
            )
    except Exception:
        pass

    return True


def list_registered_capabilities():
    return capability_registry.list_capabilities()


def get_registered_capability(name):
    return capability_registry.get_capability(name)


def _ensure_capability_policy_ready():
    global _CAPABILITY_POLICY_READY, _CAPABILITY_POLICY_ENGINE, _CAPABILITY_POLICY_SIGNATURE
    signature = _policy_config_signature()
    with _CAPABILITY_POLICY_LOCK:
        if (
            _CAPABILITY_POLICY_READY
            and _CAPABILITY_POLICY_ENGINE is not None
            and _CAPABILITY_POLICY_SIGNATURE == signature
        ):
            return _CAPABILITY_POLICY_ENGINE

        if hasattr(capability_policy, "reset_engine"):
            capability_policy.reset_engine()

        engine = capability_policy.get_engine()
        for name, definition in capability_registry.iter_capabilities():
            engine.register_capability(
                capability_policy.CapabilityDefinition(
                    name=name,
                    description=str((definition or {}).get("description") or name),
                    side_effecting=bool((definition or {}).get("side_effecting", True)),
                )
            )

        _CAPABILITY_POLICY_ENGINE = engine
        _CAPABILITY_POLICY_READY = True
        _CAPABILITY_POLICY_SIGNATURE = signature
        return engine


def _fallback_policy_actor(channel):
    if _normalize_commchannel(channel) == "irc":
        nick = str(os.getenv("IRC_USER", "") or "").strip()
        if nick:
            return nick
    return ""


def _policy_actor_and_channel(user_msg):
    sender = ""
    for part in _extract_user_parts(user_msg):
        who, _ = _split_sender_and_text(part)
        if who:
            sender = who
            break
    channel = _get_active_commchannel()
    actor = sender.strip() or _fallback_policy_actor(channel) or "unknown"
    return actor, channel


def _policy_decide_for_actor(capability_name, actor, channel, target=""):
    register_capability(capability_name)
    engine = _ensure_capability_policy_ready()
    return engine.decide(
        str(capability_name or ""),
        actor=str(actor or ""),
        channel=str(channel or ""),
        target=str(target or ""),
    )


def _policy_denied_reply(decision, max_send_chars, actor="unknown"):
    actor_name = str(actor or "").strip() or "unknown"
    text = (
        f"Policy denied capability '{decision.capability}' for user '{actor_name}' "
        f"with role '{decision.role}' ({decision.reason})."
    )
    return _shorten_text(text, max_send_chars)


def _policy_control_skill_from_user_message(user_msg, max_send_chars):
    engine = _ensure_capability_policy_ready()
    return policy_management.dispatch_policy_commands(
        user_msg,
        max_send_chars,
        engine=engine,
        extract_user_parts_fn=_extract_user_parts,
        split_sender_and_text_fn=_split_sender_and_text,
        decode_special_tokens_fn=_decode_special_tokens,
        get_active_commchannel_fn=_get_active_commchannel,
        register_capability_fn=register_capability,
        shorten_text_fn=_shorten_text,
        json_quote_fn=_json_quote,
    )


def _enforce_capability_policy(skill_text, user_msg="", max_send_chars=280):
    return policy_enforcement.enforce_capability_policy(
        skill_text,
        user_msg,
        max_send_chars,
        actor_and_channel_fn=_policy_actor_and_channel,
        policy_decide_for_actor_fn=_policy_decide_for_actor,
        policy_denied_reply_fn=_policy_denied_reply,
        json_quote_fn=_json_quote,
    )


def sync_policy_bootstrap_admin(user, channel):
    user_name = str(user or "").strip()
    channel_name = _normalize_commchannel(channel)
    if not user_name or not channel_name:
        return
    try:
        engine = _ensure_capability_policy_ready()
        engine.mutate_dynamic_policy(
            actor=user_name,
            channel=channel_name,
            action="bootstrap-secret-admin",
            user=user_name,
            role="trusted-admin",
        )
    except Exception:
        pass


def normalize_skill_output(s, user_msg="", msg_new=False, max_send_chars=None):
    try:
        parsed_max = int(str(max_send_chars).strip()) if max_send_chars not in (None, "") else None
    except Exception:
        parsed_max = None
    if parsed_max is None or parsed_max <= 0:
        parsed_max = _int_env("METTACLAW_MAX_SEND_CHARS", 280)

    if _is_true(msg_new):
        policy_cmd = _policy_control_skill_from_user_message(user_msg, parsed_max)
        if policy_cmd is not None:
            return policy_cmd

    normalized = balance_parentheses(str(s or ""))
    return _enforce_capability_policy(normalized, user_msg=user_msg, max_send_chars=parsed_max)


def initialize():
    try:
        _ensure_capability_policy_ready()
    except Exception as exc:
        print(f"[policy] configure failed: {exc}", flush=True)


initialize()
