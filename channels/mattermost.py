import threading, json
import requests, websocket

_running = False
_ws = None
_ws_lock = threading.Lock()
_last_message = None
_msg_lock = threading.Lock()
_connected = False
_last_sender_trusted = 0
_allowed_users = set()
_require_prefix = "!"
_shared_secret = ""

# ---- Mattermost config (dummy token ok) ----
MM_URL = "https://chat.singularitynet.io"
CHANNEL_ID = "8fjrmabjx7gupy7e5kjznpt5qh" #NOT AN ID JUST NAME: "mettaclaw"x
BOT_TOKEN = ""

def _get_bot_user_id():
    global headers
    r = requests.get(
        f"{MM_URL}/api/v4/users/me",
        headers=_headers
    )
    return r.json()["id"]

def _set_last(msg, trusted):
    global _last_message, _last_sender_trusted
    with _msg_lock:
        _last_message = msg
        _last_sender_trusted = 1 if trusted else 0

def getLastMessage():
    with _msg_lock:
        return _last_message

def getLastSenderTrusted():
    with _msg_lock:
        return _last_sender_trusted

def _get_user_info(user_id):
    r = requests.get(
        f"{MM_URL}/api/v4/users/{user_id}",
        headers=_headers
    )
    u = r.json()
    username = (u.get("username") or "").strip()
    if u.get("first_name") or u.get("last_name"):
        display_name = f"{u.get('first_name','')} {u.get('last_name','')}".strip()
    else:
        display_name = username
    return {
        "id": (u.get("id") or user_id or "").strip(),
        "username": username,
        "display_name": display_name
    }

def _ws_loop():
    global _ws, _connected, BOT_USER_ID

    ws_url = MM_URL.replace("https", "wss") + "/api/v4/websocket"
    ws = websocket.WebSocket()
    ws.connect(ws_url, header=[f"Authorization: Bearer {BOT_TOKEN}"])
    BOT_USER_ID = _get_bot_user_id()
    _ws = ws
    _connected = True

    while _running:
        try:
            event = json.loads(ws.recv())
            if event.get("event") == "posted":
                post = json.loads(event["data"]["post"])
                if post["channel_id"] == CHANNEL_ID and post["user_id"] != BOT_USER_ID:
                    user = _get_user_info(post["user_id"])
                    user_keys = {
                        (user.get("id") or "").strip().lower(),
                        (user.get("username") or "").strip().lower(),
                        (user.get("display_name") or "").strip().lower()
                    }
                    trusted = any(key and key in _allowed_users for key in user_keys)
                    if not trusted:
                        continue

                    msg = post.get("message") or ""
                    if _require_prefix:
                        if not msg.startswith(_require_prefix):
                            continue
                        msg = msg[len(_require_prefix):].lstrip()

                    if _shared_secret:
                        if not msg.startswith(_shared_secret):
                            continue
                        remainder = msg[len(_shared_secret):]
                        if remainder and not remainder[0].isspace():
                            continue
                        msg = remainder.lstrip()

                    if not msg:
                        continue

                    _set_last(f"{user['display_name']}: {msg}", trusted)
        except Exception:
            break

    ws.close()
    _connected = False

def start_mattermost(
    MM_URL_,
    CHANNEL_ID_,
    BOT_TOKEN_,
    allowed_users="",
    require_prefix="!",
    shared_secret=""
):
    global _running, MM_URL, CHANNEL_ID, BOT_TOKEN, _headers, _allowed_users, _require_prefix, _shared_secret, _last_sender_trusted
    MM_URL = MM_URL_
    CHANNEL_ID = CHANNEL_ID_
    BOT_TOKEN = BOT_TOKEN_
    _headers = {"Authorization": f"Bearer {BOT_TOKEN}"}
    _allowed_users = {x.strip().lower() for x in str(allowed_users).split(",") if x.strip()}
    _require_prefix = str(require_prefix or "")
    _shared_secret = str(shared_secret or "")
    _last_sender_trusted = 0
    _running = True
    t = threading.Thread(target=_ws_loop, daemon=True)
    t.start()
    return t

def stop_mattermost():
    global _running
    _running = False

def send_message(text):
    text = text.replace("\\n", "\n")
    if not _connected:
        return
    requests.post(
        f"{MM_URL}/api/v4/posts",
        headers=_headers,
        json={"channel_id": CHANNEL_ID, "message": text}
    )
