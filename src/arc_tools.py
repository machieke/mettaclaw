from __future__ import annotations

import contextlib
import io
import json
import re
from dataclasses import dataclass
from typing import Any, Optional

ANSI_ESCAPE_RE = re.compile(r"\x1B\[[0-?]*[ -/]*[@-~]")

_ARC_MODULE = None
_GAME_ACTION = None
_OPERATION_MODE = None
_RENDER_TERMINAL = None
_DEPS_ERROR: Optional[str] = None


@dataclass
class _ArcSession:
    arcade: Any
    env: Any
    game_id: str
    operation_mode: str
    render_mode: str
    steps: int = 0
    last_terminal_raw: str = ""
    last_terminal_text: str = ""


_SESSION: Optional[_ArcSession] = None


def _load_deps() -> tuple[bool, str]:
    global _ARC_MODULE, _GAME_ACTION, _OPERATION_MODE, _RENDER_TERMINAL, _DEPS_ERROR

    if _ARC_MODULE is not None:
        return True, ""

    if _DEPS_ERROR is not None:
        return False, _DEPS_ERROR

    try:
        import arc_agi
        from arc_agi.base import OperationMode
        from arc_agi.rendering import render_frames_terminal
        from arcengine import GameAction
    except Exception as exc:
        _DEPS_ERROR = (
            "ARC dependencies unavailable. Install `arc-agi` and `arcengine` "
            f"(Python 3.12+) first. import_error={exc}"
        )
        return False, _DEPS_ERROR

    _ARC_MODULE = arc_agi
    _GAME_ACTION = GameAction
    _OPERATION_MODE = OperationMode
    _RENDER_TERMINAL = render_frames_terminal
    return True, ""


def _strip_ansi(text: str) -> str:
    return ANSI_ESCAPE_RE.sub("", text)


def _capture_terminal_render(step_idx: int, frame_data: Any) -> tuple[str, str]:
    out_buf = io.StringIO()
    err_buf = io.StringIO()

    with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
        _RENDER_TERMINAL(
            steps=step_idx,
            frame_data=frame_data,
            default_fps=5,
            scale=1,
            skip_deplay=True,
        )

    raw = out_buf.getvalue()
    err = err_buf.getvalue().strip()
    if err:
        raw = raw + "\n[stderr] " + err

    return raw, _strip_ansi(raw).strip()


def _require_session() -> tuple[Optional[_ArcSession], str]:
    if _SESSION is None:
        return None, "ARC session is not initialized. Call arc-init <game_id> first."
    return _SESSION, ""


def _parse_operation_mode(raw_mode: str):
    mode = str(raw_mode).strip().lower() if raw_mode else "normal"
    allowed = {
        "normal": _OPERATION_MODE.NORMAL,
        "online": _OPERATION_MODE.ONLINE,
        "offline": _OPERATION_MODE.OFFLINE,
        "competition": _OPERATION_MODE.COMPETITION,
    }
    return allowed.get(mode), mode


def _parse_action(action: Any):
    token = str(action).strip()
    if not token:
        raise ValueError("empty action")

    upper = token.upper()

    if upper.startswith("GAMEACTION."):
        upper = upper.split(".", 1)[1]

    if upper == "RESET":
        return _GAME_ACTION.RESET

    if upper.startswith("ACTION"):
        suffix = upper[6:]
        if suffix.isdigit():
            return _GAME_ACTION.from_id(int(suffix))
        if hasattr(_GAME_ACTION, upper):
            return getattr(_GAME_ACTION, upper)

    if token.isdigit():
        return _GAME_ACTION.from_id(int(token))

    if hasattr(_GAME_ACTION, upper):
        return getattr(_GAME_ACTION, upper)

    raise ValueError(f"invalid action '{token}'")


def _action_names(session: _ArcSession) -> list[str]:
    actions = getattr(session.env, "action_space", []) or []
    names = []
    for action in actions:
        name = getattr(action, "name", str(action))
        names.append(str(name))
    return names


def _summarize_observation(session: _ArcSession, obs: Any, include_render: bool) -> str:
    if obs is None:
        return "ARC step failed: no observation"

    state_obj = getattr(obs, "state", None)
    state = getattr(state_obj, "name", str(state_obj))
    levels_completed = getattr(obs, "levels_completed", "?")
    win_levels = getattr(obs, "win_levels", "?")
    available = _action_names(session)

    lines = [
        f"ARC game={session.game_id}",
        f"state={state} levels_completed={levels_completed} win_levels={win_levels}",
        f"available_actions={','.join(available) if available else '(none)'}",
    ]

    if include_render:
        raw, plain = _capture_terminal_render(session.steps, obs)
        session.last_terminal_raw = raw
        session.last_terminal_text = plain
        lines.append("terminal_render:")
        lines.append(plain if plain else "(empty)")

    return "\n".join(lines)


