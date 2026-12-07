"""Strict record schemas for the OpenTofu evidence surface (OT2-H02/H12)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

POLICY_DOCUMENT_KEYS = frozenset(
    {"status", "violations", "coverage", "incomplete", "input_errors"}
)
VIOLATION_KEYS = frozenset(
    {"decision_id", "resource_address", "change_action", "reason"}
)
COVERAGE_KEYS = frozenset(
    {"decision_id", "resource_address", "change_action", "outcome", "reason_code", "reason"}
)
DECISION_IDS = frozenset({"INF-001", "INF-002", "INF-003"})
POLICY_STATUSES = frozenset({"PASS", "BLOCK", "UNEVALUATED"})
VIOLATION_ACTIONS = frozenset({"create", "update", "replace"})
COVERAGE_ACTIONS = frozenset({"create", "update", "replace", "delete"})
COVERAGE_OUTCOMES = frozenset({"APPLIED", "EXCLUDED", "UNEVALUATED"})
STEP_NAMES = ("plan", "show", "opa", "verify")


@dataclass(frozen=True)
class Validation:
    valid: bool
    problems: tuple[str, ...]
    checks: dict[str, bool]

    def as_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "problems": list(self.problems),
            "checks": dict(self.checks),
        }


def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value)


def _exact_keys(value: dict[str, Any], allowed: frozenset[str], label: str, problems: list[str]) -> None:
    keys = set(value)
    missing = allowed - keys
    extra = keys - allowed
    if missing:
        problems.append(f"{label} is missing fields: {', '.join(sorted(missing))}")
    if extra:
        problems.append(f"{label} has unexpected fields: {', '.join(sorted(extra))}")


def validate_policy_document(document: Any, decision_id: str) -> Validation:
    """Full per-record schema, not presence-only checks."""
    problems: list[str] = []
    checks: dict[str, bool] = {}
    if not isinstance(document, dict):
        return Validation(False, ("decision document is not an object",), {})
    _exact_keys(document, POLICY_DOCUMENT_KEYS, "decision document", problems)
    checks["status"] = document.get("status") in POLICY_STATUSES
    if not checks["status"]:
        problems.append("decision status is missing or unknown")
    for name in ("violations", "coverage", "incomplete", "input_errors"):
        checks[name] = isinstance(document.get(name), list)
        if not checks[name]:
            problems.append(f"decision {name} is missing or not a list")
    if problems:
        return Validation(False, tuple(problems), checks)

    for index, violation in enumerate(document["violations"]):
        label = f"violation[{index}]"
        if not isinstance(violation, dict):
            problems.append(f"{label} is not an object")
            continue
        _exact_keys(violation, VIOLATION_KEYS, label, problems)
        if violation.get("decision_id") != decision_id:
            problems.append(f"{label} has the wrong decision_id")
        if not _nonempty(violation.get("resource_address")):
            problems.append(f"{label} lacks resource_address")
        if violation.get("change_action") not in VIOLATION_ACTIONS:
            problems.append(f"{label} has an invalid change_action")
        if not _nonempty(violation.get("reason")):
            problems.append(f"{label} lacks reason")

    for index, record in enumerate(document["coverage"]):
        label = f"coverage[{index}]"
        if not isinstance(record, dict):
            problems.append(f"{label} is not an object")
            continue
        _exact_keys(record, COVERAGE_KEYS, label, problems)
        if record.get("decision_id") not in DECISION_IDS:
            problems.append(f"{label} has an invalid decision_id")
        if not _nonempty(record.get("resource_address")):
            problems.append(f"{label} lacks resource_address")
        if record.get("change_action") not in COVERAGE_ACTIONS:
            problems.append(f"{label} has an invalid change_action")
        if record.get("outcome") not in COVERAGE_OUTCOMES:
            problems.append(f"{label} has an invalid outcome")
        if not _nonempty(record.get("reason_code")):
            problems.append(f"{label} lacks reason_code")
        if not _nonempty(record.get("reason")):
            problems.append(f"{label} lacks reason")

    for index, record in enumerate(document["input_errors"]):
        if not isinstance(record, dict):
            problems.append(f"input_errors[{index}] is not an object")

    status = document.get("status")
    violations = document.get("violations") or []
    if status == "BLOCK" and not violations:
        problems.append("status BLOCK has no violations")
    if status != "BLOCK" and violations:
        problems.append("non-BLOCK status carries violations")
    return Validation(not problems, tuple(problems), checks)


def validate_binding_view(view: Any, expected_entrypoint: str, expected_query: str) -> Validation:
    """H12: canonical binding entrypoint and executable query stay separate."""
    problems: list[str] = []
    checks: dict[str, bool] = {}
    if not isinstance(view, dict):
        return Validation(False, ("binding view is not an object",), {})
    _exact_keys(
        view,
        frozenset(
            {
                "execution_sha256",
                "canonical_binding_entrypoint",
                "executable_opa_query",
                "source_execution_entrypoint",
            }
        ),
        "binding view",
        problems,
    )
    checks["canonical_binding_entrypoint"] = (
        view.get("canonical_binding_entrypoint") == expected_entrypoint
    )
    checks["executable_opa_query"] = view.get("executable_opa_query") == expected_query
    checks["source_execution_entrypoint"] = (
        view.get("source_execution_entrypoint") == expected_query
    )
    checks["distinct_fields"] = (
        view.get("canonical_binding_entrypoint") != view.get("executable_opa_query")
    )
    checks["canonical_slash_form"] = (
        isinstance(view.get("canonical_binding_entrypoint"), str)
        and not view["canonical_binding_entrypoint"].startswith("data.")
        and "/" in view["canonical_binding_entrypoint"]
    )
    checks["query_data_form"] = (
        isinstance(view.get("executable_opa_query"), str)
        and view["executable_opa_query"].startswith("data.")
    )
    for name, ok in checks.items():
        if not ok:
            problems.append(f"binding view check failed: {name}")
    return Validation(not problems, tuple(problems), checks)


def validate_step(step: Any, name: str) -> Validation:
    """H03: one step record with direct process facts."""
    problems: list[str] = []
    checks: dict[str, bool] = {}
    if not isinstance(step, dict):
        return Validation(False, (f"step {name} is not an object",), {})
    _exact_keys(
        step,
        frozenset(
            {
                "name",
                "argv",
                "cwd",
                "started_at",
                "finished_at",
                "exit_code",
                "signal",
                "stdout_sha256",
                "stderr_sha256",
                "timeout_seconds",
            }
        ),
        f"step {name}",
        problems,
    )
    checks["name"] = step.get("name") == name
    checks["argv"] = isinstance(step.get("argv"), list) and all(
        isinstance(item, str) for item in step["argv"]
    )
    checks["cwd"] = _nonempty(step.get("cwd"))
    checks["started_at"] = _nonempty(step.get("started_at"))
    checks["finished_at"] = _nonempty(step.get("finished_at"))
    checks["exit_code"] = step.get("exit_code") is None or type(step.get("exit_code")) is int
    checks["signal"] = "signal" in step
    checks["stdout_sha256"] = _nonempty(step.get("stdout_sha256"))
    checks["stderr_sha256"] = _nonempty(step.get("stderr_sha256"))
    checks["timeout_seconds"] = step.get("timeout_seconds") is None or (
        isinstance(step.get("timeout_seconds"), (int, float)) and step["timeout_seconds"] > 0
    )
    for name_, ok in checks.items():
        if not ok:
            problems.append(f"step {name} check failed: {name_}")
    return Validation(not problems, tuple(problems), checks)


def validate_generation(generation: Any) -> Validation:
    """H09/H10/H11: A7 booleans, evaluation object, writes and plan→JSON provenance."""
    problems: list[str] = []
    checks: dict[str, bool] = {}
    if not isinstance(generation, dict):
        return Validation(False, ("generation evidence is not an object",), {})
    a7 = generation.get("a7")
    checks["a7_object"] = isinstance(a7, dict)
    if isinstance(a7, dict):
        expected = {
            "initialization_writable": True,
            "evaluation_inputs_read_only": True,
            "init_executed_during_evaluation": False,
            "pre_post_lock_equality_is_filesystem_immutability": False,
        }
        for key, value in expected.items():
            checks[f"a7_{key}"] = a7.get(key) is value
    evaluation = generation.get("evaluation")
    checks["evaluation_object"] = isinstance(evaluation, dict)
    if isinstance(evaluation, dict):
        for key in (
            "plan_file_sha256",
            "plan_json_sha256",
            "show_stdout_sha256",
            "plan_argv",
            "show_argv",
        ):
            checks[f"evaluation_{key}"] = key in evaluation
        checks["plan_json_from_show"] = evaluation.get("plan_json_source") == "show_stdout"
        checks["no_rerun"] = evaluation.get("conversion_no_rerun") is True
        writes = evaluation.get("writes_outside_output_dir")
        checks["writes_object"] = isinstance(writes, dict)
        if isinstance(writes, dict):
            instrumentation = writes.get("instrumentation")
            checks["writes_instrumentation"] = instrumentation in {"none", "syscall"}
            if instrumentation == "none":
                checks["writes_bound"] = writes.get("bound") == "not_instrumented"
                checks["writes_owner_acceptance"] = _nonempty(writes.get("owner_acceptance_ref"))
            elif instrumentation == "syscall":
                checks["writes_observed_is_list"] = isinstance(writes.get("observed"), list)
    for name, ok in checks.items():
        if not ok:
            problems.append(f"generation check failed: {name}")
    return Validation(not problems, tuple(problems), checks)
