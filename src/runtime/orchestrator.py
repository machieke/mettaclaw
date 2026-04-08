"""Runtime orchestrator facade for registry-mode component execution."""

import json
import os
import re
import shlex
import threading

from .contracts.authz_v1 import AuthZDecision
from .contracts.llm_v1 import LLMRequest
from .contracts.skill_v1 import SkillCall, SkillResult
from .interfaces import (
    INTERFACE_AUTHN,
    INTERFACE_AUTHZ,
    INTERFACE_COMMCHANNEL,
    INTERFACE_LLM,
    INTERFACE_MEMORY,
    INTERFACE_SKILL,
    normalize_interface_name,
)
from .loader import load_components
from .registry import ComponentNotFoundError, get_global_registry

try:
    import capabilities_runtime
except Exception:
    capabilities_runtime = None

try:
    import auth_runtime
except Exception:
    auth_runtime = None

try:
    import policy_enforcement
except Exception:
    policy_enforcement = None

_ORCHESTRATOR_LOCK = threading.Lock()
_ORCHESTRATOR_READY = False
_ORCHESTRATOR_ERRORS = {}
_COMPONENT_CACHE = {}
_POLICY_COMMAND_HEAD_RE = re.compile(r"^\s*policy\b", re.IGNORECASE)


def runtime_mode():
    return str(os.getenv("METTACLAW_RUNTIME_MODE", "legacy") or "").strip().lower()


def is_registry_mode():
    return runtime_mode() == "registry"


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
    if not is_registry_mode():
        return False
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


def _resolve_component(interface_name):
    iface = normalize_interface_name(interface_name)
    with _ORCHESTRATOR_LOCK:
        if iface in _COMPONENT_CACHE:
            return _COMPONENT_CACHE.get(iface)

    registry = get_global_registry()
    preferred = str(os.getenv(_component_env_key(iface), "") or "").strip().lower()
    try:
        entry = registry.resolve(iface, component_id=preferred if preferred else "")
    except ComponentNotFoundError:
        return None
    try:
        instance = entry.create()
    except Exception:
        return None

    with _ORCHESTRATOR_LOCK:
        _COMPONENT_CACHE[iface] = instance
    return instance


def _ensure_active_channel(source_channel):
    if capabilities_runtime is None:
        return str(source_channel or "").strip().lower()
    channel = capabilities_runtime._normalize_commchannel(source_channel)
    if not channel:
        channel = capabilities_runtime.get_active_commchannel_name()
    if channel:
        capabilities_runtime.set_active_commchannel(channel)
    return str(channel or "").strip().lower()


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
    if capabilities_runtime is not None and hasattr(capabilities_runtime, "_policy_actor_and_channel"):
        try:
            return capabilities_runtime._policy_actor_and_channel(user_msg)
        except Exception:
            pass
    actor = "unknown"
    text = str(user_msg or "").strip()
    if ": " in text:
        head = text.split(": ", 1)[0].strip()
        if head and " " not in head:
            actor = head
    return actor, _ensure_active_channel("")


def _split_sender_and_text(msg):
    if capabilities_runtime is not None and hasattr(capabilities_runtime, "_split_sender_and_text"):
        try:
            return capabilities_runtime._split_sender_and_text(msg)
        except Exception:
            pass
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
    if capabilities_runtime is not None and hasattr(capabilities_runtime, "_dispatch_to_channel"):
        try:
            return bool(capabilities_runtime._dispatch_to_channel(target, msg))
        except Exception:
            return False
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
        if capabilities_runtime is not None and hasattr(capabilities_runtime, "policy_show"):
            return capabilities_runtime.policy_show(user_msg=user_msg, max_send_chars=parsed_max)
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
    if capabilities_runtime is not None and hasattr(capabilities_runtime, "policy_mutate"):
        return capabilities_runtime.policy_mutate(
            action=command.get("action", ""),
            role=command.get("role", ""),
            capability=command.get("capability", ""),
            user=command.get("user", ""),
            user_msg=user_msg,
            max_send_chars=parsed_max,
        )
    return _shorten_text("Policy mutate unavailable.", parsed_max)


