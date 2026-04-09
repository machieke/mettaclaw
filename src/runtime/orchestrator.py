"""Runtime orchestrator facade for registry-mode component execution."""

import json
import os
import re
import shlex
import threading

from capability_types.authz_v1 import AuthZDecision
from capability_types.llm_v1 import LLMRequest
from capability_types.skill_v1 import SkillCall, SkillResult
from .defaults import get_default
from .interfaces import (
    INTERFACE_AUTHN,
    INTERFACE_AUTHZ,
    INTERFACE_COMMCHANNEL,
    INTERFACE_LLM,
    INTERFACE_MEMORY,
    INTERFACE_SEARCH,
    INTERFACE_SKILL,
    normalize_interface_name,
)
from .loader import load_components
from .registry import ComponentNotFoundError, get_global_registry
from .versioning import parse_semver

from . import policy_enforcement

_ORCHESTRATOR_LOCK = threading.Lock()
_ORCHESTRATOR_READY = False
_ORCHESTRATOR_ERRORS = {}
_COMPONENT_CACHE = {}
_POLICY_COMMAND_HEAD_RE = re.compile(r"^\s*policy\b", re.IGNORECASE)
_LLM_ATOM_WRAPPER_RE = re.compile(r"^(?:Atom|Symbol)\((.+)\)$", re.IGNORECASE)


def runtime_mode():
    return "registry"


def is_registry_mode():
    return True


def _component_env_key(interface_name):
    iface = normalize_interface_name(interface_name)
    return f"METTACLAW_{iface.upper()}_COMPONENT"


def reset_runtime_state():
    global _ORCHESTRATOR_READY, _ORCHESTRATOR_ERRORS, _COMPONENT_CACHE
    with _ORCHESTRATOR_LOCK:
        _ORCHESTRATOR_READY = False
        _ORCHESTRATOR_ERRORS = {}
        _COMPONENT_CACHE = {}


def initialize(force_reload=False):
    global _ORCHESTRATOR_READY, _ORCHESTRATOR_ERRORS
    with _ORCHESTRATOR_LOCK:
        if _ORCHESTRATOR_READY and not force_reload:
            return True
        _, errors = load_components(strict=False, force_reload=force_reload)
        _ORCHESTRATOR_ERRORS = dict(errors or {})
        _ORCHESTRATOR_READY = True

    authn = _resolve_component(INTERFACE_AUTHN)
    if authn is not None and hasattr(authn, "bootstrap"):
        try:
            authn.bootstrap()
        except Exception:
            pass
    return True


def loader_errors():
    with _ORCHESTRATOR_LOCK:
        return dict(_ORCHESTRATOR_ERRORS)


def _resolve_component(interface_name, component_id=""):
    iface = normalize_interface_name(interface_name)
    explicit_component = str(component_id or "").strip().lower()
    env_component = str(os.getenv(_component_env_key(iface), "") or "").strip().lower()
    target_component = explicit_component or env_component
    cache_key = f"{iface}:{target_component or '*'}"
    with _ORCHESTRATOR_LOCK:
        if cache_key in _COMPONENT_CACHE:
            return _COMPONENT_CACHE.get(cache_key)

    registry = get_global_registry()
    try:
        entry = registry.resolve(iface, component_id=target_component if target_component else "")
    except ComponentNotFoundError:
        return None
    try:
        instance = entry.create()
    except Exception:
        return None

    with _ORCHESTRATOR_LOCK:
        _COMPONENT_CACHE[cache_key] = instance
    return instance


def _normalize_component_token(value):
    raw = str(value or "").strip()
    for _ in range(2):
        if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in {"'", '"'}:
            raw = raw[1:-1].strip()
    wrapped = _LLM_ATOM_WRAPPER_RE.match(raw)
    if wrapped:
        raw = wrapped.group(1).strip()
        if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in {"'", '"'}:
            raw = raw[1:-1].strip()
    return str(raw or "").strip().lower()


