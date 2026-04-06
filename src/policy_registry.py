"""Regex policy-command registry with module-scoped query and match helpers."""

import re
import threading

_POLICY_LOCK = threading.Lock()
_POLICIES = []


def _compile_pattern(pattern):
    if hasattr(pattern, "match"):
        return pattern
    return re.compile(str(pattern or ""), re.IGNORECASE)


def register_policy(pattern, handler, module="", name=""):
    compiled = _compile_pattern(pattern)
    module_name = str(module or "").strip()
    policy_name = str(name or getattr(handler, "__name__", "")).strip() or "unnamed"
    pattern_text = getattr(compiled, "pattern", str(compiled))
    entry = {
        "pattern": compiled,
        "handler": handler,
        "module": module_name,
        "name": policy_name,
    }
    with _POLICY_LOCK:
        for idx, existing in enumerate(_POLICIES):
            if (
                str(existing.get("module") or "") == module_name
                and str(existing.get("name") or "") == policy_name
                and getattr(existing.get("pattern"), "pattern", str(existing.get("pattern"))) == pattern_text
            ):
                _POLICIES[idx] = entry
                return entry
        _POLICIES.append(entry)
    return entry


def policy(pattern, module="", name=""):
    def _decorator(fn):
        register_policy(pattern, fn, module=module, name=name)
        return fn

    return _decorator


def iter_policies(module=""):
    mod = str(module or "").strip()
    with _POLICY_LOCK:
        entries = list(_POLICIES)
    if not mod:
        return entries
    return [entry for entry in entries if str(entry.get("module") or "").strip() == mod]


def list_policies(module=""):
    out = []
    for entry in iter_policies(module=module):
        pattern = entry.get("pattern")
        pattern_text = getattr(pattern, "pattern", str(pattern))
        out.append(
            {
                "module": str(entry.get("module") or ""),
                "name": str(entry.get("name") or ""),
                "pattern": str(pattern_text or ""),
            }
        )
    return out


def match_policies(text, module=""):
    msg = str(text or "")
    matches = []
    for entry in iter_policies(module=module):
        pattern = entry.get("pattern")
        if pattern is None:
            continue
        match = pattern.match(msg)
        if match is None:
            continue
        matches.append((entry, match))
    return matches
