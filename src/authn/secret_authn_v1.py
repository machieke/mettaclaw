"""One-time-secret AuthN adapter with self-contained implementation."""

import os
import re
import secrets
import threading
from datetime import datetime, timezone

from capability_types.authn_v1 import AuthNResult
from runtime.registry import register_component

_AUTH_REGISTER_RE = re.compile(
    r"^\s*(?:auth(?:enticate)?|register)\s+(.+?)\s*$",
    re.IGNORECASE,
)
_ANGLE_SENDER_RE = re.compile(r"^\s*<([^>\s]+)>\s+(.*)$")
_RAW_PRIVMSG_RE = re.compile(
    r"^(?:@[^\s]+\s+)?:([^!\s]+)(?:![^\s]+)?\s+PRIVMSG\s+\S+\s+:(.*)$",
    re.IGNORECASE,
)


def _is_true(value):
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _int_env(name, default):
    raw = str(os.getenv(name, str(default)) or "").strip()
    try:
        return int(raw)
    except Exception:
        return int(default)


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

    def __init__(self):
        self._lock = threading.Lock()
        self._auth_secret = ""
        self._registered_user = ""
        self._registered_channel = ""
        self._registered_at = ""
        self._registration_event = None

    def _auth_log(self, msg):
        print(f"[auth] {msg}", flush=True)

    def _auth_enabled(self):
        return _is_true(os.getenv("METTACLAW_AUTH_REQUIRED", "true"))

    def _normalize_sender(self, sender):
        return str(sender or "").strip().lower()

    def _normalize_channel(self, channel):
        return str(channel or "").strip().lower()

    def _registered_binding(self):
        with self._lock:
            return (
                str(self._registered_user or "").strip(),
                str(self._registered_channel or "").strip(),
            )

    def _registered_sender(self):
        user, _ = self._registered_binding()
        return user

    def _ensure_secret(self):
        if not self._auth_enabled():
            return
        should_log = False
        with self._lock:
            if self._registered_user or self._auth_secret:
                return
            configured = str(os.getenv("METTACLAW_AUTH_SECRET", "") or "").strip()
            if configured:
                self._auth_secret = configured
            else:
                secret_bytes = _int_env("METTACLAW_AUTH_SECRET_BYTES", 12)
                if secret_bytes < 8:
                    secret_bytes = 8
                if secret_bytes > 64:
                    secret_bytes = 64
                self._auth_secret = secrets.token_hex(secret_bytes)
            should_log = True
        if should_log:
            self._auth_log("startup one-time secret generated")
            self._auth_log("post the secret (or: auth <secret>) in a commchannel to register the controlling user")
            self._auth_log(f"startup secret: {self._auth_secret}")

    def bootstrap(self):
        self._ensure_secret()

    def consume_registration_event(self):
        with self._lock:
            event = self._registration_event
            self._registration_event = None
        if not event:
            return "", ""
        user, channel = event
        return str(user or "").strip(), str(channel or "").strip()

    def _extract_user_parts(self, text):
        raw = str(text or "").strip()
        if not raw:
            return []
        parts = [part.strip() for part in raw.split(" | ") if part.strip()]
        return parts if parts else [raw]

    def _split_sender_and_text(self, msg):
        text = str(msg or "").strip()
        if ": " in text:
            head, tail = text.split(": ", 1)
            if head and " " not in head:
                return head.strip(), tail.strip()
        angle_match = _ANGLE_SENDER_RE.match(text)
        if angle_match is not None:
            return angle_match.group(1).strip(), angle_match.group(2).strip()
        raw_match = _RAW_PRIVMSG_RE.match(text)
        if raw_match is not None:
            return raw_match.group(1).strip(), raw_match.group(2).strip()
        return "", text

    def _unwrap_secret_token(self, token):
        text = str(token or "").strip()
        if not text:
            return ""
        if len(text) >= 2 and text[0] == text[-1] and text[0] in {"'", '"', "`"}:
            text = text[1:-1].strip()
        return text.rstrip(".,!?;:")

    def _extract_registration_token(self, text):
        msg = str(text or "").strip()
        if not msg:
            return ""
        while msg.startswith("(") and msg.endswith(")") and len(msg) > 2:
            inner = msg[1:-1].strip()
            if not inner:
                break
            msg = inner
        match = _AUTH_REGISTER_RE.match(msg)
        if match is not None:
            return self._unwrap_secret_token(match.group(1))
        return self._unwrap_secret_token(msg)

    def _register_authenticated_user(self, sender, channel):
        user = str(sender or "").strip()
        target = self._normalize_channel(channel)
        if not user:
            return False
        with self._lock:
            self._registered_user = user
            self._registered_channel = target
            self._registered_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
            self._auth_secret = ""
            self._registration_event = (user, target)
        self._auth_log(f"registered authenticated user={user} channel={target or 'unknown'} at={self._registered_at}")
        return True

    def _current_secret(self):
        with self._lock:
            return str(self._auth_secret or "").strip()

    def _filter_incoming_by_auth(self, raw_msg, source_channel):
        text = str(raw_msg or "").strip()
        if not text:
            return ""
        if not self._auth_enabled():
            return text

        self._ensure_secret()
        source = self._normalize_channel(source_channel)
        accepted = []

        for part in self._extract_user_parts(text):
            item = str(part or "").strip()
            if not item:
                continue
            sender, body = self._split_sender_and_text(item)
            sender_name = str(sender or "").strip()
            if not sender_name:
                continue

            current_user, current_channel = self._registered_binding()
            if current_user:
                sender_ok = self._normalize_sender(sender_name) == self._normalize_sender(current_user)
                channel_ok = (not current_channel) or (source == current_channel)
                if sender_ok and channel_ok:
                    body_text = str(body or "").strip()
                    if _AUTH_REGISTER_RE.match(body_text):
                        self._auth_log(
                            f"already authenticated as user={current_user}; ignoring auth command from {sender_name}"
                        )
                        continue
                    accepted.append(item)
                else:
                    self._auth_log(
                        "ignored sender="
                        f"{sender_name} in channel={source or 'unknown'}; "
                        f"controller={current_user} channel={current_channel or 'any'}"
                    )
                continue

            candidate = self._extract_registration_token(body)
            expected = self._current_secret()
            if expected and candidate and candidate == expected:
                self._register_authenticated_user(sender_name, source)
                continue
            if expected and candidate:
                self._auth_log(
                    f"registration token mismatch sender={sender_name} channel={source or 'unknown'}"
                )

            self._auth_log(f"ignored unauthenticated sender={sender_name} in channel={source or 'unknown'}")

        return " | ".join(accepted)

    def authenticate(self, raw_msg, source_channel):
        payload = str(raw_msg or "")
        channel = self._normalize_channel(source_channel)
        filtered = str(self._filter_incoming_by_auth(payload, channel) or "")
        actor = ""
        if filtered:
            first = filtered.split(" | ", 1)[0]
            actor, _ = self._split_sender_and_text(first)
        authenticated = bool(self._registered_sender())
        return AuthNResult(
            accepted_payload=filtered,
            actor=str(actor or ""),
            channel=channel,
            consumed=not bool(filtered),
            authenticated=authenticated,
        )