def _resolve_llm_component_id(provider_hint):
    token = _normalize_component_token(os.getenv("METTACLAW_PROVIDER", ""))
    if not token:
        token = _normalize_component_token(provider_hint)
    if not token:
        return ""

    registry = get_global_registry()
    for entry in registry.list_components(interface_name=INTERFACE_LLM, api_major=1):
        descriptor = getattr(entry, "descriptor", None)
        if descriptor is None:
            continue
        component_id = _normalize_component_token(getattr(descriptor, "component_id", ""))
        if token == component_id:
            return component_id

        metadata = dict(getattr(descriptor, "metadata", {}) or {})
        aliases = list(metadata.get("provider_aliases", []) or [])
        for alias in aliases:
            if token == _normalize_component_token(alias):
                return component_id
    return token


def _ensure_active_channel(source_channel):
    from .dispatch.commchannel import get_active_channel, set_active_channel

    channel = str(source_channel or "").strip().lower()
    if not channel:
        channel = str(get_active_channel() or "").strip().lower()
    if not channel:
        channel = str(os.getenv("METTACLAW_COMMCHANNEL", "") or "").strip().lower()
    if not channel:
        channel = str(get_default(INTERFACE_COMMCHANNEL, auto_load=True) or "").strip().lower()
    if channel:
        set_active_channel(channel)
    return str(channel or "").strip().lower()


def _balance_parentheses(text):
    value = str(text or "")
    depth = 0
    in_string = False
    escaped = False
    for ch in value:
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
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth < 0:
                return value
    if depth > 0:
        value = value + (")" * depth)
    return value


def _shorten_text(text, max_chars):
    compact = " ".join(str(text or "").split())
    try:
        limit = int(str(max_chars).strip())
    except Exception:
        limit = 280
    if limit <= 0:
        limit = 280
    if len(compact) <= limit:
        return compact
    if limit <= 3:
        return compact[:limit]
    return compact[: limit - 3] + "..."


def _resolved_max_send_chars(max_send_chars=None):
    try:
        parsed = int(str(max_send_chars).strip()) if max_send_chars not in (None, "") else None
    except Exception:
        parsed = None
    if parsed is None or parsed <= 0:
        try:
            parsed = int(str(os.getenv("METTACLAW_MAX_SEND_CHARS", "280")).strip())
        except Exception:
            parsed = 280
    return parsed if parsed > 0 else 280


def _policy_actor_and_channel(user_msg):
    actor = "unknown"
    text = str(user_msg or "").strip()
    if ": " in text:
        head = text.split(": ", 1)[0].strip()
        if head and " " not in head:
            actor = head
    return actor, _ensure_active_channel("")


def _split_sender_and_text(msg):
    text = str(msg or "").strip()
    if ": " in text:
        head, tail = text.split(": ", 1)
        if head and " " not in head:
            return head.strip(), tail.strip()
    return "", text


def _policy_decide_for_actor(capability_name, actor, channel, target=""):
    authz = _resolve_component(INTERFACE_AUTHZ)
    if authz is None or not hasattr(authz, "decide"):
        return AuthZDecision(
            capability=str(capability_name or "").strip().lower() or "unknown",
            allowed=False,
            role="unknown",
            reason="authz component unavailable",
        )
    try:
        decision = authz.decide(
            str(capability_name or ""),
            actor=str(actor or ""),
            channel=str(channel or ""),
            target=str(target or ""),
        )
        return AuthZDecision(
            capability=str(getattr(decision, "capability", capability_name) or "").strip().lower(),
            allowed=bool(getattr(decision, "allowed", False)),
            role=str(getattr(decision, "role", "unknown") or "unknown"),
            reason=str(getattr(decision, "reason", "denied") or "denied"),
        )
    except Exception:
        return AuthZDecision(
            capability=str(capability_name or "").strip().lower() or "unknown",
            allowed=False,
            role="unknown",
            reason="authz decision failed",
        )


