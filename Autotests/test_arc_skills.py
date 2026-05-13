"""Integration test for ARC skill bridge via src.arc_tools.

Run with ARC-enabled venv:
    .venv-arc/bin/python -m pytest -q Autotests/test_arc_skills.py
"""

import json

import pytest


def _require_arc_bridge():
    try:
        import src.arc_tools as arc_tools
    except Exception as exc:
        pytest.skip(f"ARC bridge unavailable in this interpreter: {exc}")
    return arc_tools


def _extract_first_action(actions_line):
    """Parse first action name from: 'ARC actions: ACTION1, ACTION2, ...'"""
    prefix = "ARC actions:"
    if prefix not in actions_line:
        return None
    payload = actions_line.split(prefix, 1)[1].strip()
    if not payload:
        return None
    first = payload.split(",", 1)[0].strip()
    return first or None


def _extract_game_id(summary_text):
    for line in summary_text.splitlines():
        if line.startswith("ARC game="):
            return line.split("=", 1)[1].strip()
    return None


def test_arc_skills_integration_local_bridge():
    arc_tools = _require_arc_bridge()

    init_out = arc_tools.arc_init("ls20", "normal")
    assert "ARC game=" in init_out, init_out
    game_id = _extract_game_id(init_out)
    assert game_id, init_out
    assert "state=" in init_out, init_out
    assert "terminal_render:" in init_out, init_out

    actions_out = arc_tools.arc_actions()
    assert actions_out.startswith("ARC actions:"), actions_out
    first_action = _extract_first_action(actions_out)
    assert first_action is not None, actions_out

    step_out = arc_tools.arc_step(first_action)
    assert f"ARC game={game_id}" in step_out, step_out
    assert "state=" in step_out, step_out
    assert "terminal_render:" in step_out, step_out

    raw_render = arc_tools.arc_last_render_raw()
    assert "Step:" in raw_render, raw_render

    score_out = arc_tools.arc_scorecard()
    assert score_out.startswith("ARC scorecard:"), score_out
    score_payload = score_out.split("ARC scorecard:", 1)[1].strip()
    parsed = json.loads(score_payload)
    assert isinstance(parsed, dict), score_out
    assert "total_actions" in parsed, score_out

    close_out = arc_tools.arc_close()
    assert close_out.startswith("ARC closed"), close_out
