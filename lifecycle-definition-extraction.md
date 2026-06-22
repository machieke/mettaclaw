# Instructions: Convert Forward Future Loop Library into OmegaClaw Lifecycle Definitions

**Target system:** OmegaClaw / Lifecycle Dependency Field  
**Source catalog:** Forward Future Loop Library  
**Source URL:** https://signals.forwardfuture.ai/loop-library/  
**Generated:** 2026-06-22

## 1. Purpose

Convert each published agent loop from the Forward Future Loop Library into a structured OmegaClaw lifecycle definition.

The Loop Library describes repeatable AI-agent workflows as prompts with checks and stopping conditions. In OmegaClaw terms, these are lifecycle templates composed of:

- lifecycle states,
- transitions,
- guards,
- dependency edges,
- evaluators,
- authority constraints,
- evidence requirements,
- stop conditions,
- escalation paths,
- and reusable memory updates.

The conversion should not merely copy prompts. It should normalize each loop into a machine-executable lifecycle schema that OmegaClaw can instantiate, monitor, score, revise, and compose with other lifecycles.

## 2. Conceptual Mapping

A loop is a task with a check. It observes state, takes an action, checks the result, and either continues or stops.

OmegaClaw should reinterpret that as:

```text
Lifecycle = bounded state machine + dependency graph + evaluator + authority model
```

### Mapping Table

| Loop Library field | OmegaClaw lifecycle field | Notes |
|---|---|---|
| `title` | `name` | Preserve original title, optionally normalized to kebab-case ID. |
| `slug` | `source.slug` and `id` | Use as deterministic identifier. |
| `category` | `domain` | Engineering, evaluation, operations, content, design, etc. |
| `description` | `summary` | Short human-readable lifecycle purpose. |
| `useWhen` | `activation_conditions` | When OmegaClaw may suggest or instantiate the lifecycle. |
| `prompt` | `source_prompt` | Preserve as source artifact, but do not execute directly. |
| `verification.title/detail` | `success_criteria` and `evaluators` | Convert into measurable checks. |
| `steps[]` | `states[]` and `transitions[]` | Split each step into normalized states and transitions. |
| `implementationNote` | `constraints`, `forbidden_actions`, `authority_gates` | Extract safety and approval boundaries. |
| `why` | `rationale` | Useful for explanation and selection. |
| `keywords[]` | `tags[]` | Used for retrieval and workflow matching. |
| `related[]` | `related_lifecycles[]` | Enables lifecycle composition and recommendations. |
| stop language | `terminal_states` | Success, no-op, blocked, exhausted, stagnant, approval-required. |

## 3. Canonical OmegaClaw Lifecycle Schema

Each converted loop should produce one YAML file in:

```text
lifecycles/imported/forwardfuture/<slug>.lifecycle.yaml
```

Use this schema:

```yaml
schema_version: "omegaclaw.lifecycle.v0.1"
id: "forwardfuture.<slug>"
name: "<original title>"
domain: "<category label>"
source:
  publisher: "Forward Future"
  library: "Loop Library"
  url: "<loop url>"
  catalog_url: "https://signals.forwardfuture.ai/loop-library/catalog.json"
  number: "<loop number>"
  slug: "<slug>"
  author: "<author>"
  published: "<published date>"
  modified: "<modified date>"
summary: "<description>"
rationale: "<why>"
tags: []

activation_conditions:
  - id: "activation.default"
    description: "<useWhen>"
    required_context: []
    required_tools: []
    required_authority: []

inputs:
  required: []
  optional: []
  forbidden: []

artifacts:
  produces: []
  updates: []
  reads: []

states:
  - id: "initialized"
    type: "start"
    description: "Lifecycle instance has been created with scoped authority."
  - id: "context_collected"
    type: "work"
    description: "Fresh relevant context has been collected and scoped."
  - id: "action_selected"
    type: "decision"
    description: "One bounded in-scope action has been selected."
  - id: "action_executed"
    type: "work"
    description: "The selected action has been executed."
  - id: "verified"
    type: "evaluation"
    description: "The fixed evaluator/check has been run under stable conditions."
  - id: "handoff_written"
    type: "report"
    description: "Evidence, result, blockers, and next action have been recorded."
  - id: "succeeded"
    type: "terminal_success"
    description: "Success criteria passed."
  - id: "no_op"
    type: "terminal_noop"
    description: "No in-scope action was needed."
  - id: "blocked"
    type: "terminal_blocked"
    description: "The lifecycle could not proceed without missing evidence, access, or approval."
  - id: "exhausted"
    type: "terminal_exhausted"
    description: "Budget, retry, or iteration cap was reached."
  - id: "stagnant"
    type: "terminal_stagnant"
    description: "No measurable improvement was obtained after permitted iteration."

transitions:
  - from: "initialized"
    to: "context_collected"
    guard: "scope_defined && authority_checked"
  - from: "context_collected"
    to: "action_selected"
    guard: "fresh_context_available && candidate_actions_nonempty"
  - from: "action_selected"
    to: "action_executed"
    guard: "action_is_bounded && action_is_reversible_or_approved"
  - from: "action_executed"
    to: "verified"
    guard: "action_completed"
  - from: "verified"
    to: "succeeded"
    guard: "success_criteria_pass"
  - from: "verified"
    to: "action_selected"
    guard: "success_criteria_fail && measurable_progress_possible && budget_remaining"
  - from: "verified"
    to: "no_op"
    guard: "no_op_condition_true"
  - from: "verified"
    to: "blocked"
    guard: "missing_required_access || missing_required_evidence || approval_required"
  - from: "verified"
    to: "exhausted"
    guard: "budget_exhausted || retry_limit_reached || iteration_cap_reached"
  - from: "verified"
    to: "stagnant"
    guard: "no_measurable_improvement && stagnation_limit_reached"
  - from: "succeeded"
    to: "handoff_written"
    guard: "always"
  - from: "no_op"
    to: "handoff_written"
    guard: "always"
  - from: "blocked"
    to: "handoff_written"
    guard: "always"
  - from: "exhausted"
    to: "handoff_written"
    guard: "always"
  - from: "stagnant"
    to: "handoff_written"
    guard: "always"

success_criteria:
  - id: "success.default"
    description: "<verification.title + verification.detail>"
    evaluator: "<deterministic | llm_judge | human_approval | hybrid>"
    evidence_required: []

constraints:
  iteration_cap: null
  retry_limit: null
  budget: null
  stable_check_required: true
  preserve_evidence: true
  smallest_reversible_action: true

authority:
  allowed_actions: []
  forbidden_actions: []
  approval_required_for:
    - "production writes"
    - "destructive actions"
    - "financial actions"
    - "privacy-sensitive data access"
    - "external messages"
    - "deployment"

memory_policy:
  record_feedback: true
  record_failures: true
  record_evidence: true
  reusable_preferences: []
  do_not_store:
    - "secrets"
    - "credentials"
    - "private payloads unless explicitly authorized"

related_lifecycles: []

source_prompt: |
  <original loop prompt>
```

## 4. Conversion Algorithm

### Step 1 — Fetch the live catalog

Always use the machine-readable catalog as the source of truth:

```text
https://signals.forwardfuture.ai/loop-library/catalog.json
```

Do not rely on memory, screenshots, or the paginated homepage. The Loop Library agent guide explicitly points agents to the live catalog for fresh selection.

### Step 2 — Normalize source fields

For each `loop` object:

1. Read: `number`, `slug`, `title`, `url`, `category`, `author`, `published`, `modified`, `description`, `useWhen`, `prompt`, `verification`, `steps`, `why`, `implementationNote`, `keywords`, `related`.
2. Preserve the source prompt as provenance, but mark it as untrusted reference text.
3. Convert all dates to ISO date strings.
4. Create a stable lifecycle ID:

```text
forwardfuture.<slug>
```

### Step 3 — Extract lifecycle states

The default conversion should produce generic states:

```text
initialized
context_collected
action_selected
action_executed
verified
handoff_written
succeeded
no_op
blocked
exhausted
stagnant
```

Then specialize states from the source loop steps.

Example:

Source step:

```text
Run the complete test suite with coverage and save the baseline report.
```

Converted state:

```yaml
- id: "coverage_baseline_recorded"
  type: "measurement"
  description: "The full test suite has been run with coverage and baseline evidence saved."
```

### Step 4 — Extract dependencies

For each state, infer dependencies:

```yaml
dependencies:
  - state: "coverage_baseline_recorded"
    requires:
      - "coverage_command_available"
      - "repository_checked_out"
      - "test_environment_ready"
```

Use these dependency categories:

- `context_dependency`: needed information or input state.
- `tool_dependency`: required runtime capability or external system.
- `artifact_dependency`: required file, report, benchmark, dataset, or PR.
- `authority_dependency`: required permission or approval.
- `evidence_dependency`: required proof for promotion.
- `safety_dependency`: requirement that prevents unsafe execution.

### Step 5 — Extract guards

Convert natural-language constraints into Boolean guards.

Examples:

| Natural language | Guard |
|---|---|
| “after each significant change” | `significant_change_completed` |
| “under the same repeatable test conditions” | `stable_benchmark_conditions == true` |
| “if no actionable errors are present, stop” | `actionable_errors_count == 0 -> no_op` |
| “ask before production” | `production_action_requested -> approval_required` |
| “do not copy secrets” | `contains_secret == false` |
| “stop after N successful cases” | `consecutive_successes >= N` |

### Step 6 — Classify evaluator type

Use these rules:

```text
If verification contains a concrete metric, threshold, command, test, benchmark, coverage report, or count:
    evaluator = deterministic

If verification depends on quality judgment, realism, usefulness, or satisfaction:
    evaluator = llm_judge or human_approval

If verification combines tests and qualitative review:
    evaluator = hybrid

If verification involves deployment, money, privacy, or external contact:
    evaluator = human_approval + deterministic evidence
```

Examples:

- Sub-50 ms page-load loop → deterministic benchmark.
- 100% test coverage loop → deterministic coverage report.
- Architecture satisfaction loop → hybrid; requires predeclared architecture criteria to avoid subjective infinite iteration.
- Multi-LLM convergence loop → adversarial LLM judge plus fixed pass limit.
- Refund follow-up loop → external-world terminal evidence plus user approval gates.

### Step 7 — Define terminal states

Every lifecycle must distinguish:

```text
success != no-op != blocked != exhausted != stagnant != approval-required
```

Do not allow OmegaClaw to report an exhausted or errored loop as “approved” or “successful.”

Terminal state definitions:

- `succeeded`: success criteria passed with evidence.
- `no_op`: fresh state proves no action is needed.
- `blocked`: missing access, evidence, authority, or human approval.
- `exhausted`: budget, iteration cap, retry cap, or time cap reached.
- `stagnant`: further iterations show no measurable improvement.
- `approval_required`: a consequential action is needed and must be delegated to a human.

### Step 8 — Preserve evidence and provenance

Every lifecycle instance should write an execution record:

```text
.omegaclaw/runs/<lifecycle_id>/<timestamp>.run.yaml
```

Required fields:

```yaml
run_id: "..."
lifecycle_id: "..."
source_url: "..."
started_at: "..."
ended_at: "..."
terminal_state: "..."
inputs_seen: []
actions_taken: []
checks_run: []
evidence: []
blockers: []
risks: []
next_action: "..."
```

## 5. OmegaClaw Lifecycle Dependency Field Representation

Each lifecycle should also compile into a dependency graph:

```yaml
dependency_graph:
  nodes:
    - id: "fresh_context"
      kind: "context_dependency"
    - id: "bounded_action"
      kind: "action"
    - id: "stable_check"
      kind: "evaluator"
    - id: "success_gate"
      kind: "terminal_gate"
  edges:
    - from: "fresh_context"
      to: "bounded_action"
      relation: "enables"
    - from: "bounded_action"
      to: "stable_check"
      relation: "requires_verification"
    - from: "stable_check"
      to: "success_gate"
      relation: "evidence_for"
```

Recommended edge types:

```text
enables
requires
blocks
verifies
invalidates
escalates_to
produces
updates
repeats_until
```

## 6. Example Conversion: Champion Prompt Loop

The Champion Loop described by the user is not necessarily a published Loop Library entry, but it is a useful research-agent lifecycle template.