def _dispatch_to_channel(channel, msg):
    target = _ensure_active_channel(channel)
    commchannel = _resolve_component(INTERFACE_COMMCHANNEL)
    if commchannel is not None and hasattr(commchannel, "send"):
        try:
            if hasattr(commchannel, "start"):
                commchannel.start()
        except Exception:
            pass
        try:
            sent = commchannel.send(str(msg or ""))
            if isinstance(sent, bool):
                return sent
            return True
        except Exception:
            pass
    return False


def _parse_policy_command_text(command_text):
    text = str(command_text or "").strip()
    if not text or _POLICY_COMMAND_HEAD_RE.match(text) is None:
        return None

    try:
        tokens = shlex.split(text)
    except Exception:
        tokens = text.split()
    if not tokens:
        return {"error": "empty command"}
    if str(tokens[0] or "").strip().lower() != "policy":
        return None

    args = list(tokens[1:])
    lower = [str(token or "").strip().lower() for token in args]
    if not args:
        return {"action": "show"}

    if lower[0] == "show":
        return {"action": "show"}

    if lower[0] in {"allow", "deny", "unallow", "undeny"}:
        if len(args) < 3:
            return {"error": f"usage: policy {lower[0]} <role> <capability>"}
        return {"action": lower[0], "role": args[1], "capability": args[2]}

    if lower[0] in {"set-role", "role"}:
        if len(args) < 3:
            return {"error": "usage: policy set-role <user> <role>"}
        return {"action": "set-role", "user": args[1], "role": args[2]}

    if lower[0] in {"unset-role", "unrole"}:
        if len(args) < 2:
            return {"error": "usage: policy unset-role <user>"}
        return {"action": "unset-role", "user": args[1]}

    if lower[0] in {"set-role-admin", "unset-role-admin", "set-policy-admin", "unset-policy-admin"}:
        if len(args) < 3:
            return {"error": f"usage: policy {lower[0]} <target_role> <admin_role>"}
        return {"action": lower[0], "role": args[1], "capability": args[2]}

    if lower[0] == "renounce-role" or (lower[0] == "renounce" and len(lower) >= 2 and lower[1] == "role"):
        return {"action": "renounce-role"}

    if lower[0] == "set" and len(lower) >= 2:
        if lower[1] == "role":
            if len(args) < 4:
                return {"error": "usage: policy set role <user> <role>"}
            return {"action": "set-role", "user": args[2], "role": args[3]}
        if lower[1] in {"role-admin", "policy-admin"}:
            if len(args) < 4:
                return {"error": f"usage: policy set {lower[1]} <target_role> <admin_role>"}
            return {"action": f"set-{lower[1]}", "role": args[2], "capability": args[3]}
        return {"error": "unknown set command"}

    if lower[0] == "unset" and len(lower) >= 2:
        if lower[1] == "role":
            if len(args) < 3:
                return {"error": "usage: policy unset role <user>"}
            return {"action": "unset-role", "user": args[2]}
        if lower[1] in {"role-admin", "policy-admin"}:
            if len(args) < 4:
                return {"error": f"usage: policy unset {lower[1]} <target_role> <admin_role>"}
            return {"action": f"unset-{lower[1]}", "role": args[2], "capability": args[3]}
        return {"error": "unknown unset command"}

    return {"error": f"unknown policy command: {' '.join(args)}"}


def _policy_command_capability_name(command):
    if not isinstance(command, dict):
        return ""
    action = str(command.get("action") or "").strip().lower()
    mapping = {
        "show": "policy-show",
        "allow": "policy-allow",
        "deny": "policy-deny",
        "unallow": "policy-unallow",
        "undeny": "policy-undeny",
        "set-role": "policy-set-role",
        "unset-role": "policy-unset-role",
        "set-role-admin": "policy-set-role-admin",
        "unset-role-admin": "policy-unset-role-admin",
        "set-policy-admin": "policy-set-policy-admin",
        "unset-policy-admin": "policy-unset-policy-admin",
        "renounce-role": "policy-renounce-role",
    }
    if action:
        return mapping.get(action, "")
    if "error" in command:
        return "policy-show"
    return ""


