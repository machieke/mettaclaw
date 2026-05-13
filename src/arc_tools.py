from __future__ import annotations

import contextlib
import io
import json
import os
import re
from dataclasses import dataclass, field
from typing import Any, Optional

ANSI_ESCAPE_RE = re.compile(r"\x1B\[[0-?]*[ -/]*[@-~]")
_FALLBACK_PALETTE = "0123456789ABCDEF"

_ARC_MODULE = None
_GAME_ACTION = None
_OPERATION_MODE = None
_RENDER_TERMINAL = None
_REQUESTS = None
_BACKEND_KIND: Optional[str] = None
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
    backend: str = "native"
    http: Any = None
    base_url: str = "https://three.arcprize.org"
    api_key: str = ""
    card_id: str = ""
    guid: str = ""
    available_actions: list[int] = field(default_factory=list)
    last_obs: Optional[dict[str, Any]] = None


_SESSION: Optional[_ArcSession] = None


def _strip_ansi(text: str) -> str:
    return ANSI_ESCAPE_RE.sub("", text)


def _load_deps() -> tuple[bool, str]:
    global _ARC_MODULE, _GAME_ACTION, _OPERATION_MODE, _RENDER_TERMINAL
    global _REQUESTS, _BACKEND_KIND, _DEPS_ERROR

    if _BACKEND_KIND is not None:
        return True, ""

    if _DEPS_ERROR is not None:
        return False, _DEPS_ERROR

    try:
        import arc_agi
        from arc_agi.base import OperationMode
        from arc_agi.rendering import render_frames_terminal
        from arcengine import GameAction

        _ARC_MODULE = arc_agi
        _GAME_ACTION = GameAction
        _OPERATION_MODE = OperationMode
        _RENDER_TERMINAL = render_frames_terminal
        _BACKEND_KIND = "native"
        return True, ""
    except Exception as native_exc:
        try:
            import requests

            _REQUESTS = requests
            _BACKEND_KIND = "remote-fallback"
            return True, ""
        except Exception as fallback_exc:
            _DEPS_ERROR = (
                "ARC backend unavailable. Native backend import failed "
                f"({native_exc}); HTTP fallback unavailable ({fallback_exc})."
            )
            return False, _DEPS_ERROR


def _capture_terminal_render_native(step_idx: int, frame_data: Any) -> tuple[str, str]:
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


def _fallback_frame_to_text(obs: dict[str, Any], step_idx: int) -> str:
    state = str(obs.get("state", "UNKNOWN"))
    frame = obs.get("frame")
    if not isinstance(frame, list) or not frame:
        return f"Step: {step_idx} - State: {state}\n(frame unavailable)"

    first_layer = frame[0]
    if not isinstance(first_layer, list):
        return f"Step: {step_idx} - State: {state}\n(frame unavailable)"

    lines: list[str] = [f"Step: {step_idx} - State: {state}", ""]
    for row in first_layer:
        if not isinstance(row, list):
            continue
        chars: list[str] = []
        for cell in row:
            try:
                value = int(cell)
            except Exception:
                chars.append("?")
                continue
            if 0 <= value < len(_FALLBACK_PALETTE):
                chars.append(_FALLBACK_PALETTE[value])
            else:
                chars.append("?")
        lines.append("".join(chars))

    return "\n".join(lines)


def _capture_terminal_render_fallback(step_idx: int, obs: dict[str, Any]) -> tuple[str, str]:
    plain = _fallback_frame_to_text(obs, step_idx)
    return plain, plain


def _require_session() -> tuple[Optional[_ArcSession], str]:
    if _SESSION is None:
        return None, "ARC session is not initialized. Call arc-init <game_id> first."
    return _SESSION, ""


def _parse_operation_mode(raw_mode: str):
    mode = str(raw_mode).strip().lower() if raw_mode else "normal"
    if _BACKEND_KIND == "native":
        allowed = {
            "normal": _OPERATION_MODE.NORMAL,
            "online": _OPERATION_MODE.ONLINE,
            "offline": _OPERATION_MODE.OFFLINE,
            "competition": _OPERATION_MODE.COMPETITION,
        }
        return allowed.get(mode), mode

    # Fallback backend supports normal/online/competition via API.
    if mode not in {"normal", "online", "competition", "offline"}:
        return None, mode
    return mode, mode