def arc_init(game_id: str = "ls20", mode: str = "normal", render_mode: str = "terminal-fast") -> str:
    """Initialize or replace the current ARC session and return initial render."""
    global _SESSION

    ok, err = _load_deps()
    if not ok:
        return err

    operation_mode, mode_name = _parse_operation_mode(mode)
    if operation_mode is None:
        return "Invalid mode. Use one of: normal, online, offline, competition"

    # Gracefully close the previous session before replacing it.
    if _SESSION is not None:
        try:
            _SESSION.arcade.close_scorecard()
        except Exception:
            pass

    try:
        arcade = _ARC_MODULE.Arcade(operation_mode=operation_mode)
        env = arcade.make(str(game_id), render_mode=None)
        if env is None:
            return f"Failed to create ARC environment for game_id={game_id}"

        _SESSION = _ArcSession(
            arcade=arcade,
            env=env,
            game_id=str(game_id),
            operation_mode=mode_name,
            render_mode=str(render_mode),
        )

        obs = env.observation_space
        return _summarize_observation(_SESSION, obs, include_render=True)
    except Exception as exc:
        _SESSION = None
        return f"ARC init failed: {exc}"


def arc_actions() -> str:
    """List available actions for the current ARC environment."""
    session, err = _require_session()
    if session is None:
        return err

    names = _action_names(session)
    if not names:
        return "No available actions. Try arc-reset or arc-init again."

    return "ARC actions: " + ", ".join(names)


def arc_step(action: str) -> str:
    """Execute one ARC action by name or integer id."""
    session, err = _require_session()
    if session is None:
        return err

    try:
        parsed_action = _parse_action(action)
    except Exception as exc:
        return f"Cannot parse action: {exc}"

    try:
        obs = session.env.step(parsed_action)
        session.steps += 1
        return _summarize_observation(session, obs, include_render=True)
    except Exception as exc:
        return f"ARC step failed: {exc}"


def arc_step_at(action: str, x: Any, y: Any) -> str:
    """Execute ARC action with explicit coordinates for complex actions."""
    session, err = _require_session()
    if session is None:
        return err

    try:
        parsed_action = _parse_action(action)
        xi = int(str(x).strip())
        yi = int(str(y).strip())
    except Exception as exc:
        return f"Cannot parse action/coordinates: {exc}"

    try:
        obs = session.env.step(parsed_action, data={"x": xi, "y": yi})
        session.steps += 1
        return _summarize_observation(session, obs, include_render=True)
    except Exception as exc:
        return f"ARC step_at failed: {exc}"


def arc_reset() -> str:
    """Reset current ARC environment and render the initial state."""
    session, err = _require_session()
    if session is None:
        return err

    try:
        obs = session.env.reset()
        session.steps = 0
        return _summarize_observation(session, obs, include_render=True)
    except Exception as exc:
        return f"ARC reset failed: {exc}"


def arc_render() -> str:
    """Re-render latest observation without executing an action."""
    session, err = _require_session()
    if session is None:
        return err

    obs = session.env.observation_space
    if obs is None:
        return "No observation to render. Use arc-init or arc-step first."

    return _summarize_observation(session, obs, include_render=True)


def arc_last_render_raw() -> str:
    """Return the last captured terminal render including ANSI escapes."""
    session, err = _require_session()
    if session is None:
        return err

    if not session.last_terminal_raw:
        return "No captured render yet. Use arc-step or arc-render first."

    return session.last_terminal_raw


def arc_scorecard() -> str:
    """Return scorecard summary for the current ARC session."""
    session, err = _require_session()
    if session is None:
        return err

    try:
        scorecard = session.arcade.get_scorecard()
    except Exception as exc:
        return f"Failed to get scorecard: {exc}"

    if scorecard is None:
        return "No scorecard available yet."

    summary = {
        "card_id": getattr(scorecard, "card_id", None),
        "score": getattr(scorecard, "score", None),
        "total_actions": getattr(scorecard, "total_actions", None),
        "total_levels_completed": getattr(scorecard, "total_levels_completed", None),
        "total_levels": getattr(scorecard, "total_levels", None),
        "total_environments_completed": getattr(
            scorecard, "total_environments_completed", None
        ),
        "total_environments": getattr(scorecard, "total_environments", None),
    }

    return "ARC scorecard: " + json.dumps(summary, sort_keys=True)


def arc_close() -> str:
    """Close current scorecard/session."""
    global _SESSION

    session, err = _require_session()
    if session is None:
        return err

    close_summary = ""
    try:
        scorecard = session.arcade.close_scorecard()
        if scorecard is not None:
            close_summary = (
                "ARC closed. final_score="
                + str(getattr(scorecard, "score", "?"))
                + " total_actions="
                + str(getattr(scorecard, "total_actions", "?"))
            )
        else:
            close_summary = "ARC closed."
    except Exception as exc:
        close_summary = f"ARC closed with scorecard error: {exc}"

    _SESSION = None
    return close_summary