def _execute_policy_command(command, user_msg, parsed_max):
    if "error" in command:
        return _shorten_text(f"Policy command invalid: {command['error']}", parsed_max)
    if command.get("action") == "show":
        shown = policy_show(user_msg=user_msg, max_send_chars=parsed_max)
        if shown is not None:
            return shown
        return _shorten_text("Policy show unavailable.", parsed_max)
    mutated = policy_mutate(
        action=command.get("action", ""),
        role=command.get("role", ""),
        capability=command.get("capability", ""),
        user=command.get("user", ""),
        user_msg=user_msg,
        max_send_chars=parsed_max,
    )
    if mutated is not None:
        return mutated
    return _shorten_text("Policy mutate unavailable.", parsed_max)


def _ordered_skill_component_ids():
    forced = str(os.getenv(_component_env_key(INTERFACE_SKILL), "") or "").strip().lower()
    if forced:
        return [forced]

    registry = get_global_registry()
    entries = registry.list_components(interface_name=INTERFACE_SKILL, api_major=1)

    def _priority(entry):
        raw = (getattr(entry, "descriptor", None) and (entry.descriptor.metadata or {}).get("priority", 0)) or 0
        try:
            return int(str(raw).strip())
        except Exception:
            return 0

    ordered = sorted(
        entries,
        key=lambda entry: (
            _priority(entry),
            parse_semver(str(getattr(entry.descriptor, "api_version", "1.0.0") or "1.0.0")),
            str(getattr(entry.descriptor, "component_id", "") or "").strip().lower(),
        ),
        reverse=True,
    )
    ids = []
    seen = set()
    for entry in ordered:
        component_id = str(getattr(entry.descriptor, "component_id", "") or "").strip().lower()
        if not component_id or component_id in seen:
            continue
        seen.add(component_id)
        ids.append(component_id)
    return ids


def _skill_providers():
    providers = []
    for component_id in _ordered_skill_component_ids():
        provider = _resolve_component(INTERFACE_SKILL, component_id=component_id)
        if provider is None:
            continue
        if not hasattr(provider, "list_skills") or not hasattr(provider, "invoke"):
            continue
        providers.append(provider)
    return providers


def _skill_descriptors():
    out = []
    seen = set()
    for provider in _skill_providers():
        try:
            listed = provider.list_skills()
        except Exception:
            continue
        if not isinstance(listed, (list, tuple)):
            continue
        for item in listed:
            name = str(getattr(item, "name", "") or "").strip().lower()
            if not name or name in seen:
                continue
            seen.add(name)
            out.append(item)
    return out


def _skill_provider_and_descriptor(skill_name):
    target = str(skill_name or "").strip().lower()
    if not target:
        return None, None
    for provider in _skill_providers():
        try:
            listed = provider.list_skills()
        except Exception:
            continue
        if not isinstance(listed, (list, tuple)):
            continue
        for item in listed:
            name = str(getattr(item, "name", "") or "").strip().lower()
            if name == target:
                return provider, item
    return None, None


def _registered_skill_names():
    names = set()
    for item in _skill_descriptors():
        name = str(getattr(item, "name", "") or "").strip().lower()
        if name:
            names.add(name)
    return names


def _enforce_registered_skills(skill_text, max_send_chars):
    text = str(skill_text or "").strip()
    if not text or policy_enforcement is None:
        return text
    names = _registered_skill_names()
    if not names:
        return text
    commands = policy_enforcement.extract_top_level_skill_commands(text)
    if not commands:
        return text

    allowed = []
    dropped = []
    for command in commands:
        skill_name = policy_enforcement.skill_capability_name(command)
        if not skill_name:
            continue
        if skill_name in names:
            allowed.append(command)
        else:
            dropped.append(skill_name)

    if not dropped:
        return text

    if "send" in names:
        for skill_name in sorted(set(dropped))[:2]:
            warning = _shorten_text(
                f"Skill '{skill_name}' is not registered in active skill interface.",
                max_send_chars,
            )
            allowed.append(f"(send {json.dumps(warning, ensure_ascii=False)})")

    if not allowed:
        return "()"
    return f"({' '.join(allowed)})"


