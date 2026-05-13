# Reference — ARC-AGI-3 Skills

ARC-AGI-3 skills let OmegaClaw run ARC environments step-by-step and capture terminal rendering output as text for reasoning.

These skills are implemented in `src/arc_tools.py` and exposed in `src/skills.metta`.

## Backends

ARC skills now support two execution backends:

- Native backend (`arc-agi` + `arcengine` installed in the current interpreter).
- HTTP fallback backend (calls `https://three.arcprize.org` directly, no local `arc-agi` import required).

The fallback backend is used automatically when `arc_agi` cannot be imported.

## Prerequisites

### Native backend

- Python `>= 3.12`
- `arc-agi`
- `arcengine`

Install example:

```bash
python3.12 -m venv .venv-arc
source .venv-arc/bin/activate
pip install arc-agi arcengine
```

### HTTP fallback backend

- Network access to `https://three.arcprize.org`
- Optional `ARC_API_KEY` (if missing, the tool requests an anonymous key automatically)

Fallback mode does not support `offline` operation.

## Skills

### `arc-init game_id`

Initialize an ARC environment and return:

- game/state summary
- currently available actions
- captured terminal rendering output (ANSI-stripped text)

Example:

```text
arc-init ls20
```

In fallback mode, if `game_id` is not in the API game list, the tool auto-selects an available game.

### `arc-init-mode game_id mode`

Initialize with explicit mode:

- `normal`
- `online`
- `offline`
- `competition`

Example:

```text
arc-init-mode ls20 offline
```

### `arc-actions`

Return currently available actions from the environment action space.

Example:

```text
arc-actions
```

### `arc-step action`

Execute a single action by name or id:

- `ACTION1`
- `1`
- `RESET`

Returns updated state and captured terminal rendering output.

Example:

```text
arc-step ACTION6
```

### `arc-step-at action x y`

Execute coordinate-bearing actions with explicit `x,y` payload.

Example:

```text
arc-step-at ACTION3 12 24
```

### `arc-reset`

Reset the current environment and capture the initial terminal render.

### `arc-render`

Re-render the latest observation (without executing an action) and return captured text output.

### `arc-render-raw`

Return the last raw captured terminal render including ANSI escape sequences.

### `arc-scorecard`

Return current scorecard summary JSON (card id, score, actions, level/environment counters).

### `arc-close`

Close scorecard/session and clear ARC session state.

## Notes and limits

- ARC session state is in-memory and single-session (latest `arc-init` replaces prior session).
- `arc-step` can fail for complex actions requiring coordinates; use `arc-step-at` in that case.
- The tool captures terminal renderer output for LLM reasoning, but also keeps raw ANSI output via `arc-render-raw`.
- In HTTP fallback mode, terminal rendering is synthesized from API frame data (grid text view), and scorecard output is partial until `arc-close`.
