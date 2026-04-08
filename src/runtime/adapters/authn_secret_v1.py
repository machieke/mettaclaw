"""AuthN adapter over existing one-time-secret auth runtime."""

import os
import sys

from runtime.contracts.authn_v1 import AuthNResult
from runtime.registry import register_component

try:
    import auth_runtime
except Exception:
    here = os.path.dirname(__file__)
    src_dir = os.path.join(os.path.dirname(os.path.dirname(here)), "src")
    if src_dir and src_dir not in sys.path:
        sys.path.append(src_dir)
    import auth_runtime


@register_component(
    interface="authn",
    component_id="one-time-secret",
    api_version="1.0.0",
    description="One-time-secret sender binding authentication adapter",
    metadata={"priority": 10},
)
class OneTimeSecretAuthNProviderV1:
    component_id = "one-time-secret"
    api_version = "1.0.0"

    def bootstrap(self):
        auth_runtime.bootstrap_auth_state()

    def authenticate(self, raw_msg, source_channel):
        payload = str(raw_msg or "")
        channel = str(source_channel or "")
        filtered = str(auth_runtime.filter_incoming_by_auth(payload, channel) or "")
        actor = ""
        if filtered and hasattr(auth_runtime, "_split_sender_and_text"):
            try:
                first = filtered.split(" | ", 1)[0]
                actor, _ = auth_runtime._split_sender_and_text(first)
            except Exception:
                actor = ""
        authenticated = False
        if hasattr(auth_runtime, "_registered_sender"):
            try:
                authenticated = bool(str(auth_runtime._registered_sender() or "").strip())
            except Exception:
                authenticated = False
        return AuthNResult(
            accepted_payload=filtered,
            actor=str(actor or ""),
            channel=channel,
            consumed=not bool(filtered),
            authenticated=authenticated,
        )
