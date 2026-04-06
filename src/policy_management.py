"""Policy command parsing and mutation handlers registered via regex patterns."""

import re

import capability_registry
import policy_registry

_MODULE_NAME = "policy_management"

_POLICY_SHOW_RE = re.compile(r"^\s*policy\s+show\s*\??\s*$", re.IGNORECASE)
_POLICY_RULE_RE = re.compile(
    r"^\s*policy\s+(allow|deny|unallow|undeny)\s+([a-z0-9_./-]+)\s+([a-z0-9_./*-]+)\s*$",
    re.IGNORECASE,
)
_POLICY_ROLE_RE = re.compile(r"^\s*policy\s+role\s+([a-z0-9_.-]+)\s+([a-z0-9_./-]+)\s*$", re.IGNORECASE)
_POLICY_UNROLE_RE = re.compile(r"^\s*policy\s+unrole\s+([a-z0-9_.-]+)\s*$", re.IGNORECASE)
_POLICY_SET_ROLE_ADMIN_RE = re.compile(
    r"^\s*policy\s+set-role-admin\s+([a-z0-9_./-]+)\s+([a-z0-9_./-]+)\s*$",
    re.IGNORECASE,
)
_POLICY_UNSET_ROLE_ADMIN_RE = re.compile(
    r"^\s*policy\s+unset-role-admin\s+([a-z0-9_./-]+)\s+([a-z0-9_./-]+)\s*$",
    re.IGNORECASE,
)
_POLICY_SET_POLICY_ADMIN_RE = re.compile(
    r"^\s*policy\s+set-policy-admin\s+([a-z0-9_./*-]+)\s+([a-z0-9_./-]+)\s*$",
    re.IGNORECASE,
)
_POLICY_UNSET_POLICY_ADMIN_RE = re.compile(
    r"^\s*policy\s+unset-policy-admin\s+([a-z0-9_./*-]+)\s+([a-z0-9_./-]+)\s*$",
    re.IGNORECASE,
)
_POLICY_GRANT_USER_RE = re.compile(r"^\s*grant(?:\s+user)?\s+([a-z0-9_.-]+)\s+([a-z0-9_./-]+)\s*$", re.IGNORECASE)
_POLICY_REVOKE_USER_RE = re.compile(r"^\s*revoke(?:\s+user)?\s+([a-z0-9_.-]+)\s*$", re.IGNORECASE)
_POLICY_GRANT_CAP_RE = re.compile(r"^\s*grant\s+role\s+([a-z0-9_./-]+)\s+([a-z0-9_./*-]+)\s*$", re.IGNORECASE)
_POLICY_REVOKE_CAP_RE = re.compile(r"^\s*revoke\s+role\s+([a-z0-9_./-]+)\s+([a-z0-9_./*-]+)\s*$", re.IGNORECASE)
_POLICY_RENOUNCE_ROLE_RE = re.compile(r"^\s*(?:policy\s+)?renounce\s+role\s*$", re.IGNORECASE)


def _capability(name, description, side_effecting=True):
    return capability_registry.capability(name, description=description, side_effecting=side_effecting)


def _policy(pattern):
    return policy_registry.policy(pattern, module=_MODULE_NAME)


def _ctx_value(context, key):
    value = (context or {}).get(key)
    if callable(value):
        return value
    raise ValueError(f"missing required context callback: {key}")


def _policy_reply_cmd(ok, info, max_send_chars, *, context):
    shorten_text_fn = _ctx_value(context, "shorten_text_fn")
    json_quote_fn = _ctx_value(context, "json_quote_fn")
    prefix = "Policy updated: " if ok else "Policy update denied: "
    text = shorten_text_fn(prefix + str(info), max_send_chars)
    return f"(send {json_quote_fn(text)})"


def _policy_mutation_reply(engine, actor, channel, action, max_send_chars, *, context, role="", capability="", user=""):
    ok, info = engine.mutate_dynamic_policy(
        actor=actor,
        channel=channel,
        action=action,
        role=role,
        capability=capability,
        user=user,
    )
    return _policy_reply_cmd(ok, info, max_send_chars, context=context)