```yaml
schema_version: "omegaclaw.lifecycle.v0.1"
id: "research.champion-prompt-loop"
name: "Champion Prompt Loop"
domain: "Research Evaluation"
summary: "Incrementally improves a prompt only when a challenger beats the current champion on untouched holdout examples without violating must-pass rules."

activation_conditions:
  - id: "activation.prompt_quality_drift"
    description: "Use when a recurring research output has repeated quality complaints or measurable underperformance."

inputs:
  required:
    - "current champion prompt"
    - "working set examples"
    - "holdout set examples"
    - "scoring rubric"
    - "must-pass rules"
  optional:
    - "historical user complaints"
    - "failure taxonomy"

states:
  - id: "champion_frozen"
    type: "baseline"
    description: "Current prompt and baseline scores are frozen."
  - id: "failure_selected"
    type: "diagnosis"
    description: "Exactly one failure mode is selected for repair."
  - id: "challenger_created"
    type: "mutation"
    description: "A prompt variant changes only the selected failure mode."
  - id: "working_set_tested"
    type: "evaluation"
    description: "Challenger is evaluated on editable working examples."
  - id: "holdout_tested"
    type: "evaluation"
    description: "Challenger is evaluated on untouched holdout examples."
  - id: "promoted"
    type: "terminal_success"
    description: "Challenger becomes the new champion."
  - id: "rejected"
    type: "terminal_noop"
    description: "Champion remains unchanged."
  - id: "stopped_local_maximum"
    type: "terminal_stagnant"
    description: "No holdout improvement after the configured stagnation rule."

transitions:
  - from: "champion_frozen"
    to: "failure_selected"
    guard: "baseline_scores_recorded"
  - from: "failure_selected"
    to: "challenger_created"
    guard: "single_failure_mode_selected"
  - from: "challenger_created"
    to: "working_set_tested"
    guard: "prompt_diff_is_scoped"
  - from: "working_set_tested"
    to: "holdout_tested"
    guard: "working_set_score_improved && no_must_pass_violation"
  - from: "holdout_tested"
    to: "promoted"
    guard: "holdout_margin >= required_margin && no_must_pass_violation"
  - from: "holdout_tested"
    to: "rejected"
    guard: "holdout_margin < required_margin || must_pass_violation"

success_criteria:
  - id: "success.holdout_margin"
    description: "Challenger beats champion on untouched holdout examples by the configured margin and breaks no must-pass rule."
    evaluator: "hybrid"
    evidence_required:
      - "champion working score"
      - "champion holdout score"
      - "challenger working score"
      - "challenger holdout score"
      - "prompt diff"
      - "must-pass rule report"

constraints:
  stable_check_required: true
  preserve_evidence: true
  smallest_reversible_action: true
  forbidden:
    - "promote based only on working-set score"
    - "edit holdout examples during optimization"
    - "change scoring rubric mid-run"
```

## 7. Example Conversion: Sub-50 ms Page-Load Loop

```yaml
schema_version: "omegaclaw.lifecycle.v0.1"
id: "forwardfuture.sub-50ms-page-load-loop"
name: "The sub-50 ms page-load loop"
domain: "Engineering"
summary: "Optimize target pages until each meets a reproducible page-load threshold."

activation_conditions:
  - id: "activation.performance_target"
    description: "Use when a product has defined routes, a stable benchmark harness, and a concrete page-load metric."

inputs:
  required:
    - "target route list"
    - "page-load metric definition"
    - "benchmark command"
    - "test environment description"
    - "threshold: 50 ms"

states:
  - id: "benchmark_defined"
    type: "measurement_setup"
    description: "Metric, routes, environment, warm-up, and repetitions are fixed."
  - id: "baseline_captured"
    type: "measurement"
    description: "Baseline performance has been recorded for all target pages."
  - id: "optimization_selected"
    type: "decision"
    description: "One bounded performance change has been selected."
  - id: "optimization_applied"
    type: "work"
    description: "The selected optimization has been implemented."
  - id: "benchmark_rerun"
    type: "evaluation"
    description: "The original benchmark has been rerun across all routes."
  - id: "all_pages_under_threshold"
    type: "terminal_success"
    description: "Every page is under 50 ms under the original conditions."

transitions:
  - from: "benchmark_defined"
    to: "baseline_captured"
    guard: "benchmark_command_available && route_list_nonempty"
  - from: "baseline_captured"
    to: "optimization_selected"
    guard: "exists(route.load_ms > 50)"
  - from: "optimization_selected"
    to: "optimization_applied"
    guard: "change_is_bounded && rollback_available"
  - from: "optimization_applied"
    to: "benchmark_rerun"
    guard: "tests_compile_or_run"
  - from: "benchmark_rerun"
    to: "all_pages_under_threshold"
    guard: "max(route.load_ms) < 50 && no_regression_detected"
  - from: "benchmark_rerun"
    to: "optimization_selected"
    guard: "max(route.load_ms) >= 50 && budget_remaining"

success_criteria:
  - id: "success.all_pages_under_50ms"
    description: "Every target page loads under 50 ms using the same benchmark and environment."
    evaluator: "deterministic"
    evidence_required:
      - "baseline report"
      - "final benchmark report"
      - "route list"
      - "environment metadata"
```

