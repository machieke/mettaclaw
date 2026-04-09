"""Mattermost commchannel adapter with native websocket/http implementation."""

import json
import os
import threading
import time

from runtime.registry import register_component

try:
    import requests
except Exception:
    requests = None

try:
    import websocket
except Exception:
    websocket = None

_MATTERMOST_CAPABILITY_CONFIG = {
    "capabilityType": "commchannel",
    "implementationId": "mattermost",
    "latestConfigSchemaVersion": "1.0.0",
    "defaultConfig": {
        "url": "https://chat.singularitynet.io",
        "channelId": "",
        "botToken": "",
    },
    "schema": {
        "1.0.0": {
            "title": "Mattermost commchannel config",
            "fields": [
                {"name": "url", "type": "string", "required": True},
                {"name": "channelId", "type": "string", "required": True},
                {"name": "botToken", "type": "string", "required": True, "secret": True},
            ],
        }
    },
    "adjacentMigrations": [],
}

_RUNNING = False
_WS = None
_CONNECTED = False
_MM_URL = "https://chat.singularitynet.io"
_CHANNEL_ID = ""
_BOT_TOKEN = ""
_BOT_USER_ID = ""
_HEADERS = {}
_LAST_MESSAGE = ""
_MSG_LOCK = threading.Lock()
_RUN_LOCK = threading.Lock()


def _append_last_message(msg):
    global _LAST_MESSAGE
    text = str(msg or "").strip()
    if not text:
        return
    with _MSG_LOCK:
        if not _LAST_MESSAGE:
            _LAST_MESSAGE = text
        else:
            _LAST_MESSAGE = _LAST_MESSAGE + " | " + text


def _consume_last_message():
    global _LAST_MESSAGE
    with _MSG_LOCK:
        out = _LAST_MESSAGE
        _LAST_MESSAGE = ""
    return out


def _get_bot_user_id():
    if requests is None or not _HEADERS:
        return ""
    try:
        response = requests.get(
            f"{_MM_URL}/api/v4/users/me",
            headers=_HEADERS,
            timeout=15,
        )
        payload = response.json() if response is not None else {}
        return str((payload or {}).get("id") or "").strip()
    except Exception:
        return ""


def _display_name(user_id):
    if requests is None or not _HEADERS:
        return ""
    uid = str(user_id or "").strip()
    if not uid:
        return ""
    try:
        response = requests.get(
            f"{_MM_URL}/api/v4/users/{uid}",
            headers=_HEADERS,
            timeout=15,
        )
        user = response.json() if response is not None else {}
    except Exception:
        return ""
    if not isinstance(user, dict):
        return ""
    first_name = str(user.get("first_name") or "").strip()
    last_name = str(user.get("last_name") or "").strip()
    if first_name or last_name:
        return f"{first_name} {last_name}".strip()
    return str(user.get("username") or "").strip()


def _mattermost_loop():
    global _WS, _CONNECTED, _BOT_USER_ID, _RUNNING
    if websocket is None:
        return
    ws = None
    try:
        ws_url = str(_MM_URL).replace("https://", "wss://").replace("http://", "ws://") + "/api/v4/websocket"
        ws = websocket.WebSocket()
        ws.connect(ws_url, header=[f"Authorization: Bearer {_BOT_TOKEN}"])
        _WS = ws
        _CONNECTED = True
        _BOT_USER_ID = _get_bot_user_id()
        last_ping = time.time()

        while _RUNNING:
            try:
                if time.time() - last_ping > 25:
                    ws.ping()
                    last_ping = time.time()
                ws.settimeout(1)
                event = json.loads(ws.recv())
            except websocket.WebSocketTimeoutException:
                continue
            except Exception:
                break

            if str((event or {}).get("event") or "") != "posted":
                continue
            try:
                post = json.loads((event.get("data") or {}).get("post") or "{}")
            except Exception:
                post = {}
            if not isinstance(post, dict):
                continue
            if str(post.get("channel_id") or "") != str(_CHANNEL_ID or ""):
                continue
            if str(post.get("user_id") or "") == str(_BOT_USER_ID or ""):
                continue
            display = _display_name(post.get("user_id"))
            message = str(post.get("message") or "").strip()
            if display and message:
                _append_last_message(f"{display}: {message}")
    except Exception:
        pass
    finally:
        _CONNECTED = False
        _WS = None
        try:
            if ws is not None:
                ws.close()
        except Exception:
            pass


def _start_mattermost(mm_url, channel_id, bot_token):
    global _RUNNING, _MM_URL, _CHANNEL_ID, _BOT_TOKEN, _HEADERS
    if requests is None or websocket is None:
        return False
    target_url = str(mm_url or "").strip()
    target_channel = str(channel_id or "").strip()
    target_token = str(bot_token or "").strip()
    if not target_url or not target_channel or not target_token:
        return False
    with _RUN_LOCK:
        if _RUNNING:
            return True
        _MM_URL = target_url
        _CHANNEL_ID = target_channel
        _BOT_TOKEN = target_token
        _HEADERS = {"Authorization": f"Bearer {_BOT_TOKEN}"}
        _RUNNING = True
        thread = threading.Thread(target=_mattermost_loop, daemon=True)
        thread.start()
    return True


def _stop_mattermost():
    global _RUNNING
    with _RUN_LOCK:
        _RUNNING = False
    return True


def _send_mattermost_message(text):
    if requests is None:
        return False
    if not _CONNECTED or not _HEADERS:
        return False
    try:
        response = requests.post(
            f"{_MM_URL}/api/v4/posts",
            headers=_HEADERS,
            json={"channel_id": _CHANNEL_ID, "message": str(text or "").replace("\\n", "\n")},
            timeout=15,
        )
        return bool(response is not None and 200 <= int(getattr(response, "status_code", 0)) < 300)
    except Exception:
        return False


@register_component(
    interface="commchannel",
    component_id="mattermost",
    api_version="1.0.0",
    description="Mattermost commchannel adapter",
    metadata={
        "priority": 15,
        "capability_config": _MATTERMOST_CAPABILITY_CONFIG,
    },
)
class MattermostCommChannelV1:
    component_id = "mattermost"
    api_version = "1.0.0"

    def __init__(self):
        self._start_lock = threading.Lock()

    def start(self):
        with self._start_lock:
            mm_url = str(os.getenv("MATTERMOST_URL", _MM_URL) or _MM_URL)
            channel_id = str(os.getenv("MATTERMOST_CHANNEL_ID", _CHANNEL_ID) or _CHANNEL_ID)
            bot_token = str(os.getenv("MATTERMOST_BOT_TOKEN", _BOT_TOKEN) or _BOT_TOKEN)
            return bool(_start_mattermost(mm_url, channel_id, bot_token))

    def stop(self):
        return bool(_stop_mattermost())

    def poll(self):
        raw = _consume_last_message()
        if not raw:
            return []
        return [part.strip() for part in str(raw).split(" | ") if part.strip()]

    def send(self, text):
        return bool(_send_mattermost_message(text))