def _parse_action(action: Any):
    token = str(action).strip()
    if not token:
        raise ValueError("empty action")

    upper = token.upper()

    if _BACKEND_KIND == "remote-fallback":
        if upper == "RESET":
            return "RESET"
        if upper.startswith("GAMEACTION."):
            upper = upper.split(".", 1)[1]
        if upper.startswith("ACTION"):
            suffix = upper[6:]
            if suffix.isdigit():
                return int(suffix)
        if token.isdigit():
            return int(token)
        raise ValueError(f"invalid action '{token}'")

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
    if session.backend == "remote-fallback":
        if session.available_actions:
            return [f"ACTION{a}" for a in session.available_actions]
        return []

    actions = getattr(session.env, "action_space", []) or []
    names = []
    for action in actions:
        name = getattr(action, "name", str(action))
        names.append(str(name))
    return names


def _update_fallback_obs(session: _ArcSession, obs: dict[str, Any]) -> None:
    session.last_obs = obs

    guid = obs.get("guid")
    if guid:
        session.guid = str(guid)

    available: list[int] = []
    for item in obs.get("available_actions") or []:
        try:
            available.append(int(item))
        except Exception:
            continue
    session.available_actions = available


def _summarize_observation(session: _ArcSession, obs: Any, include_render: bool) -> str:
    if obs is None:
        return "ARC step failed: no observation"

    if session.backend == "remote-fallback":
        if not isinstance(obs, dict):
            return "ARC step failed: unexpected response payload"

        _update_fallback_obs(session, obs)
        state = str(obs.get("state", "UNKNOWN"))
        levels_completed = obs.get("levels_completed", "?")
        win_levels = obs.get("win_levels", "?")
        available = _action_names(session)

        lines = [
            f"ARC game={session.game_id}",
            f"state={state} levels_completed={levels_completed} win_levels={win_levels}",
            f"available_actions={','.join(available) if available else '(none)'}",
        ]

        if include_render:
            raw, plain = _capture_terminal_render_fallback(session.steps, obs)
            session.last_terminal_raw = raw
            session.last_terminal_text = plain
            lines.append("terminal_render:")
            lines.append(plain if plain else "(empty)")

        return "\n".join(lines)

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
        raw, plain = _capture_terminal_render_native(session.steps, obs)
        session.last_terminal_raw = raw
        session.last_terminal_text = plain
        lines.append("terminal_render:")
        lines.append(plain if plain else "(empty)")

    return "\n".join(lines)


def _fallback_json_request(
    http: Any,
    method: str,
    url: str,
    json_payload: Optional[dict[str, Any]] = None,
    timeout: int = 20,
) -> tuple[Optional[dict[str, Any] | list[Any]], str]:
    try:
        response = http.request(
            method=method,
            url=url,
            json=json_payload,
            headers={"Content-Type": "application/json"} if json_payload is not None else None,
            timeout=timeout,
        )
    except Exception as exc:
        return None, f"request error: {exc}"

    text = response.text.strip()
    if response.status_code < 200 or response.status_code >= 300:
        return None, f"HTTP {response.status_code}: {text[:400]}"

    try:
        return response.json(), ""
    except Exception as exc:
        return None, f"invalid JSON response: {exc}; body={text[:400]}"


def _fallback_get_api_key(http: Any, base_url: str) -> tuple[str, str]:
    payload, err = _fallback_json_request(http, "GET", f"{base_url}/api/games/anonkey")
    if payload is None or not isinstance(payload, dict):
        return "", f"failed to get anonymous API key ({err})"
    api_key = str(payload.get("api_key", "")).strip()
    if not api_key:
        return "", "anonymous API key response did not include api_key"
    return api_key, ""