def _parse_skill_command(command_text):
    text = str(command_text or "").strip()
    if not text or not (text.startswith("(") and text.endswith(")")):
        return "", []
    inner = text[1:-1].strip()
    if not inner:
        return "", []
    try:
        tokens = shlex.split(inner)
    except Exception:
        tokens = inner.split()
    if not tokens:
        return "", []
    name = str(tokens[0] or "").strip().lower()
    args = [str(arg or "") for arg in tokens[1:]]
    return name, args


def execute_skill_command(command_text, user_msg="", source_channel=""):
    """Registry-mode skill execution through the active skill provider.

    Returns:
      - str skill result when handled in registry mode
      - None when fallback should use legacy eval path
    """
    if not is_registry_mode():
        return None

    initialize()
    name, args = _parse_skill_command(command_text)
    if not name:
        return None

    skill_provider, matched_descriptor = _skill_provider_and_descriptor(name)
    if skill_provider is None:
        return None

    requested_channel = _ensure_active_channel(source_channel)
    actor, parsed_channel = _policy_actor_and_channel(user_msg)
    effective_channel = parsed_channel or requested_channel

    required_capability = ""
    required_capability = str(getattr(matched_descriptor, "required_capability", "") or "").strip().lower()
    if matched_descriptor is not None:
        descriptor_args = list(getattr(matched_descriptor, "args", []) or [])
        required_names = [str(getattr(arg, "name", "") or "").strip() for arg in descriptor_args if bool(getattr(arg, "required", True))]
        if len(args) < len(required_names):
            if required_names:
                expected = ", ".join(arg_name for arg_name in required_names if arg_name)
                suffix = f" ({expected})" if expected else ""
            else:
                suffix = ""
            return _shorten_text(
                f"Invalid arguments for skill '{name}': expected at least {len(required_names)} arg(s){suffix}.",
                _resolved_max_send_chars(None),
            )

    if required_capability:
        decision = _policy_decide_for_actor(
            required_capability,
            actor=actor,
            channel=effective_channel,
            target=str(command_text or ""),
        )
        if not decision.allowed:
            return _policy_denied_reply(
                decision,
                _resolved_max_send_chars(None),
                actor=actor,
            )

    context = {
        "command_text": str(command_text or ""),
        "user_msg": str(user_msg or ""),
        "source_channel": str(effective_channel or ""),
        "actor": str(actor or ""),
    }
    try:
        result = skill_provider.invoke(
            SkillCall(
                name=name,
                args=args,
                metadata={"command_text": str(command_text or "")},
            ),
            context=context,
        )
    except Exception:
        return None
    if result is None:
        return None

    metadata = getattr(result, "metadata", {}) or {}
    if isinstance(metadata, dict) and bool(metadata.get("fallback")):
        return None

    output = getattr(result, "output", result)
    if output is None:
        return ""
    return str(output)


def _policy_denied_reply(decision, max_send_chars, actor="unknown"):
    actor_name = str(actor or "").strip() or "unknown"
    capability = str(getattr(decision, "capability", "") or "unknown")
    role = str(getattr(decision, "role", "") or "unknown")
    reason = str(getattr(decision, "reason", "") or "denied")
    text = (
        f"Policy denied capability '{capability}' for user '{actor_name}' "
        f"with role '{role}' ({reason})."
    )
    return _shorten_text(text, max_send_chars)


def receive_and_filter(source_channel):
    """Registry-mode receive/auth compatibility wrapper.

    Returns:
      - str payload when successfully processed (including "")
      - None when registry mode is disabled or when fallback should use legacy path
    """
    if not is_registry_mode():
        return None

    from .dispatch.commchannel import receive_and_filter as dispatch_receive_and_filter

    return dispatch_receive_and_filter(component_id="", source_channel=source_channel)