def _normalize_name(value):
    return str(value or "").strip().lower()


@_capability("policy.show", "Show policy summary", side_effecting=False)
@_policy(_POLICY_SHOW_RE)
def _handle_policy_show(match, actor, channel, engine, max_send_chars, context):
    shorten_text_fn = _ctx_value(context, "shorten_text_fn")
    json_quote_fn = _ctx_value(context, "json_quote_fn")
    summary = engine.describe_policy(actor=actor, channel=channel)
    return f"(send {json_quote_fn(shorten_text_fn(summary, max_send_chars))})"


@_capability("policy.renounce-role", "Renounce your dynamic role in the active channel")
@_policy(_POLICY_RENOUNCE_ROLE_RE)
def _handle_policy_renounce_role(match, actor, channel, engine, max_send_chars, context):
    return _policy_mutation_reply(engine, actor, channel, "renounce-role", max_send_chars, context=context)


@_capability("policy.set-policy-admin", "Grant a role the ability to mutate a target role's policies")
@_policy(_POLICY_SET_POLICY_ADMIN_RE)
def _handle_set_policy_admin(match, actor, channel, engine, max_send_chars, context):
    return _policy_mutation_reply(
        engine,
        actor,
        channel,
        "set-policy-admin",
        max_send_chars,
        context=context,
        role=_normalize_name(match.group(1)),
        capability=_normalize_name(match.group(2)),
    )


@_capability("policy.unset-policy-admin", "Revoke a role's policy-admin rights for a target role")
@_policy(_POLICY_UNSET_POLICY_ADMIN_RE)
def _handle_unset_policy_admin(match, actor, channel, engine, max_send_chars, context):
    return _policy_mutation_reply(
        engine,
        actor,
        channel,
        "unset-policy-admin",
        max_send_chars,
        context=context,
        role=_normalize_name(match.group(1)),
        capability=_normalize_name(match.group(2)),
    )


@_capability("policy.set-role-admin", "Grant a role the ability to mutate membership of a target role")
@_policy(_POLICY_SET_ROLE_ADMIN_RE)
def _handle_set_role_admin(match, actor, channel, engine, max_send_chars, context):
    return _policy_mutation_reply(
        engine,
        actor,
        channel,
        "set-role-admin",
        max_send_chars,
        context=context,
        role=_normalize_name(match.group(1)),
        capability=_normalize_name(match.group(2)),
    )


@_capability("policy.unset-role-admin", "Revoke role-admin rights for a target role")
@_policy(_POLICY_UNSET_ROLE_ADMIN_RE)
def _handle_unset_role_admin(match, actor, channel, engine, max_send_chars, context):
    return _policy_mutation_reply(
        engine,
        actor,
        channel,
        "unset-role-admin",
        max_send_chars,
        context=context,
        role=_normalize_name(match.group(1)),
        capability=_normalize_name(match.group(2)),
    )


@_capability("policy.allow", "Allow a capability for a role dynamically")
@_policy(_POLICY_GRANT_CAP_RE)
def _handle_grant_cap(match, actor, channel, engine, max_send_chars, context):
    register_capability_fn = _ctx_value(context, "register_capability_fn")
    capability_name = _normalize_name(match.group(2))
    if capability_name and capability_name != "*":
        register_capability_fn(capability_name)
    return _policy_mutation_reply(
        engine,
        actor,
        channel,
        "allow",
        max_send_chars,
        context=context,
        role=_normalize_name(match.group(1)),
        capability=capability_name,
    )


@_capability("policy.unallow", "Revoke a dynamically allowed capability for a role")
@_policy(_POLICY_REVOKE_CAP_RE)
def _handle_revoke_cap(match, actor, channel, engine, max_send_chars, context):
    register_capability_fn = _ctx_value(context, "register_capability_fn")
    capability_name = _normalize_name(match.group(2))
    if capability_name and capability_name != "*":
        register_capability_fn(capability_name)
    return _policy_mutation_reply(
        engine,
        actor,
        channel,
        "unallow",
        max_send_chars,
        context=context,
        role=_normalize_name(match.group(1)),
        capability=capability_name,
    )