def _close_existing_session() -> None:
    global _SESSION
    if _SESSION is None:
        return

    try:
        if _SESSION.backend == "native" and _SESSION.arcade is not None:
            _SESSION.arcade.close_scorecard()
        elif _SESSION.backend == "remote-fallback" and _SESSION.http is not None and _SESSION.card_id:
            _fallback_json_request(
                _SESSION.http,
                "POST",
                f"{_SESSION.base_url}/api/scorecard/close",
                json_payload={"card_id": _SESSION.card_id},
            )
    except Exception:
        pass
    finally:
        _SESSION = None


def _arc_init_fallback(
    game_id: str,
    mode_name: str,
    render_mode: str,
) -> str:
    global _SESSION

    if mode_name == "offline":
        return "ARC fallback backend does not support offline mode. Use mode normal/online/competition."

    base_url = os.environ.get("ARC_BASE_URL", "https://three.arcprize.org").rstrip("/")
    http = _REQUESTS.Session()
    http.headers.update({"Accept": "application/json"})

    api_key = os.environ.get("ARC_API_KEY", "").strip()
    if not api_key:
        api_key, err = _fallback_get_api_key(http, base_url)
        if not api_key:
            return f"ARC fallback init failed: {err}"

    http.headers.update({"X-API-Key": api_key})

    games_payload, err = _fallback_json_request(http, "GET", f"{base_url}/api/games")
    if games_payload is None or not isinstance(games_payload, list):
        return f"ARC fallback init failed while listing games: {err}"

    requested_game = str(game_id).strip()
    api_game_ids: list[str] = []
    for item in games_payload:
        if not isinstance(item, dict):
            continue
        gid = str(item.get("game_id", "")).strip()
        if gid and gid not in api_game_ids:
            api_game_ids.append(gid)

    candidate_ids: list[str] = []
    if requested_game and requested_game in api_game_ids:
        candidate_ids.append(requested_game)
    for gid in api_game_ids:
        if gid not in candidate_ids:
            candidate_ids.append(gid)

    if not candidate_ids:
        return "ARC fallback init failed: no available ARC games returned by API"

    last_error = ""

    for candidate in candidate_ids:
        open_payload = {"game_id": candidate}
        open_resp, open_err = _fallback_json_request(
            http,
            "POST",
            f"{base_url}/api/scorecard/open",
            json_payload=open_payload,
        )
        if open_resp is None or not isinstance(open_resp, dict):
            last_error = f"open scorecard for {candidate} failed: {open_err}"
            continue

        card_id = str(open_resp.get("card_id", "")).strip()
        if not card_id:
            last_error = f"open scorecard for {candidate} returned no card_id"
            continue

        reset_resp, reset_err = _fallback_json_request(
            http,
            "POST",
            f"{base_url}/api/cmd/RESET",
            json_payload={"game_id": candidate, "card_id": card_id},
        )

        if reset_resp is None or not isinstance(reset_resp, dict):
            _fallback_json_request(
                http,
                "POST",
                f"{base_url}/api/scorecard/close",
                json_payload={"card_id": card_id},
            )
            last_error = f"reset for {candidate} failed: {reset_err}"
            continue

        if "frame" not in reset_resp:
            _fallback_json_request(
                http,
                "POST",
                f"{base_url}/api/scorecard/close",
                json_payload={"card_id": card_id},
            )
            last_error = f"reset for {candidate} returned no frame payload"
            continue

        _SESSION = _ArcSession(
            arcade=None,
            env=None,
            game_id=candidate,
            operation_mode=mode_name,
            render_mode=str(render_mode),
            backend="remote-fallback",
            http=http,
            base_url=base_url,
            api_key=api_key,
            card_id=card_id,
            guid=str(reset_resp.get("guid", "") or ""),
        )

        if requested_game and requested_game != candidate:
            _SESSION.last_terminal_text = (
                f"Requested game_id={requested_game} was unavailable in API list; using {candidate}."
            )

        return _summarize_observation(_SESSION, reset_resp, include_render=True)

    detail = f" Last error: {last_error}" if last_error else ""
    return "ARC fallback init failed: no playable game found for this API key." + detail