def intercept_policy_command(user_msg="", source_channel="", max_send_chars=None):
    """Registry-mode policy command interception and feedback dispatch."""
    if not is_registry_mode():
        return False

    parsed_max = _resolved_max_send_chars(max_send_chars)
    sender, payload = _split_sender_and_text(user_msg)
    command = _parse_policy_command_text(payload)
    if command is None:
        return False

    channel = _ensure_active_channel(source_channel)
    actor, active_channel = _policy_actor_and_channel(user_msg if sender else payload)

    command_capability = _policy_command_capability_name(command)
    if command_capability:
        decision = _policy_decide_for_actor(command_capability, actor, active_channel, target=payload)
        if decision.allowed:
            response = _execute_policy_command(command, user_msg=user_msg, parsed_max=parsed_max)
        else:
            response = _policy_denied_reply(decision, parsed_max, actor=actor)
    else:
        response = _execute_policy_command(command, user_msg=user_msg, parsed_max=parsed_max)

    send_decision = _policy_decide_for_actor("send", actor, active_channel, target="policy-command-feedback")
    if send_decision.allowed:
        _dispatch_to_channel(active_channel, response)
    else:
        denied = _policy_denied_reply(send_decision, parsed_max, actor=actor)
        _dispatch_to_channel(active_channel, denied)
    return True


def send_message(text, source_channel=""):
    """Registry-mode outbound channel compatibility wrapper.

    Returns:
      - bool when handled in registry mode
      - None when fallback should use legacy behavior
    """
    if not is_registry_mode():
        return None

    from .dispatch.commchannel import send_message as dispatch_send_message

    return dispatch_send_message(component_id="", text=text, source_channel=source_channel)


def call_llm(prompt, model_name="", max_tokens=6000, effort="medium", provider=""):
    """Registry-mode LLM invocation.

    Returns:
      - str output when handled in registry mode
      - None when fallback should use legacy behavior
    """
    if not is_registry_mode():
        return None

    initialize()
    forced_component = str(os.getenv(_component_env_key(INTERFACE_LLM), "") or "").strip().lower()
    provider_component_id = _resolve_llm_component_id(provider)

    llm = None
    if forced_component:
        llm = _resolve_component(INTERFACE_LLM)
    else:
        llm = _resolve_component(INTERFACE_LLM, component_id=provider_component_id)
        if llm is None:
            llm = _resolve_component(INTERFACE_LLM)
    if llm is None or not hasattr(llm, "generate"):
        return None
    try:
        request = LLMRequest(
            prompt=str(prompt or ""),
            model=str(model_name or "gpt-5.4"),
            max_output_tokens=int(max_tokens),
            reasoning_effort=str(effort or "medium"),
            metadata={"provider": str(provider_component_id or "")},
        )
        response = llm.generate(request)
        return str(getattr(response, "text", response) or "")
    except Exception:
        return None


def memory_remember(content, time_text=""):
    """Registry-mode memory write.

    Returns:
      - str identifier when handled in registry mode
      - None when fallback should use legacy behavior
    """
    if not is_registry_mode():
        return None

    initialize()
    memory = _resolve_component(INTERFACE_MEMORY)
    if memory is None or not hasattr(memory, "remember"):
        return None
    try:
        return str(memory.remember(str(content or ""), str(time_text or "")))
    except Exception:
        return None


def memory_query(query_text, k=20):
    """Registry-mode memory query.

    Returns:
      - str query output when handled in registry mode
      - None when fallback should use legacy behavior
    """
    if not is_registry_mode():
        return None

    initialize()
    memory = _resolve_component(INTERFACE_MEMORY)
    if memory is None or not hasattr(memory, "query_text"):
        return None
    try:
        limit = int(str(k or "").strip())
    except Exception:
        limit = 20
    if limit <= 0:
        limit = 20
    try:
        return str(memory.query_text(str(query_text or ""), limit))
    except Exception:
        return None


def search(query_text, max_results=10, component_id=""):
    """Registry-mode search query compatibility wrapper.

    Returns:
      - str search output when handled in registry mode
      - None when fallback should use legacy behavior
    """
    from .dispatch.search import dispatch_search

    return dispatch_search(
        component_id=component_id,
        query_text=query_text,
        max_results=max_results,
    )


