"""Capability policy enforcement for generated skill output."""

import re

import policy_registry

_SKILL_START_RE = re.compile(
    r"^\s*\(\s*(\(\s*)?([a-z0-9_./-]+)\b",
    re.IGNORECASE,
)


@policy_registry.policy(_SKILL_START_RE, module="policy_enforcement", name="skill_output_start")
def _skill_output_pattern_marker(match, context=None):
    return None


def _balanced_parentheses(text):
    depth = 0
    in_string = False
    escaped = False
    for ch in str(text or ""):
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
                return False
    return depth == 0 and not in_string


def looks_like_skill_output(text):
    stripped = str(text or "").strip()
    if not stripped:
        return False
    if not stripped.startswith("(") or not stripped.endswith(")"):
        return False
    if not _balanced_parentheses(stripped):
        return False
    return _SKILL_START_RE.match(stripped) is not None


def extract_top_level_skill_commands(skill_text):
    text = str(skill_text or "").strip()
    if not text or not text.startswith("("):
        return []
    commands = []
    depth = 0
    start = None
    in_string = False
    escaped = False
    for idx, ch in enumerate(text):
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
            if depth == 2:
                start = idx
            continue
        if ch == ")":
            if depth == 2 and start is not None:
                commands.append(text[start : idx + 1])
                start = None
            depth -= 1
            if depth < 0:
                break
    return commands


def skill_capability_name(command_text):
    match = re.match(r"^\(\s*([^\s()]+)", str(command_text or "").strip())
    if match is None:
        return ""
    return str(match.group(1) or "").strip().lower()


def enforce_capability_policy(
    skill_text,
    user_msg,
    max_send_chars,
    *,
    actor_and_channel_fn,
    policy_decide_for_actor_fn,
    policy_denied_reply_fn,
    json_quote_fn,
):
    text = str(skill_text or "").strip()
    if not text:
        return text
    if not looks_like_skill_output(text):
        return text

    commands = extract_top_level_skill_commands(text)
    if not commands:
        return text

    actor, channel = actor_and_channel_fn(user_msg)
    allowed = []
    denied = []
    for command in commands:
        capability_name = skill_capability_name(command)
        if not capability_name:
            continue
        decision = policy_decide_for_actor_fn(capability_name, actor, channel, target=command)
        if decision.allowed:
            allowed.append(command)
        else:
            denied.append(decision)

    if not denied:
        return text

    send_decision = policy_decide_for_actor_fn("send", actor, channel, target="policy-denied-feedback")
    if send_decision.allowed:
        for decision in denied[:2]:
            reply = policy_denied_reply_fn(decision, max_send_chars, actor=actor)
            allowed.append(f"(send {json_quote_fn(reply)})")

    if not allowed:
        return "()"
    return f"({' '.join(allowed)})"
