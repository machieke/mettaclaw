"""Commchannel dispatch implementation for typed runtime adapters only."""

import os
import threading

from ..defaults import get_default
from ..interfaces import INTERFACE_AUTHN, INTERFACE_AUTHZ
from .core import dispatch_component

_ACTIVE_CHANNEL = ""
_ACTIVE_LOCK = threading.Lock()


def _normalize_channel(name):
    return str(name or "").strip().lower()


def get_active_channel():
    with _ACTIVE_LOCK:
        return str(_ACTIVE_CHANNEL or "").strip().lower()


def set_active_channel(channel):
    normalized = _normalize_channel(channel)
    with _ACTIVE_LOCK:
        global _ACTIVE_CHANNEL
        _ACTIVE_CHANNEL = normalized
    return normalized


def _resolve_component_id(component_id=""):
    candidates = [
        component_id,
        os.getenv("METTACLAW_COMMCHANNEL_COMPONENT", ""),
        get_default("commchannel", auto_load=True),
    ]
    for candidate in candidates:
        normalized = _normalize_channel(candidate)
        if normalized:
            return normalized
    return "irc"


def _resolve_channel_name(source_channel="", component_id=""):
    candidates = [
        source_channel,
        get_active_channel(),
        os.getenv("METTACLAW_COMMCHANNEL", ""),
        component_id,
    ]
    for candidate in candidates:
        normalized = _normalize_channel(candidate)
        if normalized:
            return normalized
    return "irc"


def initchannels(component_id="", irc_channel_hint=""):
    """Initialize commchannel runtime and return active channel name."""
    from .. import orchestrator as _orchestrator

    _orchestrator.initialize()
    target_component = _resolve_component_id(component_id=component_id)
    hinted_channel = str(irc_channel_hint or "").strip()
    if target_component == "irc" and hinted_channel:
        # Keep IRC channel selection compatible with run argument wiring.
        if hinted_channel.startswith("#"):
            hinted_channel = hinted_channel[1:]
        if hinted_channel:
            os.environ["IRC_CHANNEL"] = hinted_channel
    channel = _resolve_channel_name(source_channel=component_id, component_id=target_component)
    set_active_channel(channel)
    dispatch_component("commchannel", target_component, "start")
    return channel


def _consume_registration_event(authn):
    if authn is None or not hasattr(authn, "consume_registration_event"):
        return "", ""
    try:
        user, channel = authn.consume_registration_event()
    except Exception:
        return "", ""
    return str(user or "").strip(), _normalize_channel(channel)


def _bootstrap_admin_binding(orchestrator_module, user, channel):
    user_name = str(user or "").strip()
    if not user_name:
        return False
    authz = orchestrator_module._resolve_component(INTERFACE_AUTHZ)
    if authz is None or not hasattr(authz, "mutate"):
        return False
    try:
        ok, _ = authz.mutate(
            actor=user_name,
            channel=_normalize_channel(channel),
            action="bootstrap-secret-admin",
            role="trusted-admin",
            capability="",
            user=user_name,
        )
        return bool(ok)
    except Exception:
        return False


def receive_and_filter(component_id="", source_channel=""):
    """Receive latest channel payload, authenticate, and filter policy commands."""
    from .. import orchestrator as _orchestrator

    _orchestrator.initialize()
    target_component = _resolve_component_id(component_id=component_id)
    channel = _resolve_channel_name(source_channel=source_channel, component_id=target_component)
    set_active_channel(channel)

    authn = _orchestrator._resolve_component(INTERFACE_AUTHN)
    if authn is None or not hasattr(authn, "authenticate"):
        return ""

    dispatch_component("commchannel", target_component, "start")
    polled = dispatch_component("commchannel", target_component, "poll")
    if polled is None:
        return ""

    if isinstance(polled, (list, tuple)):
        messages = [str(msg or "").strip() for msg in polled if str(msg or "").strip()]
    elif polled in (None, ""):
        messages = []
    else:
        messages = [str(polled).strip()]

    if not messages:
        return ""

    raw_payload = " | ".join(messages)
    try:
        authn_result = authn.authenticate(raw_payload, channel)
    except Exception:
        return ""

    accepted_payload = str(getattr(authn_result, "accepted_payload", "") or "")
    if not accepted_payload:
        return ""

    user, reg_channel = _consume_registration_event(authn)
    if user:
        _bootstrap_admin_binding(_orchestrator, user, reg_channel or channel)

    try:
        if _orchestrator.intercept_policy_command(accepted_payload, channel):
            return ""
    except Exception:
        return ""

    return accepted_payload


def send_message(component_id="", text="", source_channel=""):
    """Dispatch outbound message to active commchannel."""
    from .. import orchestrator as _orchestrator

    _orchestrator.initialize()
    target_component = _resolve_component_id(component_id=component_id)
    channel = _resolve_channel_name(source_channel=source_channel, component_id=target_component)
    set_active_channel(channel)

    dispatch_component("commchannel", target_component, "start")
    sent = dispatch_component("commchannel", target_component, "send", str(text or ""))
    if isinstance(sent, bool):
        return sent
    return bool(sent)
