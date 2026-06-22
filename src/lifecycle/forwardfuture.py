from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

try:
    import yaml
except ImportError:  # pragma: no cover - exercised only in minimal installs.
    yaml = None


CATALOG_URL = "https://signals.forwardfuture.ai/loop-library/catalog.json"
SCHEMA_VERSION = "omegaclaw.lifecycle.v0.1"
INDEX_SCHEMA_VERSION = "omegaclaw.lifecycle.index.v0.1"
USER_AGENT = "OmegaClaw-Lifecycle-Importer/0.1"


DEFAULT_APPROVAL_GATES = [
    "production writes",
    "destructive actions",
    "financial actions",
    "privacy-sensitive data access",
    "external messages",
    "deployment",
]

DEFAULT_FORBIDDEN_ACTIONS = [
    "deploy to production without explicit approval",
    "delete data without reversibility or approval",
    "expose private data",
    "contact external parties without approval",
    "send emails or messages without approval",
    "spend money",
    "submit financial claims",
    "alter legal, medical, or financial records without approval",
    "modify credentials or access control without approval",
]


class CatalogFetchError(RuntimeError):
    """Raised when the live Loop Library catalog cannot be fetched."""


class LifecycleValidationError(ValueError):
    """Raised when lifecycle definitions fail validation."""


class LiteralString(str):
    """Marker used to emit selected YAML strings in block style."""


if yaml is not None:

    class _LifecycleDumper(yaml.SafeDumper):
        pass

    def _represent_literal(dumper: Any, value: LiteralString) -> Any:
        return dumper.represent_scalar("tag:yaml.org,2002:str", value, style="|")

    _LifecycleDumper.add_representer(LiteralString, _represent_literal)
else:
    _LifecycleDumper = None