def arc_init(game_id: str = "ls20", mode: str = "normal", render_mode: str = "terminal-fast") -> str:
    """Initialize or replace the current ARC session and return initial render."""
    global _SESSION

    ok, err = _load_deps()
    if not ok:
        return err

    operation_mode, mode_name = _parse_operation_mode(mode)
    if operation_mode is None:
        return "Invalid mode. Use one of: normal, online, offline, competition"

    _close_existing_session()

    if _BACKEND_KIND == "remote-fallback":
        return _arc_init_fallback(str(game_id), mode_name, str(render_mode))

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
            backend="native",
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


def _fallback_step(
    session: _ArcSession,
    parsed_action: Any,
    data: Optional[dict[str, Any]] = None,
) -> str:
    if parsed_action == "RESET":
        return arc_reset()

    if not session.http:
        return "ARC step failed: fallback HTTP session is not initialized"

    if not session.guid:
        return "ARC step failed: missing game guid. Call arc-reset first."

    action_id = int(parsed_action)
    payload: dict[str, Any] = {"game_id": session.game_id, "guid": session.guid}

    if data:
        if "x" in data:
            payload["x"] = data["x"]
        if "y" in data:
            payload["y"] = data["y"]

    obs, req_err = _fallback_json_request(
        session.http,
        "POST",
        f"{session.base_url}/api/cmd/ACTION{action_id}",
        json_payload=payload,
    )

    if obs is None or not isinstance(obs, dict):
        return f"ARC step failed: {req_err}"

    session.steps += 1
    return _summarize_observation(session, obs, include_render=True)


def arc_step(action: str) -> str:
    """Execute one ARC action by name or integer id."""
    session, err = _require_session()
    if session is None:
        return err

    try:
        parsed_action = _parse_action(action)
    except Exception as exc:
        return f"Cannot parse action: {exc}"

    if session.backend == "remote-fallback":
        return _fallback_step(session, parsed_action)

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

    if session.backend == "remote-fallback":
        return _fallback_step(session, parsed_action, data={"x": xi, "y": yi})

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

    if session.backend == "remote-fallback":
        if not session.http:
            return "ARC reset failed: fallback HTTP session is not initialized"

        payload: dict[str, Any] = {"game_id": session.game_id}
        if session.card_id:
            payload["card_id"] = session.card_id

        obs, req_err = _fallback_json_request(
            session.http,
            "POST",
            f"{session.base_url}/api/cmd/RESET",
            json_payload=payload,
        )
        if obs is None or not isinstance(obs, dict):
            return f"ARC reset failed: {req_err}"

        session.steps = 0
        return _summarize_observation(session, obs, include_render=True)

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

    if session.backend == "remote-fallback":
        obs = session.last_obs
        if obs is None:
            return "No observation to render. Use arc-init or arc-step first."
        return _summarize_observation(session, obs, include_render=True)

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

    if session.backend == "remote-fallback":
        obs = session.last_obs or {}
        summary = {
            "card_id": session.card_id or None,
            "score": None,
            "total_actions": session.steps,
            "total_levels_completed": obs.get("levels_completed"),
            "total_levels": obs.get("win_levels"),
            "total_environments_completed": None,
            "total_environments": 1,
        }
        return "ARC scorecard: " + json.dumps(summary, sort_keys=True)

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

    if session.backend == "remote-fallback":
        if session.http is None or not session.card_id:
            close_summary = "ARC closed."
        else:
            payload, req_err = _fallback_json_request(
                session.http,
                "POST",
                f"{session.base_url}/api/scorecard/close",
                json_payload={"card_id": session.card_id},
            )
            if payload is None or not isinstance(payload, dict):
                close_summary = f"ARC closed with scorecard error: {req_err}"
            else:
                close_summary = (
                    "ARC closed. final_score="
                    + str(payload.get("score", "?"))
                    + " total_actions="
                    + str(payload.get("total_actions", session.steps))
                )

        _SESSION = None
        return close_summary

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