def normalize_skill_output(s, user_msg="", msg_new=False, max_send_chars=None):
    """Registry-mode skill-output normalization and AuthZ enforcement.

    Returns:
      - str normalized output when handled in registry mode
      - None when fallback should use legacy behavior
    """
    if not is_registry_mode():
        return None
    if policy_enforcement is None:
        return None

    initialize()
    authz = _resolve_component(INTERFACE_AUTHZ)
    if authz is None or not hasattr(authz, "decide"):
        return None

    parsed_max = _resolved_max_send_chars(max_send_chars)
    normalized = _balance_parentheses(str(s or ""))

    def _decide(capability_name, actor, channel, target=""):
        return authz.decide(
            str(capability_name or ""),
            actor=str(actor or ""),
            channel=str(channel or ""),
            target=str(target or ""),
        )

    try:
        policy_checked = policy_enforcement.enforce_capability_policy(
            normalized,
            user_msg,
            parsed_max,
            actor_and_channel_fn=_policy_actor_and_channel,
            policy_decide_for_actor_fn=_decide,
            policy_denied_reply_fn=_policy_denied_reply,
            json_quote_fn=lambda text: json.dumps(str(text), ensure_ascii=False),
        )
        return _enforce_registered_skills(policy_checked, parsed_max)
    except Exception:
        return None


def policy_show(user_msg="", max_send_chars=None):
    """Registry-mode policy summary path.

    Returns:
      - str policy summary when handled in registry mode
      - None when fallback should use legacy behavior
    """
    if not is_registry_mode():
        return None
    initialize()
    authz = _resolve_component(INTERFACE_AUTHZ)
    if authz is None or not hasattr(authz, "describe_policy"):
        return None
    actor, channel = _policy_actor_and_channel(user_msg)
    parsed_max = _resolved_max_send_chars(max_send_chars)
    try:
        summary = authz.describe_policy(actor=actor, channel=channel)
    except Exception:
        return None
    return _shorten_text(summary, parsed_max)


def policy_mutate(action, role="", capability="", user="", user_msg="", max_send_chars=None):
    """Registry-mode policy mutation path.

    Returns:
      - str policy mutation feedback when handled in registry mode
      - None when fallback should use legacy behavior
    """
    if not is_registry_mode():
        return None
    initialize()
    authz = _resolve_component(INTERFACE_AUTHZ)
    if authz is None or not hasattr(authz, "mutate"):
        return None
    actor, channel = _policy_actor_and_channel(user_msg)
    parsed_max = _resolved_max_send_chars(max_send_chars)
    try:
        ok, info = authz.mutate(
            actor=str(actor or ""),
            channel=str(channel or ""),
            action=str(action or "").strip().lower(),
            role=str(role or "").strip().lower(),
            capability=str(capability or "").strip().lower(),
            user=str(user or "").strip().lower(),
        )
    except Exception:
        return None
    prefix = "Policy updated: " if ok else "Policy update denied: "
    return _shorten_text(prefix + str(info), parsed_max)


def get_skills_text():
    """Registry-mode skill catalog renderer for LLM prompt context.

    Returns:
      - str skill catalog when handled in registry mode
      - None when fallback should use legacy behavior
    """
    if not is_registry_mode():
        return None
    initialize()
    skills = _skill_descriptors()
    if not skills:
        return None

    lines = []
    for item in skills:
        name = str(getattr(item, "name", "") or "").strip()
        if not name:
            continue
        description = str(getattr(item, "description", "") or "").strip()
        args = list(getattr(item, "args", []) or [])
        if args:
            arg_names = [str(getattr(arg, "name", "") or "").strip() for arg in args]
            arg_names = [arg for arg in arg_names if arg]
            suffix = f"({', '.join(arg_names)})" if arg_names else ""
        else:
            suffix = ""
        capability = str(getattr(item, "required_capability", "") or "").strip()
        cap_text = f" capability={capability}" if capability else ""
        if description:
            lines.append(f"- {name}{suffix}: {description}{cap_text}")
        else:
            lines.append(f"- {name}{suffix}{cap_text}")
    rendered = "\n".join(lines).strip()
    return rendered if rendered else None