@_capability("policy.set-role", "Assign a role to a user in the active channel")
@_policy(_POLICY_GRANT_USER_RE)
def _handle_grant_user(match, actor, channel, engine, max_send_chars, context):
    return _policy_mutation_reply(
        engine,
        actor,
        channel,
        "set-role",
        max_send_chars,
        context=context,
        user=_normalize_name(match.group(1)),
        role=_normalize_name(match.group(2)),
    )


@_capability("policy.unset-role", "Remove a user's role in the active channel")
@_policy(_POLICY_REVOKE_USER_RE)
def _handle_revoke_user(match, actor, channel, engine, max_send_chars, context):
    return _policy_mutation_reply(
        engine,
        actor,
        channel,
        "unset-role",
        max_send_chars,
        context=context,
        user=_normalize_name(match.group(1)),
    )


@_capability("policy.rule", "Policy command for allow/deny/unallow/undeny")
@_policy(_POLICY_RULE_RE)
def _handle_rule(match, actor, channel, engine, max_send_chars, context):
    register_capability_fn = _ctx_value(context, "register_capability_fn")
    action = _normalize_name(match.group(1))
    capability_name = _normalize_name(match.group(3))
    if capability_name and capability_name != "*":
        register_capability_fn(capability_name)
    return _policy_mutation_reply(
        engine,
        actor,
        channel,
        action,
        max_send_chars,
        context=context,
        role=_normalize_name(match.group(2)),
        capability=capability_name,
    )


@_capability("policy.role", "Policy command for set-role")
@_policy(_POLICY_ROLE_RE)
def _handle_role(match, actor, channel, engine, max_send_chars, context):
    return _policy_mutation_reply(
        engine,
        actor,
        channel,
        "set-role",
        max_send_chars,
        context=context,
        user=_normalize_name(match.group(1)),
        role=_normalize_name(match.group(2)),
    )


@_capability("policy.unrole", "Policy command for unset-role")
@_policy(_POLICY_UNROLE_RE)
def _handle_unrole(match, actor, channel, engine, max_send_chars, context):
    return _policy_mutation_reply(
        engine,
        actor,
        channel,
        "unset-role",
        max_send_chars,
        context=context,
        user=_normalize_name(match.group(1)),
    )


def dispatch_policy_commands(
    user_msg,
    max_send_chars,
    *,
    engine,
    extract_user_parts_fn,
    split_sender_and_text_fn,
    decode_special_tokens_fn,
    get_active_commchannel_fn,
    register_capability_fn,
    shorten_text_fn,
    json_quote_fn,
):
    text = str(user_msg or "").strip()
    if not text:
        return None

    context = {
        "register_capability_fn": register_capability_fn,
        "shorten_text_fn": shorten_text_fn,
        "json_quote_fn": json_quote_fn,
    }

    replies = []
    for part in extract_user_parts_fn(text):
        sender, body = split_sender_and_text_fn(part)
        actor = str(sender or "").strip() or "unknown"
        channel = get_active_commchannel_fn()
        message = decode_special_tokens_fn(body).strip()
        if not message:
            continue

        for entry, match in policy_registry.match_policies(message, module=_MODULE_NAME):
            handler = entry.get("handler")
            if not callable(handler):
                continue
            reply = handler(
                match,
                actor=actor,
                channel=channel,
                engine=engine,
                max_send_chars=max_send_chars,
                context=context,
            )
            if reply:
                replies.append(reply)
            break

        if len(replies) >= 3:
            break

    if not replies:
        return None
    return f"({' '.join(replies[:3])})"


def list_command_patterns():
    return policy_registry.list_policies(module=_MODULE_NAME)
