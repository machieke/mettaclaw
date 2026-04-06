"""Communication channel registration/query registry."""

import threading

_COMMCHANNEL_LOCK = threading.Lock()
_COMMCHANNELS = {}


def _normalize_name(name):
    return str(name or "").strip().lower()


def register_commchannel(name, description="", module_name="", enabled=True):
    channel_name = _normalize_name(name)
    if not channel_name:
        return False
    with _COMMCHANNEL_LOCK:
        existing = _COMMCHANNELS.get(channel_name) or {}
        desc = str(description or existing.get("description") or channel_name)
        module = str(module_name or existing.get("module_name") or "").strip()
        _COMMCHANNELS[channel_name] = {
            "description": desc,
            "module_name": module,
            "enabled": bool(enabled),
        }
    return True


def get_commchannel(name):
    channel_name = _normalize_name(name)
    if not channel_name:
        return None
    with _COMMCHANNEL_LOCK:
        entry = _COMMCHANNELS.get(channel_name)
    if not entry:
        return None
    return {
        "name": channel_name,
        "description": str(entry.get("description") or channel_name),
        "module_name": str(entry.get("module_name") or ""),
        "enabled": bool(entry.get("enabled", True)),
    }


def list_commchannels():
    with _COMMCHANNEL_LOCK:
        return sorted(_COMMCHANNELS.keys())


def iter_commchannels():
    with _COMMCHANNEL_LOCK:
        return [(name, dict(data or {})) for name, data in _COMMCHANNELS.items()]


def commchannel(name, description="", module_name="", enabled=True):
    def _decorator(fn):
        register_commchannel(
            name,
            description=description,
            module_name=module_name,
            enabled=enabled,
        )
        return fn

    return _decorator
