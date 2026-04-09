"""IRC commchannel adapter with native IRC implementation."""

import os
import random
import socket
import threading

from runtime.registry import register_component

_IRC_CAPABILITY_CONFIG = {
    "capabilityType": "commchannel",
    "implementationId": "irc",
    "latestConfigSchemaVersion": "1.0.0",
    "defaultConfig": {
        "channel": "bash",
        "server": "irc.libera.chat",
        "port": 6667,
        "user": "mettaclaw",
    },
    "schema": {
        "1.0.0": {
            "title": "IRC commchannel config",
            "fields": [
                {"name": "channel", "type": "string", "required": True},
                {"name": "server", "type": "string", "required": True},
                {"name": "port", "type": "number", "required": True, "min": 1, "max": 65535},
                {"name": "user", "type": "string", "required": True},
            ],
        }
    },
    "adjacentMigrations": [],
}

_RUNNING = False
_SOCK = None
_SOCK_LOCK = threading.Lock()
_LAST_MESSAGE = ""
_MSG_LOCK = threading.Lock()
_CHANNEL = ""
_CONNECTED = False


def _send_raw(cmd):
    with _SOCK_LOCK:
        if _SOCK is None:
            return
        try:
            _SOCK.sendall((str(cmd or "") + "\r\n").encode("utf-8", errors="ignore"))
        except Exception:
            pass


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
    print(f"[irc] recv {text}", flush=True)


def _consume_last_message():
    global _LAST_MESSAGE
    with _MSG_LOCK:
        out = _LAST_MESSAGE
        _LAST_MESSAGE = ""
    return out


def _strip_ircv3_tags(line):
    text = str(line or "")
    if text.startswith("@"):
        first_space = text.find(" ")
        if first_space > 0:
            return text[first_space + 1 :].lstrip()
    return text


def _parse_privmsg(line):
    text = _strip_ircv3_tags(line)
    if not (text.startswith(":") and " PRIVMSG " in text):
        return "", ""
    try:
        prefix, trailing = text[1:].split(" PRIVMSG ", 1)
        nick = prefix.split("!", 1)[0].strip()
        if " :" not in trailing:
            return "", ""
        msg = trailing.split(" :", 1)[1].strip()
        return nick, msg
    except Exception:
        return "", ""


def _irc_loop(channel, server, port, nick):
    global _RUNNING, _SOCK, _CONNECTED
    sock = None
    buffer = ""
    try:
        print(f"[irc] connecting server={server} port={port} nick={nick} channel={channel}", flush=True)
        sock = socket.socket()
        sock.settimeout(30.0)
        sock.connect((server, port))
        sock.settimeout(None)
        _SOCK = sock
        _send_raw(f"NICK {nick}")
        _send_raw(f"USER {nick} 0 * :{nick}")
        while _RUNNING:
            try:
                data = sock.recv(4096)
            except OSError:
                break
            if not data:
                break
            buffer += data.decode(errors="ignore")
            while "\r\n" in buffer:
                line, buffer = buffer.split("\r\n", 1)
                if not line:
                    continue
                plain_line = _strip_ircv3_tags(line)
                if plain_line.startswith("PING"):
                    parts = plain_line.split()
                    if len(parts) > 1:
                        _send_raw(f"PONG {parts[1]}")
                parts = plain_line.split()
                if len(parts) > 1 and parts[1] == "001":
                    _CONNECTED = True
                    _send_raw(f"JOIN {channel}")
                    print(f"[irc] connected and join sent channel={channel}", flush=True)
                nick_name, msg = _parse_privmsg(line)
                if nick_name and msg:
                    _append_last_message(f"{nick_name}: {msg}")
    except Exception as exc:
        print(f"[irc] connection error: {exc}", flush=True)
    finally:
        _CONNECTED = False
        with _SOCK_LOCK:
            _SOCK = None
        try:
            if sock is not None:
                sock.close()
        except Exception:
            pass
        print("[irc] disconnected", flush=True)


def _start_irc(channel, server, port, nick):
    global _RUNNING, _CHANNEL
    if _RUNNING:
        return True
    safe_channel = str(channel or "bash").strip() or "bash"
    safe_server = str(server or "irc.libera.chat").strip() or "irc.libera.chat"
    safe_nick = str(nick or "mettaclaw").strip() or "mettaclaw"
    try:
        safe_port = int(str(port).strip())
    except Exception:
        safe_port = 6667
    if safe_port <= 0:
        safe_port = 6667
    if not safe_channel.startswith("#"):
        safe_channel = f"#{safe_channel}"
    _CHANNEL = safe_channel
    _RUNNING = True
    runtime_nick = f"{safe_nick}{random.randint(1000, 9999)}"
    thread = threading.Thread(
        target=_irc_loop,
        args=(safe_channel, safe_server, safe_port, runtime_nick),
        daemon=True,
    )
    thread.start()
    return True


def _stop_irc():
    global _RUNNING
    _RUNNING = False
    return True


def _send_irc_message(text):
    if not _CONNECTED:
        return False
    _send_raw(f"PRIVMSG {_CHANNEL} :{str(text or '')}")
    return True


@register_component(
    interface="commchannel",
    component_id="irc",
    api_version="1.0.0",
    description="IRC commchannel adapter",
    metadata={
        "priority": 20,
        "capability_config": _IRC_CAPABILITY_CONFIG,
    },
)
class IRCCommChannelV1:
    component_id = "irc"
    api_version = "1.0.0"

    def __init__(self):
        self._start_lock = threading.Lock()

    def start(self):
        with self._start_lock:
            channel = str(os.getenv("IRC_CHANNEL", os.getenv("IRC_channel", "bash")) or "bash")
            server = str(os.getenv("IRC_SERVER", "irc.libera.chat") or "irc.libera.chat")
            nick = str(os.getenv("IRC_USER", "mettaclaw") or "mettaclaw")
            port = os.getenv("IRC_PORT", "6667")
            return bool(_start_irc(channel, server, port, nick))

    def stop(self):
        return bool(_stop_irc())

    def poll(self):
        raw = _consume_last_message()
        if not raw:
            return []
        return [part.strip() for part in str(raw).split(" | ") if part.strip()]

    def send(self, text):
        return bool(_send_irc_message(text))