def _skill_descriptors():
    skill_provider = _resolve_component(INTERFACE_SKILL)
    if skill_provider is None or not hasattr(skill_provider, "list_skills"):
        return []
    try:
        listed = skill_provider.list_skills()
    except Exception:
        return []
    if not isinstance(listed, (list, tuple)):
        return []
    return list(listed)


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
    skill_provider = _resolve_component(INTERFACE_SKILL)
    if skill_provider is None or not hasattr(skill_provider, "invoke"):
        return None

    name, args = _parse_skill_command(command_text)
    if not name:
        return None

    requested_channel = _ensure_active_channel(source_channel)
    actor, parsed_channel = _policy_actor_and_channel(user_msg)
    effective_channel = parsed_channel or requested_channel

    required_capability = ""
    matched_descriptor = None
    for item in _skill_descriptors():
        item_name = str(getattr(item, "name", "") or "").strip().lower()
        if item_name == name:
            matched_descriptor = item
            required_capability = str(getattr(item, "required_capability", "") or "").strip().lower()
            break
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
    """Registry-mode receive/auth flow.

    Returns:
      - str payload when successfully processed (including "")
      - None when registry mode is disabled or when fallback should use legacy path
    """
    if not is_registry_mode():
        return None

    initialize()
    channel = _ensure_active_channel(source_channel)
    commchannel = _resolve_component(INTERFACE_COMMCHANNEL)
    authn = _resolve_component(INTERFACE_AUTHN)
    if commchannel is None or authn is None:
        return None

    try:
        if hasattr(commchannel, "start"):
            commchannel.start()
    except Exception:
        pass

    try:
        polled = commchannel.poll()
    except Exception:
        return None

    messages = []
    if isinstance(polled, (list, tuple)):
        messages = [str(msg or "").strip() for msg in polled if str(msg or "").strip()]
    elif polled not in (None, ""):
        messages = [str(polled).strip()]
    if not messages:
        return ""

    raw_payload = " | ".join(messages)
    try:
        authn_result = authn.authenticate(raw_payload, channel)
    except Exception:
        return None
    accepted_payload = str(getattr(authn_result, "accepted_payload", "") or "")
    if not accepted_payload:
        return ""

    if auth_runtime is not None and capabilities_runtime is not None:
        try:
            user, reg_channel = auth_runtime.consume_registration_event()
            capabilities_runtime.sync_policy_bootstrap_admin(user, reg_channel)
        except Exception:
            pass

    try:
        if intercept_policy_command(accepted_payload, channel):
            return ""
    except Exception:
        return None

    return accepted_payload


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
    """Registry-mode outbound channel dispatch.

    Returns:
      - bool when handled in registry mode
      - None when fallback should use legacy behavior
    """
    if not is_registry_mode():
        return None
    initialize()
    channel = _ensure_active_channel(source_channel)
    try:
        return bool(_dispatch_to_channel(channel, str(text or "")))
    except Exception:
        return None


def call_llm(prompt, model_name="", max_tokens=6000, effort="medium", provider=""):
    """Registry-mode LLM invocation.

    Returns:
      - str output when handled in registry mode
      - None when fallback should use legacy behavior
    """
    if not is_registry_mode():
        return None

    initialize()
    llm = _resolve_component(INTERFACE_LLM)
    if llm is None or not hasattr(llm, "generate"):
        return None
    try:
        request = LLMRequest(
            prompt=str(prompt or ""),
            model=str(model_name or "gpt-5.4"),
            max_output_tokens=int(max_tokens),
            reasoning_effort=str(effort or "medium"),
            metadata={"provider": str(provider or "")},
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
    if capabilities_runtime is not None and hasattr(capabilities_runtime, "balance_parentheses"):
        normalized = capabilities_runtime.balance_parentheses(str(s or ""))
    else:
        normalized = str(s or "")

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
