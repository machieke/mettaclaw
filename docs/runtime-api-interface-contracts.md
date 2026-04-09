# Runtime API/Interface Contracts

This document defines the versioned, self-registering runtime contracts introduced for MeTTaClaw.

## Scope

The contracts in this document correspond to:

- `src/runtime/interfaces.py`
- `src/capability_types/*.py`
- `src/runtime/registry.py`
- `src/runtime/orchestrator.py`

## Versioning Model

- Every interface is identified by a normalized lowercase name.
- Contract versions use semantic versioning (`MAJOR.MINOR.PATCH`).
- Compatibility is major-version based.
- Current supported major for all runtime interfaces is `1`.

## Interface Catalog

| Interface ID | Supported Major | Required Methods (v1) |
|---|---|---|
| `commchannel` | 1 | `start`, `stop`, `poll`, `send` |
| `skill` | 1 | `list_skills`, `invoke` |
| `llm` | 1 | `generate` |
| `memory` | 1 | `remember`, `query_rows`, `query_text` |
| `search` | 1 | `search` |
| `authn` | 1 | `bootstrap`, `authenticate` |
| `authz` | 1 | `decide`, `describe_policy`, `mutate` |

## Interface Contracts (v1)

### 1. `commchannel` (`CommChannelV1`)

Defined in `src/capability_types/commchannel_v1.py`.

Required members:

- `component_id: str`
- `api_version: str`
- `start()`
- `stop()`
- `poll() -> List[str]`
- `send(text: str) -> bool`

### 2. `skill` (`SkillProviderV1`)

Defined in `src/capability_types/skill_v1.py`.

Data contracts:

- `SkillArgument(name: str, required: bool = True, description: str = "")`
- `SkillDescriptor(name: str, description: str, required_capability: str, args: List[SkillArgument], metadata: Dict[str, Any])`
- `SkillCall(name: str, args: Sequence[str], metadata: Dict[str, Any])`
- `SkillResult(output: str, ok: bool = True, metadata: Dict[str, Any])`

Provider contract:

- `list_skills() -> List[SkillDescriptor]`
- `invoke(call: SkillCall, context: Dict[str, Any]) -> SkillResult`

Runtime behavior note:

- If `SkillResult.metadata["fallback"]` is truthy, orchestrator treats this as "not handled" and returns fallback control to legacy eval path.

### 3. `llm` (`LLMProviderV1`)

Defined in `src/capability_types/llm_v1.py`.

Data contracts:

- `LLMRequest(prompt: str, model: str = "gpt-5.4", max_output_tokens: int = 6000, reasoning_effort: str = "medium", metadata: Dict[str, Any])`
- `LLMResponse(text: str, provider: str = "", model: str = "", finish_reason: str = "", raw: Optional[Any] = None)`

Provider contract:

- `generate(request: LLMRequest) -> LLMResponse`

### 4. `memory` (`MemoryProviderV1`)

Defined in `src/capability_types/memory_v1.py`.

Data contracts:

- `MemoryQueryHit(time_text: str, document: str, distance: float = 0.0)`

Provider contract:

- `remember(content: str, time_text: str = "") -> str`
- `query_rows(query_text: str, k: int) -> List[MemoryQueryHit]`
- `query_text(query_text: str, k: int) -> str`

### 5. `search` (`SearchProviderV1`)

Defined in `src/capability_types/search_v1.py`.

Data contracts:

- `SearchHit(title: str, url: str, snippet: str = "")`

Provider contract:

- `search(query_text: str, max_results: int = 10) -> List[SearchHit]`

### 6. `authn` (`AuthNProviderV1`)

Defined in `src/capability_types/authn_v1.py`.

Data contracts:

- `AuthNResult(accepted_payload: str, actor: str = "", channel: str = "", consumed: bool = False, authenticated: bool = False)`

Provider contract:

- `bootstrap()`
- `authenticate(raw_msg: str, source_channel: str) -> AuthNResult`

### 7. `authz` (`AuthZProviderV1`)

Defined in `src/capability_types/authz_v1.py`.

Data contracts:

- `AuthZDecision(capability: str, allowed: bool, role: str, reason: str)`

Provider contract:

- `decide(capability: str, actor: str = "", channel: str = "", target: str = "") -> AuthZDecision`
- `describe_policy(actor: str = "", channel: str = "") -> str`
- `mutate(actor: str, channel: str, action: str, role: str = "", capability: str = "", user: str = "") -> Tuple[bool, str]`

## Component Registration Contract

`register_component(...)` and `ComponentRegistry.register(...)` enforce:

1. Supported interface ID.
2. Non-empty `component_id`.
3. Valid semver `api_version`.
4. Interface-major compatibility (descriptor major must equal supported interface major).
5. No duplicate `(interface, component_id, api_version)` registration.
6. For class/object registrations:
   - class/object must declare `component_id` and `api_version`
   - declared values must match descriptor
   - required methods for interface major must be present

Function factory note:

- Callable factory functions remain supported for backward compatibility; strict method-shape validation is applied to class/object registrations.

## Component Resolution Contract

`ComponentRegistry.resolve(interface_name, component_id="", api_major=None)`:

- Defaults `api_major` to supported major for the interface.
- Filters by interface + major (+ component_id when provided).
- Selects best candidate by:
  1. `metadata.priority` (higher first)
  2. semver (newer first)
  3. component id (lexicographic tiebreaker)

## Runtime Execution Contract (Registry Mode)

Controlled by `METTACLAW_RUNTIME_MODE`:

- `legacy`: existing runtime paths
- `registry`: orchestrator + self-registering components

`execute_skill_command(...)` behavior in registry mode:

1. Parse command into `(skill_name, args)`.
2. Resolve skill descriptor.
3. Validate required argument count from descriptor.
4. Enforce AuthZ on descriptor `required_capability` (when present).
5. Invoke skill provider.
6. If provider returns `metadata.fallback=true`, return fallback control (`None`) to legacy eval.

## Runtime Default Selection API

Defined in `src/runtime/defaults.py` and exported from `src/runtime/__init__.py`.

- `runtime.getDefault(interface_name)` / `runtime.get_default(interface_name)`
  - Returns explicit override from `METTACLAW_<INTERFACE>_COMPONENT` when present.
  - Otherwise resolves the registry default for the interface by priority/version.
- `runtime.setDefault(interface_name, component_id)` / `runtime.set_default(interface_name, component_id)`
  - Validates component existence by interface (unless `validate=False`).
  - Persists override to `METTACLAW_<INTERFACE>_COMPONENT`.
  - Passing an empty component id clears override and falls back to resolved default.

## Source of Truth

The source files listed in the Scope section are authoritative; this document is a maintained human-readable contract summary.