def fetch_catalog(catalog: str = CATALOG_URL, timeout: int = 30) -> Dict[str, Any]:
    """Fetch a catalog from an HTTP(S) URL or local JSON file path."""
    if catalog.startswith(("http://", "https://")):
        req = urllib.request.Request(
            catalog,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise CatalogFetchError(f"Could not fetch catalog {catalog}: {exc}") from exc

    path = Path(catalog)
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise CatalogFetchError(f"Could not read catalog {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise CatalogFetchError(f"Catalog {path} is not valid JSON: {exc}") from exc


def convert_catalog(
    catalog: Dict[str, Any],
    *,
    catalog_url: str = CATALOG_URL,
    include_source_prompt: bool = True,
    imported_at: Optional[str] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    loops = catalog.get("loops") or []
    if not isinstance(loops, list):
        raise LifecycleValidationError("Catalog field 'loops' must be a list.")

    lifecycles = [
        convert_loop(loop, catalog_url=catalog_url, include_source_prompt=include_source_prompt)
        for loop in loops
    ]
    index = build_index(
        catalog,
        lifecycles,
        catalog_url=catalog_url,
        imported_at=imported_at or utc_now_iso(),
    )
    return lifecycles, index


def convert_loop(
    loop: Dict[str, Any],
    *,
    catalog_url: str = CATALOG_URL,
    include_source_prompt: bool = True,
) -> Dict[str, Any]:
    slug = safe_slug(str(loop.get("slug") or loop.get("number") or "unnamed-loop"))
    loop_id = f"forwardfuture.{slug}"
    category = loop.get("category") or {}
    verification = loop.get("verification") or {}
    evaluator = classify_evaluator(loop)
    source_steps = [str(step) for step in loop.get("steps") or [] if str(step).strip()]
    state_steps = build_step_states(source_steps)
    states = default_states() + state_steps
    transitions = default_transitions() + build_step_transitions(state_steps)
    evidence = infer_evidence(loop)
    dependencies = infer_dependencies(loop, state_steps)

    lifecycle: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "id": loop_id,
        "name": str(loop.get("title") or slug.replace("-", " ").title()),
        "domain": str(category.get("label") or "Uncategorized"),
        "source": {
            "publisher": "Forward Future",
            "library": "Loop Library",
            "url": str(loop.get("url") or ""),
            "catalog_url": catalog_url,
            "number": str(loop.get("number") or ""),
            "slug": slug,
            "author": str(loop.get("author") or ""),
            "published": iso_date(loop.get("published")),
            "modified": iso_date(loop.get("modified")),
        },
        "summary": str(loop.get("description") or ""),
        "rationale": str(loop.get("why") or ""),
        "tags": [str(tag) for tag in loop.get("keywords") or []],
        "activation_conditions": [
            {
                "id": "activation.default",
                "description": str(
                    loop.get("useWhen")
                    or "Use when the described workflow fits the user's goal and authority scope."
                ),
                "required_context": infer_required_context(loop),
                "required_tools": infer_required_tools(loop),
                "required_authority": infer_required_authority(loop),
            }
        ],
        "inputs": infer_inputs(loop),
        "artifacts": infer_artifacts(loop),
        "states": states,
        "transitions": transitions,
        "dependencies": dependencies,
        "dependency_graph": build_dependency_graph(loop, dependencies),
        "success_criteria": [
            {
                "id": "success.default",
                "description": success_description(verification),
                "evaluator": evaluator,
                "evidence_required": evidence,
            }
        ],
        "constraints": extract_constraints(loop),
        "authority": extract_authority(loop),
        "memory_policy": default_memory_policy(loop),
        "related_lifecycles": [
            {
                "id": f"forwardfuture.{safe_slug(str(item.get('slug') or ''))}",
                "title": str(item.get("title") or ""),
                "url": str(item.get("url") or ""),
            }
            for item in loop.get("related") or []
        ],
        "composition": build_composition(loop),
    }

    if include_source_prompt:
        lifecycle["source_prompt"] = LiteralString(str(loop.get("prompt") or ""))

    return lifecycle


def write_import(
    lifecycles: List[Dict[str, Any]],
    index: Dict[str, Any],
    out_dir: Path,
    *,
    generate_index: bool = True,
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for lifecycle in lifecycles:
        slug = safe_slug(str(lifecycle.get("source", {}).get("slug") or lifecycle["id"].split(".")[-1]))
        path = out_dir / f"{slug}.lifecycle.yaml"
        path.write_text(dump_yaml(lifecycle), encoding="utf-8")
    if generate_index:
        (out_dir / "index.yaml").write_text(dump_yaml(index), encoding="utf-8")


def dump_yaml(data: Dict[str, Any]) -> str:
    if yaml is None:
        return json.dumps(data, indent=2, ensure_ascii=True) + "\n"
    return yaml.dump(
        data,
        Dumper=_LifecycleDumper,
        sort_keys=False,
        allow_unicode=False,
        width=1000,
    )


def validate_lifecycles(lifecycles: Iterable[Dict[str, Any]]) -> Tuple[int, List[str]]:
    errors: List[str] = []
    count = 0
    for lifecycle in lifecycles:
        count += 1
        errors.extend(validate_lifecycle(lifecycle))
    return count - len({err.split(":", 1)[0] for err in errors}), errors


def validate_lifecycle(lifecycle: Dict[str, Any]) -> List[str]:
    errors: List[str] = []
    lifecycle_id = str(lifecycle.get("id") or "<missing-id>")

    for field in [
        "schema_version",
        "id",
        "name",
        "domain",
        "source",
        "states",
        "transitions",
        "success_criteria",
        "constraints",
        "authority",
        "memory_policy",
    ]:
        if field not in lifecycle:
            errors.append(f"{lifecycle_id}: missing {field}")

    if lifecycle.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"{lifecycle_id}: unsupported schema_version")

    states = lifecycle.get("states") or []
    state_ids = {state.get("id") for state in states if isinstance(state, dict)}
    for terminal in ["succeeded", "no_op", "blocked", "exhausted", "stagnant", "approval_required"]:
        if terminal not in state_ids:
            errors.append(f"{lifecycle_id}: missing terminal state {terminal}")

    success = lifecycle.get("success_criteria") or []
    if not success:
        errors.append(f"{lifecycle_id}: missing success criteria")
    for criterion in success:
        if not criterion.get("evaluator"):
            errors.append(f"{lifecycle_id}: success criterion missing evaluator")
        if not criterion.get("evidence_required"):
            errors.append(f"{lifecycle_id}: success criterion missing evidence requirements")

    constraints = lifecycle.get("constraints") or {}
    if constraints.get("stable_check_required") is not True:
        errors.append(f"{lifecycle_id}: stable evaluator/check is not required")
    if not any(constraints.get(key) is not None for key in ["iteration_cap", "retry_limit", "budget"]):
        errors.append(f"{lifecycle_id}: no iteration, retry, or budget cap")
    if constraints.get("preserve_evidence") is not True:
        errors.append(f"{lifecycle_id}: preserve_evidence is not required")

    authority = lifecycle.get("authority") or {}
    if not authority.get("approval_required_for"):
        errors.append(f"{lifecycle_id}: missing approval gates")
    if not authority.get("forbidden_actions"):
        errors.append(f"{lifecycle_id}: missing forbidden actions")

    source = lifecycle.get("source") or {}
    for field in ["publisher", "library", "url", "catalog_url", "slug"]:
        if not source.get(field):
            errors.append(f"{lifecycle_id}: missing source provenance {field}")

    transitions = lifecycle.get("transitions") or []
    has_approval_transition = any(
        item.get("to") == "approval_required" or "approval_required" in str(item.get("guard", ""))
        for item in transitions
        if isinstance(item, dict)
    )
    if not has_approval_transition:
        errors.append(f"{lifecycle_id}: missing approval-required transition")

    return errors


def build_index(
    catalog: Dict[str, Any],
    lifecycles: List[Dict[str, Any]],
    *,
    catalog_url: str,
    imported_at: str,
) -> Dict[str, Any]:
    return {
        "schema_version": INDEX_SCHEMA_VERSION,
        "source": {
            "publisher": str(catalog.get("publisher") or "Forward Future"),
            "library": str(catalog.get("name") or "Loop Library"),
            "catalog_url": str(catalog.get("catalogUrl") or catalog_url),
            "imported_at": imported_at,
            "catalog_updated": iso_date(catalog.get("updated")),
        },
        "count": len(lifecycles),
        "lifecycles": [
            {
                "id": lifecycle["id"],
                "file": f"{safe_slug(str(lifecycle.get('source', {}).get('slug') or lifecycle['id'].split('.')[-1]))}.lifecycle.yaml",
                "domain": lifecycle.get("domain", ""),
                "name": lifecycle.get("name", ""),
            }
            for lifecycle in lifecycles
        ],
    }


def default_states() -> List[Dict[str, str]]:
    return [
        {
            "id": "initialized",
            "type": "start",
            "description": "Lifecycle instance has been created with scoped authority.",
        },
        {
            "id": "context_collected",
            "type": "work",
            "description": "Fresh relevant context has been collected and scoped.",
        },
        {
            "id": "action_selected",
            "type": "decision",
            "description": "One bounded in-scope action has been selected.",
        },
        {
            "id": "action_executed",
            "type": "work",
            "description": "The selected action has been executed.",
        },
        {
            "id": "verified",
            "type": "evaluation",
            "description": "The fixed evaluator/check has been run under stable conditions.",
        },
        {
            "id": "handoff_written",
            "type": "report",
            "description": "Evidence, result, blockers, and next action have been recorded.",
        },
        {"id": "succeeded", "type": "terminal_success", "description": "Success criteria passed."},
        {"id": "no_op", "type": "terminal_noop", "description": "No in-scope action was needed."},
        {
            "id": "blocked",
            "type": "terminal_blocked",
            "description": "The lifecycle could not proceed without missing evidence, access, or approval.",
        },
        {
            "id": "exhausted",
            "type": "terminal_exhausted",
            "description": "Budget, retry, or iteration cap was reached.",
        },
        {
            "id": "stagnant",
            "type": "terminal_stagnant",
            "description": "No measurable improvement was obtained after permitted iteration.",
        },
        {
            "id": "approval_required",
            "type": "terminal_approval_required",
            "description": "A consequential action is needed and must be delegated to a human.",
        },
    ]


def default_transitions() -> List[Dict[str, str]]:
    return [
        {"from": "initialized", "to": "context_collected", "guard": "scope_defined && authority_checked"},
        {
            "from": "context_collected",
            "to": "action_selected",
            "guard": "fresh_context_available && candidate_actions_nonempty",
        },
        {
            "from": "action_selected",
            "to": "action_executed",
            "guard": "action_is_bounded && action_is_reversible_or_approved",
        },
        {"from": "action_executed", "to": "verified", "guard": "action_completed"},
        {"from": "verified", "to": "succeeded", "guard": "success_criteria_pass"},
        {
            "from": "verified",
            "to": "action_selected",
            "guard": "success_criteria_fail && measurable_progress_possible && budget_remaining",
        },
        {"from": "verified", "to": "no_op", "guard": "no_op_condition_true"},
        {
            "from": "verified",
            "to": "blocked",
            "guard": "missing_required_access || missing_required_evidence",
        },
        {"from": "verified", "to": "approval_required", "guard": "approval_required"},
        {
            "from": "verified",
            "to": "exhausted",
            "guard": "budget_exhausted || retry_limit_reached || iteration_cap_reached",
        },
        {
            "from": "verified",
            "to": "stagnant",
            "guard": "no_measurable_improvement && stagnation_limit_reached",
        },
        {"from": "succeeded", "to": "handoff_written", "guard": "always"},
        {"from": "no_op", "to": "handoff_written", "guard": "always"},
        {"from": "blocked", "to": "handoff_written", "guard": "always"},
        {"from": "approval_required", "to": "handoff_written", "guard": "always"},
        {"from": "exhausted", "to": "handoff_written", "guard": "always"},
        {"from": "stagnant", "to": "handoff_written", "guard": "always"},
    ]


def build_step_states(steps: List[str]) -> List[Dict[str, str]]:
    states: List[Dict[str, str]] = []
    used: Dict[str, int] = {}
    for index, step in enumerate(steps, 1):
        base = safe_slug(step)
        if len(base) > 48:
            base = "-".join(base.split("-")[:6])
        if not base:
            base = f"source-step-{index}"
        count = used.get(base, 0) + 1
        used[base] = count
        state_id = base.replace("-", "_")
        if count > 1:
            state_id = f"{state_id}_{count}"
        states.append(
            {
                "id": state_id,
                "type": classify_step_type(step),
                "description": step,
            }
        )
    return states


def build_step_transitions(step_states: List[Dict[str, str]]) -> List[Dict[str, str]]:
    if not step_states:
        return []
    transitions = [
        {
            "from": "context_collected",
            "to": step_states[0]["id"],
            "guard": "source_loop_context_ready",
        }
    ]
    for previous, current in zip(step_states, step_states[1:]):
        transitions.append(
            {
                "from": previous["id"],
                "to": current["id"],
                "guard": f"{previous['id']}_completed",
            }
        )
    transitions.append(
        {
            "from": step_states[-1]["id"],
            "to": "verified",
            "guard": "source_loop_steps_completed",
        }
    )
    return transitions


def classify_step_type(step: str) -> str:
    text = step.lower()
    if has_any(text, ["verify", "validate", "check", "test", "benchmark", "measure", "coverage"]):
        return "evaluation"
    if has_any(text, ["review", "inspect", "compare", "audit", "analyze", "diagnose"]):
        return "analysis"
    if has_any(text, ["select", "choose", "decide", "prioritize", "identify"]):
        return "decision"
    if has_any(text, ["record", "report", "document", "summarize", "handoff"]):
        return "report"
    if has_any(text, ["run", "update", "fix", "implement", "create", "open", "apply", "write"]):
        return "work"
    return "work"


def classify_evaluator(loop: Dict[str, Any]) -> str:
    text = loop_text(loop)
    deterministic = has_any(
        text,
        [
            "metric",
            "threshold",
            "command",
            "test",
            "benchmark",
            "coverage",
            "report",
            "count",
            "score",
            "pass",
            "fail",
            "ms",
            "%",
            "pull request",
        ],
    ) or bool(re.search(r"\b\d+(?:\.\d+)?\b", text))
    qualitative = has_any(
        text,
        [
            "quality",
            "realism",
            "usefulness",
            "satisfaction",
            "review",
            "judgment",
            "coherent",
            "clear",
            "better",
        ],
    )
    consequential = has_any(
        text,
        [
            "deploy",
            "production",
            "customer",
            "email",
            "refund",
            "charge",
            "privacy",
            "private",
            "sensitive",
            "publish",
        ],
    )
    if consequential:
        if deterministic:
            return "human_approval + deterministic evidence"
        return "human_approval"
    if deterministic and qualitative:
        return "hybrid"
    if deterministic:
        return "deterministic"
    if qualitative:
        return "llm_judge"
    return "hybrid"


def infer_required_tools(loop: Dict[str, Any]) -> List[str]:
    text = loop_text(loop)
    rules = [
        (["pull request", "branch", "commit", "repository", "worktree"], "git + repository access"),
        (["benchmark", "performance", "page load", "latency"], "benchmark runner"),
        (["coverage", "test suite", "unit test", "tests"], "test runner + coverage tool"),
        (["production logs", "telemetry", "logs", "incident"], "observability/log access"),
        (["customer", "email", "support channel"], "external communication approval workflow"),
        (["refund", "charge", "receipt"], "financial/receipt evidence system"),
        (["podcast", "audio"], "media generation tool"),
        (["crawl", "seo", "search"], "crawler/search benchmark tool"),
        (["deploy", "release"], "deployment/release tooling"),
        (["documentation", "readme", "docs"], "documentation and filesystem access"),
    ]
    return dedupe(value for needles, value in rules if has_any(text, needles))


def infer_required_context(loop: Dict[str, Any]) -> List[str]:
    text = loop_text(loop)
    context = ["user goal", "authority scope"]
    rules = [
        (["repository", "codebase", "worktree"], "repository contents"),
        (["documentation", "readme", "docs"], "current documentation"),
        (["test", "coverage", "benchmark"], "stable verification command"),
        (["logs", "telemetry", "production"], "redacted operational evidence"),
        (["customer", "support", "refund"], "case history and user-approved response boundaries"),
        (["prompt", "rubric", "judge"], "evaluation rubric"),
    ]
    context.extend(value for needles, value in rules if has_any(text, needles))
    return dedupe(context)


def infer_required_authority(loop: Dict[str, Any]) -> List[str]:
    text = loop_text(loop)
    authority = ["read relevant context", "record evidence"]
    if has_any(text, ["update", "fix", "write", "implement", "create", "open a pull request"]):
        authority.append("make bounded workspace changes")
    if has_any(text, ["pull request", "commit", "branch"]):
        authority.append("create branch or pull request")
    if has_any(text, ["deploy", "production", "release"]):
        authority.append("human approval for production action")
    if has_any(text, ["customer", "email", "support", "publish"]):
        authority.append("human approval for external communication")
    if has_any(text, ["refund", "charge", "financial"]):
        authority.append("human approval for financial action")
    return dedupe(authority)


def infer_inputs(loop: Dict[str, Any]) -> Dict[str, List[str]]:
    required = infer_required_context(loop)
    optional = ["historical run records", "related lifecycle outputs"]
    text = loop_text(loop)
    if has_any(text, ["rubric", "criteria"]):
        required.append("success rubric or criteria")
    if has_any(text, ["threshold", "metric"]):
        required.append("metric threshold")
    return {
        "required": dedupe(required),
        "optional": optional,
        "forbidden": ["secrets", "credentials", "private payloads without explicit authorization"],
    }


def infer_artifacts(loop: Dict[str, Any]) -> Dict[str, List[str]]:
    text = loop_text(loop)
    produces = ["lifecycle execution record"]
    updates = []
    reads = ["source catalog entry"]
    if has_any(text, ["pull request"]):
        produces.append("pull request URL or patch summary")
    if has_any(text, ["report", "audit"]):
        produces.append("audit report")
    if has_any(text, ["documentation", "readme", "docs"]):
        reads.append("documentation files")
        updates.append("documentation files")
    if has_any(text, ["test", "coverage", "benchmark"]):
        produces.append("verification report")
    if has_any(text, ["logs", "telemetry"]):
        reads.append("redacted logs or telemetry")
    return {
        "produces": dedupe(produces),
        "updates": dedupe(updates),
        "reads": dedupe(reads),
    }


def infer_evidence(loop: Dict[str, Any]) -> List[str]:
    text = loop_text(loop)
    evidence = ["execution record", "evaluator result"]
    rules = [
        (["benchmark", "performance", "page load", "latency"], "benchmark report"),
        (["coverage"], "coverage report"),
        (["test", "test suite"], "test output"),
        (["pull request"], "pull request URL or patch summary"),
        (["logs", "telemetry"], "redacted log excerpt or incident grouping"),
        (["audit"], "audit report"),
        (["review"], "reviewer verdict"),
        (["production", "deploy", "release"], "deployment or release metadata"),
        (["refund"], "refund receipt or blocker record"),
        (["documentation", "readme", "docs"], "documentation diff"),
        (["rubric", "score"], "rubric score report"),
    ]
    evidence.extend(value for needles, value in rules if has_any(text, needles))
    return dedupe(evidence)


def infer_dependencies(loop: Dict[str, Any], step_states: List[Dict[str, str]]) -> List[Dict[str, Any]]:
    base = [
        {
            "state": "context_collected",
            "requires": [
                {"id": "fresh_context", "kind": "context_dependency"},
                {"id": "scope_defined", "kind": "safety_dependency"},
            ],
        },
        {
            "state": "action_selected",
            "requires": [
                {"id": "bounded_action", "kind": "safety_dependency"},
                {"id": "authority_checked", "kind": "authority_dependency"},
            ],
        },
        {
            "state": "verified",
            "requires": [
                {"id": "stable_check", "kind": "evidence_dependency"},
                {"id": "evidence_recorded", "kind": "artifact_dependency"},
            ],
        },
    ]
    tools = infer_required_tools(loop)
    for state in step_states:
        requires = [{"id": "fresh_context", "kind": "context_dependency"}]
        requires.extend({"id": safe_slug(tool).replace("-", "_"), "kind": "tool_dependency"} for tool in tools)
        base.append({"state": state["id"], "requires": requires})
    return base


def build_dependency_graph(loop: Dict[str, Any], dependencies: List[Dict[str, Any]]) -> Dict[str, Any]:
    nodes = [
        {"id": "fresh_context", "kind": "context_dependency"},
        {"id": "bounded_action", "kind": "action"},
        {"id": "authority_checked", "kind": "authority_dependency"},
        {"id": "stable_check", "kind": "evaluator"},
        {"id": "success_gate", "kind": "terminal_gate"},
        {"id": "execution_record", "kind": "artifact_dependency"},
    ]
    seen = {node["id"] for node in nodes}
    for dep in dependencies:
        for required in dep.get("requires", []):
            node_id = required.get("id")
            if node_id and node_id not in seen:
                nodes.append({"id": node_id, "kind": required.get("kind", "context_dependency")})
                seen.add(node_id)
    return {
        "nodes": nodes,
        "edges": [
            {"from": "fresh_context", "to": "bounded_action", "relation": "enables"},
            {"from": "authority_checked", "to": "bounded_action", "relation": "requires"},
            {"from": "bounded_action", "to": "stable_check", "relation": "requires_verification"},
            {"from": "stable_check", "to": "success_gate", "relation": "evidence_for"},
            {"from": "stable_check", "to": "execution_record", "relation": "produces"},
        ],
    }


def extract_constraints(loop: Dict[str, Any]) -> Dict[str, Any]:
    note = str(loop.get("implementationNote") or "")
    text = loop_text(loop)
    iteration_cap = extract_stop_after(text) or 8
    forbidden = extract_forbidden_phrases(note)
    return {
        "iteration_cap": iteration_cap,
        "retry_limit": 3,
        "budget": None,
        "stable_check_required": True,
        "preserve_evidence": True,
        "smallest_reversible_action": True,
        "forbidden": forbidden,
        "notes": [note] if note else [],
    }


def extract_authority(loop: Dict[str, Any]) -> Dict[str, List[str]]:
    text = loop_text(loop)
    allowed = ["read scoped context", "run configured evaluators", "record evidence"]
    if has_any(text, ["update", "fix", "write", "implement", "create"]):
        allowed.append("make bounded reversible workspace edits")
    if has_any(text, ["pull request", "branch", "commit"]):
        allowed.append("prepare reviewable version-control changes")
    approval = list(DEFAULT_APPROVAL_GATES)
    if has_any(text, ["customer", "email", "support", "publish"]):
        approval.append("external publication or communication")
    if has_any(text, ["refund", "charge", "financial"]):
        approval.append("financial claim or transaction")
    if has_any(text, ["delete", "remove", "cleanup"]):
        approval.append("non-reversible cleanup")
    if has_any(text, ["sensitive", "private", "secret"]):
        approval.append("privacy-sensitive data handling")
    return {
        "allowed_actions": dedupe(allowed),
        "forbidden_actions": DEFAULT_FORBIDDEN_ACTIONS + extract_forbidden_phrases(str(loop.get("implementationNote") or "")),
        "approval_required_for": dedupe(approval),
    }


def default_memory_policy(loop: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "record_feedback": True,
        "record_failures": True,
        "record_evidence": True,
        "reusable_preferences": [],
        "do_not_store": [
            "secrets",
            "credentials",
            "private payloads unless explicitly authorized",
        ],
    }


def build_composition(loop: Dict[str, Any]) -> Dict[str, List[str]]:
    related = [f"forwardfuture.{safe_slug(str(item.get('slug') or ''))}" for item in loop.get("related") or []]
    related = [item for item in related if item != "forwardfuture."]
    return {
        "can_precede": related,
        "can_follow": [],
        "can_embed": [],
    }


def success_description(verification: Dict[str, Any]) -> str:
    title = str(verification.get("title") or "Success criteria satisfied.").strip()
    detail = str(verification.get("detail") or "").strip()
    return f"{title} {detail}".strip()


def safe_slug(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", value.lower()).strip("-")
    return slug or "unnamed"


def iso_date(value: Any) -> str:
    if value is None:
        return ""
    raw = str(value).strip()
    if not raw:
        return ""
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        return raw
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return raw
    return parsed.date().isoformat()


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def loop_text(loop: Dict[str, Any]) -> str:
    verification = loop.get("verification") or {}
    category = loop.get("category") or {}
    parts: List[str] = [
        str(loop.get("title") or ""),
        str(loop.get("description") or ""),
        str(loop.get("useWhen") or ""),
        str(loop.get("prompt") or ""),
        str(verification.get("title") or ""),
        str(verification.get("detail") or ""),
        str(loop.get("why") or ""),
        str(loop.get("implementationNote") or ""),
        str(category.get("label") or ""),
    ]
    parts.extend(str(step) for step in loop.get("steps") or [])
    parts.extend(str(keyword) for keyword in loop.get("keywords") or [])
    return " ".join(parts).lower()


def has_any(text: str, needles: Iterable[str]) -> bool:
    return any(needle.lower() in text for needle in needles)


def dedupe(values: Iterable[str]) -> List[str]:
    seen = set()
    out = []
    for value in values:
        item = str(value).strip()
        if not item or item in seen:
            continue
        seen.add(item)
        out.append(item)
    return out


def extract_stop_after(text: str) -> Optional[int]:
    match = re.search(r"stop after\s+(\d+)", text)
    if match:
        return int(match.group(1))
    return None


def extract_forbidden_phrases(note: str) -> List[str]:
    forbidden: List[str] = []
    for match in re.finditer(r"\bdo not\s+([^.;]+)", note, flags=re.IGNORECASE):
        forbidden.append("do not " + match.group(1).strip())
    return dedupe(forbidden)

