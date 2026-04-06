"""Integration helpers that bridge MeTTa loop calls with auth and capability runtimes."""

import os
import re
import sys
from datetime import datetime

try:
    import auth_runtime
except Exception:
    here = os.path.dirname(__file__)
    if here and here not in sys.path:
        sys.path.append(here)
    import auth_runtime

try:
    import capabilities_runtime
except Exception:
    here = os.path.dirname(__file__)
    if here and here not in sys.path:
        sys.path.append(here)
    import capabilities_runtime

TS_RE = re.compile(r'^\("(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})"')


def extract_timestamp(line):
    m = TS_RE.search(line)
    if not m:
        return None
    try:
        return datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def around_time(needle_time_str, k):
    filename = os.getenv("METTACLAW_HISTORY_PATH", "repos/mettaclaw/memory/history.metta")
    target = datetime.strptime(needle_time_str, "%Y-%m-%d %H:%M:%S")
    best_lineno = None
    best_diff = None
    buffer = []
    best_idx = None

    with open(filename, "r", encoding="utf-8", errors="replace") as handle:
        for lineno, line in enumerate(handle, 1):
            buffer.append((lineno, line))
            ts = extract_timestamp(line)
            if ts is None:
                continue
            diff = abs((ts - target).total_seconds())
            if best_diff is None or diff < best_diff:
                best_diff = diff
                best_lineno = lineno
                best_idx = len(buffer) - 1

    if best_lineno is None:
        return ""

    start = max(0, best_idx - k)
    end = min(len(buffer), best_idx + k + 1)
    out = ""
    for lineno, line in buffer[start:end]:
        out += f"{lineno}:{line}"
    return out


def balance_parentheses(s):
    return capabilities_runtime.balance_parentheses(s)


def get_env_text(name, default=""):
    return capabilities_runtime.get_env_text(name, default)


def set_active_commchannel(name):
    return capabilities_runtime.set_active_commchannel(name)


def get_active_commchannel_name():
    return capabilities_runtime.get_active_commchannel_name()


def announce_auth_notice(channel):
    return bool(auth_runtime.announce_auth_notice(channel))


def filter_incoming_by_auth(raw_msg, source_channel):
    channel = capabilities_runtime._normalize_commchannel(source_channel)
    if channel:
        capabilities_runtime.set_active_commchannel(channel)
    filtered = auth_runtime.filter_incoming_by_auth(raw_msg, source_channel)
    user, reg_channel = auth_runtime.consume_registration_event()
    capabilities_runtime.sync_policy_bootstrap_admin(user, reg_channel)
    return filtered


def normalize_skill_output(s, user_msg="", msg_new=False, max_send_chars=None):
    return capabilities_runtime.normalize_skill_output(
        s,
        user_msg=user_msg,
        msg_new=msg_new,
        max_send_chars=max_send_chars,
    )


def _configure_auth_runtime():
    auth_runtime.configure(
        is_true_fn=capabilities_runtime._is_true,
        int_env_fn=capabilities_runtime._int_env,
        decode_special_tokens_fn=capabilities_runtime._decode_special_tokens,
        extract_user_parts_fn=capabilities_runtime._extract_user_parts,
        split_sender_and_text_fn=capabilities_runtime._split_sender_and_text,
        normalize_commchannel_fn=capabilities_runtime._normalize_commchannel,
        get_active_commchannel_fn=capabilities_runtime._get_active_commchannel,
        dispatch_to_channel_fn=capabilities_runtime._dispatch_to_channel,
    )


try:
    capabilities_runtime.initialize()
except Exception as exc:
    print(f"[policy] configure failed: {exc}", flush=True)

try:
    _configure_auth_runtime()
except Exception as exc:
    print(f"[auth] configure failed: {exc}", flush=True)

try:
    auth_runtime.bootstrap_auth_state()
except Exception:
    pass
