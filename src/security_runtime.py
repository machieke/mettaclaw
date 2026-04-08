"""Compatibility shim over helper runtime integration functions.

Preferred module for new integrations:
- helper
"""

import os
import sys

try:
    import helper as _helper
except Exception:
    here = os.path.dirname(__file__)
    if here and here not in sys.path:
        sys.path.append(here)
    import helper as _helper


def balance_parentheses(s):
    return _helper.balance_parentheses(s)


def get_env_text(name, default=""):
    return _helper.get_env_text(name, default)


def set_active_commchannel(name):
    return _helper.set_active_commchannel(name)


def get_active_commchannel_name():
    return _helper.get_active_commchannel_name()


def announce_auth_notice(channel):
    return bool(_helper.announce_auth_notice(channel))


def get_skills_text():
    return _helper.get_skills_text()


def filter_incoming_by_auth(raw_msg, source_channel):
    return _helper.filter_incoming_by_auth(raw_msg, source_channel)


def receive_and_filter(source_channel):
    return _helper.receive_and_filter(source_channel)


def send_message(text, source_channel=""):
    return _helper.send_message(text, source_channel=source_channel)


def execute_skill_command(command_text, user_msg="", source_channel=""):
    return _helper.execute_skill_command(command_text, user_msg=user_msg, source_channel=source_channel)


def normalize_skill_output(s, user_msg="", msg_new=False, max_send_chars=None):
    return _helper.normalize_skill_output(
        s,
        user_msg=user_msg,
        msg_new=msg_new,
        max_send_chars=max_send_chars,
    )


def policy_show(user_msg="", max_send_chars=None):
    return _helper.policy_show(
        user_msg=user_msg,
        max_send_chars=max_send_chars,
    )


def policy_mutate(action, role="", capability="", user="", user_msg="", max_send_chars=None):
    return _helper.policy_mutate(
        action=action,
        role=role,
        capability=capability,
        user=user,
        user_msg=user_msg,
        max_send_chars=max_send_chars,
    )


def memory_remember(content, time_text=""):
    return _helper.memory_remember(content, time_text=time_text)


def memory_query(query_text, k=20):
    return _helper.memory_query(query_text, k=k)


def call_llm(prompt, model_name="", max_tokens=6000, effort="medium", provider=""):
    return _helper.call_llm(
        prompt,
        model_name=model_name,
        max_tokens=max_tokens,
        effort=effort,
        provider=provider,
    )


def initialize():
    # helper import already performs runtime initialization side effects.
    return True


initialize()
