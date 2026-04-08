"""Commchannel adapter using existing runtime channel dispatch utilities."""

import os
import sys

try:
    import capabilities_runtime
except Exception:
    here = os.path.dirname(__file__)
    src_dir = os.path.join(os.path.dirname(os.path.dirname(here)), "src")
    if src_dir and src_dir not in sys.path:
        sys.path.append(src_dir)
    import capabilities_runtime

try:
    import commchannel_registry
except Exception:
    here = os.path.dirname(__file__)
    src_dir = os.path.join(os.path.dirname(os.path.dirname(here)), "src")
    if src_dir and src_dir not in sys.path:
        sys.path.append(src_dir)
    import commchannel_registry

from runtime.registry import register_component


@register_component(
    interface="commchannel",
    component_id="runtime-dispatcher",
    api_version="1.0.0",
    description="Bridge adapter over existing commchannel registry/dispatch",
    metadata={"priority": 10},
)
class RuntimeDispatchCommChannelV1:
    component_id = "runtime-dispatcher"
    api_version = "1.0.0"

    def __init__(self, channel_name=""):
        self._channel_name = str(channel_name or "").strip().lower()

    def _active_channel(self):
        if self._channel_name and capabilities_runtime._normalize_commchannel(self._channel_name):
            return self._channel_name
        return str(capabilities_runtime.get_active_commchannel_name() or "").strip().lower()

    def start(self):
        channel = self._active_channel()
        if channel:
            capabilities_runtime.set_active_commchannel(channel)
        return True

    def stop(self):
        return True

    def poll(self):
        channel = self._active_channel()
        if not channel:
            return []
        entry = commchannel_registry.get_commchannel(channel) or {}
        module_name = str(entry.get("module_name") or channel).strip()
        if not module_name:
            return []
        backend = capabilities_runtime._load_channel_backend(module_name)
        if backend is None or not hasattr(backend, "getLastMessage"):
            return []
        try:
            raw = str(backend.getLastMessage() or "").strip()
        except Exception:
            return []
        if not raw:
            return []
        return [part.strip() for part in raw.split(" | ") if part.strip()]

    def send(self, text):
        channel = self._active_channel()
        if not channel:
            return False
        return bool(capabilities_runtime._dispatch_to_channel(channel, str(text or "")))