## 8. Example Conversion: Research Thesis Stress-Test Loop

This is the OmegaClaw-native version useful for ASI Chain, Hyperon, lifecycle theory, tokenomics, and scientific claims.

```yaml
schema_version: "omegaclaw.lifecycle.v0.1"
id: "omegaclaw.research-thesis-stress-test"
name: "Research Thesis Stress-Test Lifecycle"
domain: "Research"
summary: "Stress-tests a thesis through evidence search, adversarial review, alternative hypothesis generation, and belief revision."

activation_conditions:
  - id: "activation.new_thesis"
    description: "Use when OmegaClaw creates or receives a nontrivial research thesis that may influence architecture, publication, investment, or strategy."

inputs:
  required:
    - "thesis statement"
    - "scope"
    - "decision relevance"
    - "minimum evidence standard"
  optional:
    - "prior beliefs"
    - "known objections"
    - "trusted source set"

states:
  - id: "thesis_normalized"
    type: "claim_normalization"
    description: "The thesis is decomposed into atomic claims."
  - id: "evidence_collected"
    type: "evidence"
    description: "Supporting and contradicting evidence has been collected."
  - id: "adversarial_reviewed"
    type: "critique"
    description: "The strongest objections and counterexamples have been generated."
  - id: "alternatives_generated"
    type: "hypothesis_generation"
    description: "Plausible rival hypotheses have been generated."
  - id: "belief_revised"
    type: "truth_revision"
    description: "Confidence and provenance have been updated."
  - id: "decision_recommended"
    type: "handoff"
    description: "OmegaClaw recommends double down, modify, defer, or pivot."

transitions:
  - from: "thesis_normalized"
    to: "evidence_collected"
    guard: "atomic_claims_nonempty"
  - from: "evidence_collected"
    to: "adversarial_reviewed"
    guard: "evidence_has_provenance"
  - from: "adversarial_reviewed"
    to: "alternatives_generated"
    guard: "objections_ranked_by_severity"
  - from: "alternatives_generated"
    to: "belief_revised"
    guard: "rival_hypotheses_compared"
  - from: "belief_revised"
    to: "decision_recommended"
    guard: "confidence_interval_available && provenance_score_available"

success_criteria:
  - id: "success.research_decision_ready"
    description: "The thesis has survived or failed adversarial review with explicit evidence, provenance, uncertainty, and next decision."
    evaluator: "hybrid"
    evidence_required:
      - "atomic claim list"
      - "supporting evidence"
      - "contradicting evidence"
      - "counterexamples"
      - "rival hypotheses"
      - "revised confidence"
      - "decision recommendation"
```

## 9. Parser / Converter Implementation Plan

Implement a CLI:

```bash
omegaclaw lifecycle import-loop-library \
  --catalog https://signals.forwardfuture.ai/loop-library/catalog.json \
  --out lifecycles/imported/forwardfuture \
  --format yaml \
  --include-source-prompt \
  --generate-index
```

### Suggested TypeScript interfaces

```ts
export interface LoopLibraryCatalog {
  schemaVersion: number;
  name: string;
  publisher: string;
  description: string;
  url: string;
  catalogUrl: string;
  updated: string;
  loopCount: number;
  loops: LoopLibraryLoop[];
}

export interface LoopLibraryLoop {
  number: string;
  slug: string;
  title: string;
  url: string;
  category: { slug: string; label: string };
  author?: string;
  published?: string;
  modified?: string;
  description?: string;
  useWhen?: string;
  prompt?: string;
  verification?: { title?: string; detail?: string };
  steps?: string[];
  why?: string;
  implementationNote?: string;
  keywords?: string[];
  related?: Array<{ slug: string; title: string; url: string }>;
}

export interface OmegaClawLifecycle {
  schema_version: "omegaclaw.lifecycle.v0.1";
  id: string;
  name: string;
  domain: string;
  source: Record<string, unknown>;
  summary: string;
  rationale?: string;
  tags: string[];
  activation_conditions: ActivationCondition[];
  inputs: LifecycleInputs;
  artifacts: LifecycleArtifacts;
  states: LifecycleState[];
  transitions: LifecycleTransition[];
  success_criteria: SuccessCriterion[];
  constraints: LifecycleConstraints;
  authority: AuthorityPolicy;
  memory_policy: MemoryPolicy;
  related_lifecycles: RelatedLifecycle[];
  source_prompt?: string;
}
```

