"""Capability registration/query registry shared by enforcement and management."""

import threading

_CAPABILITY_LOCK = threading.Lock()
_CAPABILITIES = {}


def _normalize_name(name):
    return str(name or "").strip().lower()


def register_capability(name, description="", side_effecting=True):
    cap_name = _normalize_name(name)
    if not cap_name or cap_name == "*":
        return False
    with _CAPABILITY_LOCK:
        existing = _CAPABILITIES.get(cap_name) or {}
        desc = str(description or existing.get("description") or cap_name)
        _CAPABILITIES[cap_name] = {
            "description": desc,
            "side_effecting": bool(side_effecting),
        }
    return True


def get_capability(name):
    cap_name = _normalize_name(name)
    if not cap_name:
        return None
    with _CAPABILITY_LOCK:
        entry = _CAPABILITIES.get(cap_name)
    if not entry:
        return None
    return {
        "name": cap_name,
        "description": str(entry.get("description") or cap_name),
        "side_effecting": bool(entry.get("side_effecting", True)),
    }


def list_capabilities():
    with _CAPABILITY_LOCK:
        return sorted(_CAPABILITIES.keys())


def iter_capabilities():
    with _CAPABILITY_LOCK:
        return [(name, dict(data or {})) for name, data in _CAPABILITIES.items()]


def capability(name, description="", side_effecting=True):
    def _decorator(fn):
        register_capability(name, description=description, side_effecting=side_effecting)
        return fn

    return _decorator
