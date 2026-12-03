"""A7 generation evidence for OpenTofu (OT2-H09/H10/H11)."""
from __future__ import annotations

from typing import Any

GENERATION_SCHEMA = "mneme.inf-e1.opentofu.generation/v0"
TRUST_ASSUMPTION = "harness_local_not_independently_authenticated"


def a7_block(
    *,
    initialization_writable: bool,
    evaluation_inputs_read_only: bool,
    init_executed_during_evaluation: bool,
    pre_post_lock_equality_is_filesystem_immutability: bool,
) -> dict[str, Any]:
    return {
        "initialization_writable": initialization_writable,
        "evaluation_inputs_read_only": evaluation_inputs_read_only,
        "init_executed_during_evaluation": init_executed_during_evaluation,
        "pre_post_lock_equality_is_filesystem_immutability": pre_post_lock_equality_is_filesystem_immutability,
    }


def writes_block(
    *,
    instrumentation: str,
    observed: list[dict[str, Any]] | None,
    owner_acceptance_ref: str | None,
) -> dict[str, Any]:
    if instrumentation not in {"none", "syscall"}:
        raise ValueError("instrumentation must be 'none' or 'syscall'")
    if instrumentation == "none":
        return {
            "instrumentation": "none",
            "observed": None,
            "bound": "not_instrumented",
            "owner_acceptance_ref": owner_acceptance_ref,
            "note": "Mount enforcement is path-scoped; this is not a syscall audit.",
        }
    if not isinstance(observed, list):
        raise TypeError("syscall instrumentation requires an observed list")
    return {
        "instrumentation": "syscall",
        "observed": observed,
        "bound": "measured",
        "owner_acceptance_ref": owner_acceptance_ref,
    }


def evaluation_block(
    *,
    plan_argv: list[str],
    plan_file_sha256: str,
    show_argv: list[str],
    show_stdout_sha256: str,
    plan_json_sha256: str,
    opa_argv: list[str],
    opa_execution_sha256: str,
    output_dir: str,
    writes: dict[str, Any],
    evaluation_window: dict[str, str],
) -> dict[str, Any]:
    if show_stdout_sha256 != plan_json_sha256:
        raise ValueError("show stdout and plan JSON hashes must match")
    return {
        "init_executed": False,
        "plan_argv": plan_argv,
        "plan_file_sha256": plan_file_sha256,
        "show_argv": show_argv,
        "show_stdout_sha256": show_stdout_sha256,
        "plan_json_sha256": plan_json_sha256,
        "plan_json_source": "show_stdout",
        "conversion_no_rerun": True,
        "opa_argv": opa_argv,
        "opa_execution_sha256": opa_execution_sha256,
        "output_dir": output_dir,
        "writes_outside_output_dir": writes,
        "evaluation_window": evaluation_window,
    }


def build_generation(
    *,
    initialization: dict[str, Any],
    freeze: dict[str, Any],
    evaluation: dict[str, Any],
    a7: dict[str, Any],
) -> dict[str, Any]:
    return {
        "schema": GENERATION_SCHEMA,
        "trust_assumption": TRUST_ASSUMPTION,
        "initialization": initialization,
        "freeze": freeze,
        "evaluation": evaluation,
        "a7": a7,
    }