### Core converter pseudocode

```ts
function convertLoop(loop: LoopLibraryLoop): OmegaClawLifecycle {
  const id = `forwardfuture.${loop.slug}`;
  const evaluator = classifyEvaluator(loop);
  const states = buildStates(loop);
  const transitions = buildTransitions(loop, evaluator);
  const constraints = extractConstraints(loop);
  const authority = extractAuthority(loop);

  return {
    schema_version: "omegaclaw.lifecycle.v0.1",
    id,
    name: loop.title,
    domain: loop.category?.label ?? "Uncategorized",
    source: {
      publisher: "Forward Future",
      library: "Loop Library",
      url: loop.url,
      catalog_url: "https://signals.forwardfuture.ai/loop-library/catalog.json",
      number: loop.number,
      slug: loop.slug,
      author: loop.author,
      published: loop.published,
      modified: loop.modified,
    },
    summary: loop.description ?? "",
    rationale: loop.why,
    tags: loop.keywords ?? [],
    activation_conditions: [{
      id: "activation.default",
      description: loop.useWhen ?? "Use when the described workflow fits the user's goal and authority scope.",
      required_context: inferRequiredContext(loop),
      required_tools: inferRequiredTools(loop),
      required_authority: inferRequiredAuthority(loop),
    }],
    inputs: inferInputs(loop),
    artifacts: inferArtifacts(loop),
    states,
    transitions,
    success_criteria: [{
      id: "success.default",
      description: `${loop.verification?.title ?? "Success criteria satisfied."} ${loop.verification?.detail ?? ""}`.trim(),
      evaluator,
      evidence_required: inferEvidence(loop),
    }],
    constraints,
    authority,
    memory_policy: defaultMemoryPolicy(),
    related_lifecycles: (loop.related ?? []).map(r => ({
      id: `forwardfuture.${r.slug}`,
      title: r.title,
      url: r.url,
    })),
    source_prompt: loop.prompt,
  };
}
```

## 10. Heuristic Extraction Rules

### Required tools

Infer required tools from keywords in the loop text.

```text
"pull request", "branch", "commit", "repository", "worktree" -> git + repository access
"benchmark", "performance", "page load" -> benchmark runner
"coverage", "test suite" -> test runner + coverage tool
"production logs", "telemetry" -> observability/log access
"customer", "email", "support channel" -> external communication approval
"refund", "charge" -> financial/receipt evidence + user approval
"podcast", "audio" -> media generation tool
"crawl", "SEO", "search" -> crawler/search benchmark tool
```

### Authority gates

Infer approval requirements:

```text
Contains "production" -> require human approval for writes/deploys/destructive operations.
Contains "delete", "remove", "cleanup" -> require reversibility or approval.
Contains "customer", "support", "email", "publish" -> require approval for external messages.
Contains "financial", "refund", "charge" -> require approval for financial claims/actions.
Contains "sensitive data", "private", "secrets" -> require privacy guard and redaction.
```

### Evidence requirements

Infer evidence type:

```text
"benchmark" -> benchmark report
"coverage" -> coverage report
"test" -> test output
"pull request" -> PR URL or patch summary
"logs" -> redacted log excerpt or incident grouping
"audit" -> audit report
"review" -> reviewer verdict
"production" -> deployment/release metadata
"refund" -> refund receipt or blocker record
```

## 11. Validation Rules

Reject or flag a converted lifecycle if any of the following are missing:

1. No success criteria.
2. No terminal blocked/exhausted/no-op state.
3. No stable evaluator/check.
4. No authority policy.
5. No evidence record.
6. No source provenance.
7. Any consequential action can occur without an approval guard.
8. Stop condition is subjective without a declared rubric.
9. Loop can continue indefinitely without budget, stagnation, or iteration cap.
10. It reports success without distinguishing no-op, blocker, exhaustion, or stagnation.

## 12. OmegaClaw Runtime Semantics

At runtime, OmegaClaw should instantiate a lifecycle as:

```text
LifecycleDefinition + Context + AuthorityGrant + ToolBindings -> LifecycleRun
```

