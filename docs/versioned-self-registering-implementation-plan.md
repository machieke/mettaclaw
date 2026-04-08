# Versioned + Self-Registering Architecture Implementation Plan

## Purpose
This plan defines an incremental migration from the current runtime to a versioned, self-registering component architecture covering:

- communication channels
- skills
- LLM providers
- memory providers
- authentication (AuthN)
- authorization (AuthZ)

The plan is designed to avoid big-bang rewrites and preserve current behavior while introducing contract-driven extensibility.

## Current Baseline (for reference)
Primary runtime flow and integration points currently live in:

- `run.metta`
- `lib_mettaclaw.metta`
- `src/loop.metta`
- `src/channels.metta`
- `src/helper.py`
- `src/auth_runtime.py`
- `src/capabilities_runtime.py`
- `src/policy_management.py`

Current tests used as baseline:

- `tests/test_security_regression.py`
- `tests/test_llm_provider_resolution.py`
- `tests/test_memory_store.py`

## Phased Implementation

| Phase | Objective | Implementation Tasks | Validation and Regression | Exit Criteria |
|---|---|---|---|---|
| 0 | Baseline freeze | Capture current behavior, preserve legacy code paths, document current env/config behavior and startup sequence. | Run existing tests in CI and store baseline outputs for comparison. | Baseline report captured and approved. |
| 1 | Versioned contracts and central registry | Add `src/runtime/contracts/` for `commchannel_v1`, `skill_v1`, `llm_v1`, `memory_v1`, `authn_v1`, `authz_v1`; add `src/runtime/registry.py` with component descriptors and semver major compatibility checks; add registration decorator. | Unit tests for registry resolution, duplicate IDs, invalid descriptors, unsupported major versions, and thread-safety. | Registry can register/resolve components reliably with strict validation. |
| 2 | Adapter layer for existing implementations | Implement adapters around current IRC/Mattermost, current LLM dispatch, Chroma memory store, one-time-secret auth, and policy engine so each is exposed as a v1 component. | Contract tests per component interface and parity checks against existing behavior. | All core components self-register as v1 providers. |
| 3 | Bootloader and orchestrator | Add `src/runtime/loader.py` to discover/import component modules; add `src/runtime/orchestrator.py` for unified flow `receive -> authn -> authz(intercept) -> llm -> skill-exec -> authz(enforce) -> send`; introduce `METTACLAW_RUNTIME_MODE=legacy|registry`. | Integration tests with fake providers and end-to-end flow tests in both runtime modes. | Registry mode works behind feature flag; legacy mode remains default. |
| 4 | Skill interface and dynamic skill catalog | Define `SkillV1` descriptors with capability mapping and argument schema; generate skill prompt catalog dynamically from registry instead of static hardcoded list. | Tests for skill metadata rendering, argument validation, and capability mapping correctness. | Skills become self-registering with explicit metadata and policy linkage. |
| 5 | Cutover runtime paths | Replace hardcoded channel send/receive branching with orchestrator gateway calls; reduce duplicated glue between helper/security wrappers. | Golden transcript parity tests for legacy vs registry mode and failure-path integration tests. | Registry mode is default; legacy mode retained as rollback path. |
| 6 | Cleanup and deprecation | Remove dead code paths after soak period; finalize docs for extension and registration conventions. | Full CI + container smoke tests + persistence compatibility checks. | Legacy mode removed or explicitly frozen by policy decision. |

## Validation Strategy

1. Contract validation tests
   Verify each registered component satisfies required interface methods and metadata for its declared API version.
2. Version compatibility tests
   Verify runtime rejects unsupported major versions and resolves compatible versions deterministically.
3. Behavioral parity tests
   Verify key flows produce equivalent outcomes in `legacy` and `registry` modes.
4. Integration tests
   Verify full orchestration pipeline with fake providers and with real adapter wiring.
5. Persistence compatibility tests
   Verify existing policy and memory files remain readable/writable without migration loss.
6. Failure-mode tests
   Verify clear errors for missing required providers and safe degradation for optional providers.

## Regression Test Matrix

| Area | Existing Coverage | New Required Coverage |
|---|---|---|
| AuthN/AuthZ | `test_security_regression.py` | Contract tests for AuthN/AuthZ interfaces, mode parity tests, interceptor parity tests |
| LLM | `test_llm_provider_resolution.py` | Contract tests for each provider adapter and request/response schema validation |
| Memory | `test_memory_store.py` | Memory interface contract tests and fallback-path regression tests |
| Channels | Partial implicit coverage | Channel contract tests (start/poll/send/stop), dispatch fallback tests, mode parity tests |
| Skills | Prompt static checks only | Dynamic skill catalog tests, arg-schema validation tests, policy capability mapping tests |
| Runtime lifecycle | Implicit | Bootloader idempotency, duplicate registration prevention, startup/shutdown smoke tests |

## Release Gates (per PR)

1. Full `pytest` suite green in both runtime modes.
2. Contract-test matrix green for all registered components.
3. No breaking changes to external MeTTa entrypoints before Phase 5.
4. Rollback verification: switching to `METTACLAW_RUNTIME_MODE=legacy` restores baseline behavior.

## Suggested Delivery Order (next sprint sequence)

1. Phase 1: contracts + registry
2. Phase 2: adapters for existing components
3. Phase 3: bootloader + orchestrator behind feature flag

This order gives an early stable platform for migration while minimizing regression risk.

## Execution Progress

### Completed

- Phase 1 foundation implemented:
  - `src/runtime/contracts/*_v1.py`
  - `src/runtime/registry.py`
  - `register_component` decorator + semver/major validation
- Phase 2 adapters implemented and self-registering:
  - commchannel, skill, llm, memory, authn, authz adapters in `src/runtime/adapters/`
- Phase 3 bootloader/orchestrator implemented behind `METTACLAW_RUNTIME_MODE=legacy|registry`.
- Phase 4 dynamic skill catalog enabled:
  - `getSkills` now resolved through runtime skill component metadata in registry mode.
- Additional contract hardening implemented:
  - registration-time interface-method validation for class/object components.

### In Progress

- Phase 5 cutover and parity:
  - channel send/receive already routed through orchestrator in registry mode.
  - skill execution now attempts registry provider path first and safely falls back to legacy eval.
  - skill execution now also enforces AuthZ capability checks at execution time using skill descriptor metadata.
  - skill execution now validates descriptor-required arguments before invocation.
  - static skill catalog expanded to include legacy file/shell skills so registry filtering does not drop them.
  - direct registry-side execution added for `search`, `episodes`, `shell`, `read-file`, `write-file`, and `append-file`.
  - duplicated `security_runtime` glue reduced by shimming to `helper` as the single integration path.

### Latest Validation Snapshot

- Full regression suite: `pytest -q`
- Current status: `69 passed, 1 skipped`
