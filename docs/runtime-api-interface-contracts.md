# Runtime Capability Contracts and MeTTa Dispatch Flow

This document describes how capability interfaces are defined and versioned, how self-registering implementations are loaded, and how MeTTa dispatches to those implementations.

## Scope

Primary source files:

- `src/capability_types/*.py`
- `src/runtime/interfaces.py`
- `src/runtime/versioning.py`
- `src/runtime/registry.py`
- `src/runtime/loader.py`
- `src/runtime/defaults.py`
- `src/runtime/dispatch/*.py`
- `src/runtime/orchestrator.py`
- `src/runtime/__init__.py`
- `src/runtime.metta`
- `src/llm.metta`
- `src/memory.metta`
- `src/search.metta`
- `src/channels.metta`
- `src/loop.metta`
- `lib_mettaclaw.metta`

## 1) Capability Type Creation

Capability contracts are defined as v1 Python protocol modules under `src/capability_types/`.

Each contract defines:

- required identity fields: `component_id`, `api_version`
- required methods for that interface
- optional request/response dataclasses for typed exchange

Current interface ids are declared in `src/runtime/interfaces.py`:

- `commchannel`
- `skill`
- `llm`
- `memory`
- `search`
- `authn`
- `authz`

`src/runtime/interfaces.py` is also the canonical map for:

- supported major version per interface (`SUPPORTED_INTERFACE_MAJORS`)
- required method set per `(interface, major)` (`REQUIRED_INTERFACE_METHODS`)

## 2) Versioning Rules

Versioning is semantic (`MAJOR.MINOR.PATCH`) and parsed by `src/runtime/versioning.py`.

Compatibility rule:

- registration is accepted only if component `api_version` major equals the runtime-supported major for that interface
- today all interfaces support major `1`

This means a component registered as `2.x.y` for `llm` will be rejected until `SUPPORTED_INTERFACE_MAJORS["llm"]` is updated to `2`.

## 3) Self-Registration Model

Components self-register via `@register_component(...)` in `src/runtime/registry.py`.

At import time, the decorator:

1. builds a `ComponentDescriptor` (`interface`, `component_id`, `api_version`, `description`, `metadata`)
2. validates descriptor and contract compatibility
3. inserts the registration into the global thread-safe registry

Registration validation enforces:

- interface must be known
- `component_id` must be non-empty
- `api_version` must be valid semver
- major must match the interface-supported major
- no duplicate `(interface, component_id, api_version)`

For class/object registrations, additional strict checks are applied:

- class/object must expose `component_id` and `api_version`
- declared values must match descriptor values
- required interface methods must exist and be callable

Factory functions remain allowed; strict method-shape checks are not applied to opaque callables because their produced object is not introspected at registration time.

## 4) Resolution and Selection

`ComponentRegistry.resolve(interface, component_id="", api_major=None)` selects a registration by:

1. `metadata.priority` (higher wins)
2. semver (newer wins)
3. component id lexicographic tie-breaker

If `component_id` is omitted, the best implementation for that interface/major is selected.

Default component selection (`src/runtime/defaults.py`) works as:

1. if `METTACLAW_<INTERFACE>_COMPONENT` is set, use it
2. otherwise resolve the best registry entry using the sort order above

## 5) Loader and Discovery

`src/runtime/loader.py` discovers modules dynamically from interface package directories:

- `src/llm/*.py`
- `src/memory/*.py`
- `src/skill/*.py`
- `src/commchannel/*.py`
- `src/search/*.py`
- `src/authn/*.py`
- `src/authz/*.py`

Rules:

- package name must match interface id
- files starting with `_` are ignored
- subpackages are ignored

`load_components()` imports discovered modules so decorator side effects can populate the registry.

`force_reload=True` is supported and is important after a registry reset, because imported modules otherwise would not replay decorator side effects.

## 6) Dispatch Path from MeTTa

### Entry wiring

`lib_mettaclaw.metta` imports:

- Python runtime module: `./src/runtime/__init__.py`
- MeTTa runtime wrappers: `./src/runtime.metta`
- MeTTa capability wrappers: `./src/llm`, `./src/memory`, `./src/search`, `./src/channels`

### Generic MeTTa dispatch wrappers

`src/runtime.metta` exposes:

- `(dispatch_default ...)` -> `py-call (runtime.dispatch_default ...)`
- `(dispatch_component ...)` -> `py-call (runtime.dispatch_component ...)`
- default selector wrappers `getDefaultCapability` and `setDefaultCapability`

### Capability wrappers used by the loop

- `src/llm.metta`: `(callLLM ...)` -> `dispatch_default llm.generate ...`
- `src/memory.metta`: `getHistory/addToHistory/remember/query/episodes` -> `dispatch_default memory.*`
- `src/search.metta`: `(search ...)` -> `dispatch_default search.search ...`
- `src/channels.metta`: init/receive/send wrappers call runtime channel dispatch functions

### Python dispatch execution

`runtime.dispatch_default(...)` and `runtime.dispatch_component(...)` (from `src/runtime/dispatch/core.py`) do:

1. normalize MeTTa tokens (including `Symbol(...)`/`Atom(...)` wrappers)
2. determine target component id (explicit id or interface default)
3. call `load_components()`
4. if registry has no candidates for interface major 1, retry with `force_reload=True`
5. resolve best registration from global registry
6. instantiate component (`entry.create()`)
7. call requested method

Special case:

- `llm.generate` accepts plain MeTTa arguments and is adapted to `LLMRequest` automatically before invocation

## 7) Orchestrator Participation

`src/runtime/orchestrator.py` initializes and caches runtime components for higher-level flows:

- bootstrap AuthN component during startup
- policy interception and enforcement via AuthZ
- skill routing across registered skill providers
- commchannel receive/send helpers
- typed LLM/memory/search helper calls

The runtime in this codebase always reports registry mode (`runtime_mode() -> "registry"`).

## 8) Runtime API Version vs Capability Config Version

Two version tracks coexist:

- runtime API contract version: `descriptor.api_version` (e.g. `1.0.0`) used for interface compatibility and dispatch
- per-implementation configuration schema version (often in descriptor metadata `capability_config.latestConfigSchemaVersion`) used by the MeTTa capability-config system

These are intentionally separate:

- API version governs callable method contract
- config schema version governs provider configuration shape and migrations

## 9) Adding a New Implementation (Checklist)

1. Pick an interface and confirm required methods in `src/runtime/interfaces.py`.
2. Add module under matching package directory `src/<interface>/`.
3. Implement class with `component_id`, `api_version` (major must match supported major), and required methods.
4. Decorate class with `@register_component(...)`.
5. Set metadata such as `priority` and optional `capability_config` if you want it exposed to config tooling.
6. Verify load and resolution:
   - `load_components(force_reload=True)`
   - `get_global_registry().resolve("<interface>", component_id="<id>", api_major=1)`
7. Verify MeTTa dispatch path by calling corresponding wrapper (`dispatch_default` or capability wrapper function).

## Source of Truth

Code is authoritative. This document is a maintained map of the current implementation behavior.