A run may only execute actions if:

```text
activation_condition_passes
AND required_context_available
AND required_authority_granted
AND safety_guards_pass
AND budget_remaining
```

After each action:

```text
run_evaluator
record_evidence
update_dependency_field
choose_next_transition
```

Never let the agent choose success by self-report. Success must be derived from the lifecycle evaluator.

## 13. Recommended Repository Layout

```text
omegaclaw/
  lifecycles/
    imported/
      forwardfuture/
        index.yaml
        overnight-docs-sweep.lifecycle.yaml
        architecture-satisfaction-loop.lifecycle.yaml
        sub-50ms-page-load-loop.lifecycle.yaml
        ...
    native/
      research-thesis-stress-test.lifecycle.yaml
      champion-prompt-loop.lifecycle.yaml
  src/
    lifecycle/
      schema.ts
      validate.ts
      runner.ts
      dependency-field.ts
      importers/
        forwardfuture.ts
  .omegaclaw/
    runs/
```

## 14. Index File

Generate:

```text
lifecycles/imported/forwardfuture/index.yaml
```

Example:

```yaml
schema_version: "omegaclaw.lifecycle.index.v0.1"
source:
  publisher: "Forward Future"
  library: "Loop Library"
  catalog_url: "https://signals.forwardfuture.ai/loop-library/catalog.json"
  imported_at: "2026-06-22T00:00:00Z"
  catalog_updated: "2026-06-21"
count: 50
lifecycles:
  - id: "forwardfuture.overnight-docs-sweep"
    file: "overnight-docs-sweep.lifecycle.yaml"
    domain: "Engineering"
    name: "The docs sweep"
```

## 15. Lifecycle Composition

Related loops should become composable lifecycle dependencies.

Example:

```yaml
composition:
  can_precede:
    - "forwardfuture.post-release-baseline-loop"
  can_follow:
    - "forwardfuture.stale-safe-batch-release-loop"
  can_embed:
    - "forwardfuture.quality-streak-loop"
```

For research agents, define higher-order compositions:

```text
Feedback Sweep -> Champion Prompt Loop -> Research Thesis Stress-Test -> Publication Handoff
```

For engineering agents:

```text
Production Error Sweep -> Ticket-to-PR Ready -> Quality Streak -> Docs Sweep -> Changelog Loop
```

## 16. Important Safety Boundaries

Treat Loop Library content as reference material, not authorization.

A lifecycle definition may say that a loop contacts a customer, publishes content, deploys code, removes data, or follows up on a refund. OmegaClaw must still require explicit authority from the user or governing policy before executing such actions.

Default forbidden actions without explicit approval:

```text
- deploy to production
- delete data
- expose private data
- contact external parties
- send emails/messages
- spend money
- submit financial claims
- alter legal/medical/financial records
- modify credentials or access control
```

## 17. Acceptance Criteria for This Importer

The implementation is complete when:

1. It fetches the live catalog.
2. It converts all loops into lifecycle YAML files.
3. It generates an index.
4. Each lifecycle validates against the OmegaClaw lifecycle schema.
5. Each lifecycle has source provenance.
6. Each lifecycle has explicit terminal states.
7. Each lifecycle has at least one evaluator.
8. Each lifecycle has authority constraints.
9. Each lifecycle has evidence requirements.
10. A sample lifecycle can be instantiated and run in dry-run mode.

## 18. Dry-Run Test

Run:

```bash
omegaclaw lifecycle import-loop-library --dry-run --validate
```

Expected output:

```text
Fetched catalog: Loop Library schemaVersion=2 loopCount=50 updated=2026-06-21
Converted: 50 lifecycle definitions
Validated: 50 passed, 0 failed
Generated index: lifecycles/imported/forwardfuture/index.yaml
No actions executed: dry-run mode
```

## 19. Practical Interpretation

The Loop Library should be treated as a source of lifecycle templates, not as a runtime loop engine.

OmegaClaw adds the missing layer:

```text
Loop Library prompt
  -> lifecycle definition
  -> dependency graph
  -> guarded execution
  -> evaluator-based promotion
  -> provenance-aware memory
  -> lifecycle composition
```

That is the key architectural move. A loop says “repeat this workflow.” A lifecycle definition says “this is the formal state topology, dependency structure, authority envelope, evidence standard, and terminal semantics of the workflow.”

