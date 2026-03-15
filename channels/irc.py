import socket, threading, random

_running = False
_sock = None
_sock_lock = threading.Lock()
_last_message = None
_msg_lock = threading.Lock()
_channel = None
_connected = False
_last_sender_trusted = 0
_allowed_nicks = set()
_require_prefix = "!"
_shared_secret = ""

def _send(cmd):
    with _sock_lock:
        if _sock:
            _sock.sendall((cmd + "\r\n").encode())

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

def _irc_loop(channel, server, port, nick):
    global _running, _sock, _connected
    sock = socket.socket()
    sock.connect((server, port))
    _sock = sock
    _send(f"NICK {nick}")
    _send(f"USER {nick} 0 * :{nick}")
    #_send(f"JOIN {channel}")
    while _running:
        try:
            data = sock.recv(4096).decode(errors="ignore")
        except OSError:
            break
        for line in data.split("\r\n"):
            if line.startswith("PING"):
                _send(f"PONG {line.split()[1]}")
            parts = line.split()
            if len(parts) > 1 and parts[1] == "001":
                _connected = True
                _send(f"JOIN {_channel}")
            elif line.startswith(":") and " PRIVMSG " in line:
                try:
                    prefix, trailing = line[1:].split(" PRIVMSG ", 1)
                    nick = prefix.split("!", 1)[0]

                    if " :" not in trailing:
                        continue  # malformed, ignore safely

                    target, msg = trailing.split(" :", 1)
                    target = target.strip().split(" ", 1)[0]
                    if target != _channel:
                        continue

                    trusted = nick in _allowed_nicks
                    if not trusted:
                        continue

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

                    _set_last(f"{nick}: {msg}", trusted)
                except Exception:
                    pass  # never let IRC parsing kill the thread
    with _sock_lock:
        _sock = None
    sock.close()

def start_irc(
    channel,
    server="irc.libera.chat",
    port=6667,
    nick="mettaclaw",
    allowed_nicks="",
    require_prefix="!",
    shared_secret=""
):
    global _running, _channel, _allowed_nicks, _require_prefix, _shared_secret, _connected
    nick = f"{nick}{random.randint(1000, 9999)}"
    _running = True
    _connected = False
    _channel = channel
    _allowed_nicks = {x.strip() for x in str(allowed_nicks).split(",") if x.strip()}
    _require_prefix = str(require_prefix or "")
    _shared_secret = str(shared_secret or "")
    t = threading.Thread(target=_irc_loop, args=(channel, server, port, nick), daemon=True)
    t.start()
    return t

def stop_irc():
    global _running
    _running = False

def send_message(text):
    if _connected:
        _send(f"PRIVMSG {_channel} :{text}")
