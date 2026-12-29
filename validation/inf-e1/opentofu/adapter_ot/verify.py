"""Hardened OpenTofu execution and evidence verification (OT2-H01–H12)."""
from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from adapter_ot import schemas
from adapter_ot.integrity_ot import GENERATED
from adapter_ot.phase0_reuse import phase0_adapter, phase0_primitives

TRUST_ASSUMPTION = "harness_local_not_independently_authenticated"
POLICY_STATUSES = frozenset({"PASS", "BLOCK", "UNEVALUATED"})


@dataclass(frozen=True)
class VerificationReport:
    verified: bool
    problems: tuple[str, ...]
    checks: dict[str, bool]

    def as_dict(self) -> dict[str, Any]:
        return {
            "verified": self.verified,
            "problems": list(self.problems),
            "checks": dict(self.checks),
        }


def _parse_utc(value: Any) -> dt.datetime | None:
    if not isinstance(value, str) or not value:
        return None
    text = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        parsed = dt.datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(dt.UTC)


def _decision_from_stdout(stdout: bytes) -> Any:
    payload = json.loads(stdout.decode("utf-8"))
    result = payload.get("result")
    if not isinstance(result, list) or len(result) != 1:
        raise ValueError("OPA output must contain exactly one result")
    expressions = result[0].get("expressions")
    if not isinstance(expressions, list) or len(expressions) != 1:
        raise ValueError("OPA output must contain exactly one expression")
    return expressions[0].get("value")


def _same_path(value: Any, expected: Path) -> bool:
    if not isinstance(value, str) or not value:
        return False
    try:
        return Path(value).resolve() == Path(expected).resolve()
    except OSError:
        return Path(value) == Path(expected)


def verify_execution_ot(
    execution: Any,
    *,
    input_path: Path,
    policy_dir: Path,
    exclusions_path: Path,
    capabilities_path: Path,
    opa_path: Path,
    harness_path: Path,
    entrypoint_source: Path,
    executable_opa_query: str,
    expected_policy_digest: str,
    decision: Any,
    decision_schema_valid: bool,
    decision_status: str,
    stdout_path: Path | None,
    stderr_path: Path | None,
    timeout_seconds: float | None = None,
    binding_view: Any | None = None,
    expected_binding_entrypoint: str | None = None,
    run_record: Any | None = None,
    require_run_record: bool = True,
    generation: Any | None = None,
    isolation_required: bool = True,
    expected_isolation_mode: str | None = "docker_network_none",
    expected_container_image: str | None = None,
) -> VerificationReport:
    problems: list[str] = []
    checks: dict[str, bool] = {}

    def check(name: str, ok: bool, problem: str) -> None:
        checks[name] = bool(ok)
        if not ok:
            problems.append(problem)

    if not isinstance(execution, dict):
        return VerificationReport(False, ("execution record is not an object",), {})

    check("capture", execution.get("capture") == "direct", "capture is not direct")
    check(
        "trust_assumption",
        execution.get("trust_assumption") == TRUST_ASSUMPTION,
        "trust_assumption is missing or wrong",
    )
    required_strings = (
        "harness_sha256",
        "cwd",
        "input_path",
        "policy_bundle_path",
        "opa_path",
        "entrypoint",
        "started_at",
        "finished_at",
        "stdout_sha256",
        "stderr_sha256",
        "decision_sha256",
        "network_isolation",
    )
    for field in required_strings:
        check(
            f"{field}_present",
            isinstance(execution.get(field), str) and bool(execution.get(field)),
            f"missing field: {field}",
        )

    hash_fields = (
        "harness_sha256",
        "input_sha256_before",
        "policy_bundle_sha256_before",
        "policy_entrypoint_sha256",
        "capabilities_sha256",
        "exclusions_sha256",
        "opa_sha256",
        "stdout_sha256",
        "stderr_sha256",
        "decision_sha256",
    )
    for field in hash_fields:
        check(
            f"{field}_digest",
            phase0_primitives.is_digest(execution.get(field)),
            f"missing or placeholder digest: {field}",
        )

    expected_argv = phase0_adapter.expected_argv(
        opa=opa_path,
        policy_dir=policy_dir,
        exclusions=exclusions_path,
        capabilities=capabilities_path,
        plan=input_path,
        entrypoint=executable_opa_query,
    )
    check("argv", execution.get("argv") == expected_argv, "argv does not match the exact expected invocation")
    check(
        "entrypoint",
        execution.get("entrypoint") == executable_opa_query,
        "execution entrypoint is not the executable OPA query",
    )
    check("input_path", _same_path(execution.get("input_path"), input_path), "input_path mismatch")
    check(
        "policy_bundle_path",
        _same_path(execution.get("policy_bundle_path"), policy_dir),
        "policy_bundle_path mismatch",
    )
    check("opa_path", _same_path(execution.get("opa_path"), opa_path), "opa_path mismatch")

    check(
        "harness_sha256",
        execution.get("harness_sha256") == phase0_primitives.sha256_file(harness_path),
        "harness hash mismatch",
    )
    check(
        "input_sha256_before",
        execution.get("input_sha256_before") == phase0_primitives.sha256_file(input_path),
        "input hash mismatch",
    )
    computed_policy = phase0_primitives.policy_bundle_digest(policy_dir)
    check(
        "policy_computed",
        computed_policy == expected_policy_digest,
        "recomputed policy digest does not match the approved digest",
    )
    check(
        "policy_bundle_sha256_before",
        execution.get("policy_bundle_sha256_before") == computed_policy,
        "execution policy bundle hash does not match the .rego bytes",
    )
    check(
        "policy_entrypoint_sha256",
        execution.get("policy_entrypoint_sha256") == phase0_primitives.sha256_file(entrypoint_source),
        "policy entrypoint source hash mismatch",
    )
    check(
        "capabilities_sha256",
        execution.get("capabilities_sha256") == phase0_primitives.sha256_file(capabilities_path),
        "capabilities hash mismatch",
    )
    check(
        "exclusions_sha256",
        execution.get("exclusions_sha256") == phase0_primitives.sha256_file(exclusions_path),
        "exclusions manifest hash mismatch",
    )
    check(
        "opa_sha256",
        execution.get("opa_sha256") == phase0_primitives.sha256_file(opa_path),
        "OPA binary hash mismatch",
    )

    exit_code = execution.get("exit_code")
    check("exit_code", type(exit_code) is int and exit_code == 0, "exit_code is not zero")
    check("signal_present", "signal" in execution, "signal field is missing")
    check("signal", execution.get("signal") is None, "signal is present")

    # H01: explicit null decision_error.
    check("decision_error_present", "decision_error" in execution, "decision_error field is missing")
    check("decision_error", execution.get("decision_error") is None, "decision_error is present")

    started = _parse_utc(execution.get("started_at"))
    finished = _parse_utc(execution.get("finished_at"))
    check(
        "timestamps",
        started is not None and finished is not None and started <= finished,
        "timestamps are missing, not UTC, or not ordered",
    )

    # H05: timeout persisted and consistent.
    check(
        "timeout_seconds",
        isinstance(timeout_seconds, (int, float)) and timeout_seconds > 0,
        "timeout_seconds is missing or not positive",
    )
    if execution.get("signal") == "timeout":
        check("timeout_exit_none", exit_code is None, "timeout signal must not carry an exit code")
        check(
            "timeout_duration_bound",
            started is not None
            and finished is not None
            and isinstance(timeout_seconds, (int, float))
            and (finished - started).total_seconds() >= timeout_seconds * 0.5,
            "timeout duration is inconsistent with the recorded timeout",
        )

    if decision is None:
        problems.append("decision output is missing")
        checks["decision"] = False
    else:
        check(
            "decision_sha256",
            execution.get("decision_sha256")
            == phase0_primitives.sha256_bytes(
                phase0_primitives.canonical_json(decision).encode("utf-8")
            ),
            "decision hash mismatch",
        )
    check("decision_schema", decision_schema_valid, "decision schema is invalid or incomplete")
    check("decision_status", decision_status in POLICY_STATUSES, "decision status is invalid")

    # H07: re-extract the decision from raw stdout, never trust decision.json.
    if stdout_path is not None:
        data = Path(stdout_path).read_bytes()
        check("stdout_sha256", execution.get("stdout_sha256") == phase0_primitives.sha256_bytes(data), "stdout hash mismatch")
        check("stdout_bytes", execution.get("stdout_bytes") == len(data), "stdout byte length mismatch")
        try:
            parsed = _decision_from_stdout(data)
        except (ValueError, json.JSONDecodeError) as exc:
            problems.append(f"stdout does not contain a single decision output: {exc}")
            checks["stdout_decision"] = False
        else:
            check("stdout_decision", parsed == decision, "stdout decision does not match the captured decision")
    else:
        problems.append("stdout capture path is missing")
        checks["stdout_sha256"] = False

    if stderr_path is not None:
        data = Path(stderr_path).read_bytes()
        check("stderr_sha256", execution.get("stderr_sha256") == phase0_primitives.sha256_bytes(data), "stderr hash mismatch")
        check("stderr_bytes", execution.get("stderr_bytes") == len(data), "stderr byte length mismatch")
    else:
        problems.append("stderr capture path is missing")
        checks["stderr_sha256"] = False

    # H08: explicit probe.blocked, not prefix strings alone.
    if isolation_required:
        check(
            "network_isolation",
            execution.get("network_isolation") == expected_isolation_mode,
            "network isolation mode is not the verified mode",
        )
        check("isolation_verified", execution.get("isolation_verified") is True, "network isolation is not verified")
        probe = execution.get("isolation_probe")
        check("isolation_probe_blocked", isinstance(probe, dict) and probe.get("blocked") is True, "probe.blocked is not true")
        check(
            "isolation_probe_strings",
            isinstance(probe, dict)
            and str(probe.get("dns", "")).startswith("blocked:")
            and str(probe.get("tcp", "")).startswith("blocked:"),
            "network isolation probe did not show DNS and TCP blocked",
        )
        if expected_container_image is not None:
            check(
                "container_image",
                execution.get("container_image") == expected_container_image,
                "container image does not match the approved image",
            )

    # H12: separate canonical binding entrypoint and executable query.
    if binding_view is not None:
        if expected_binding_entrypoint is None:
            problems.append("expected binding entrypoint is missing")
            checks["binding_view"] = False
        else:
            bv = schemas.validate_binding_view(
                binding_view, expected_binding_entrypoint, executable_opa_query
            )
            checks["binding_view"] = bv.valid
            problems.extend(bv.problems)
            expected_exec_hash = phase0_primitives.sha256_json(execution)
            check(
                "binding_view_execution_sha256",
                binding_view.get("execution_sha256") == expected_exec_hash,
                "binding view is not bound to the execution record",
            )
    else:
        problems.append("binding view is missing")
        checks["binding_view"] = False

    # H03: per-step records, including plan/show/OPA/verify.
    if run_record is not None:
        steps = run_record.get("steps") if isinstance(run_record, dict) else None
        check("run_record_steps", isinstance(steps, dict), "run record steps are missing")
        if isinstance(steps, dict):
            for name in schemas.STEP_NAMES:
                sv = schemas.validate_step(steps.get(name), name)
                checks[f"step_{name}"] = sv.valid
                problems.extend(sv.problems)
            opa_step = steps.get("opa")
            if isinstance(opa_step, dict):
                check(
                    "opa_step_timeout",
                    opa_step.get("timeout_seconds") == timeout_seconds,
                    "OPA step timeout does not match the verifier timeout",
                )
                harness_exit = opa_step.get("exit_code")
                check(
                    "opa_harness_exit_distinguished",
                    "exit_code" in opa_step,
                    "OPA harness exit is not recorded",
                )
                # The OPA process exit and the harness exit are different facts.
                if execution.get("exit_code") == 0:
                    check(
                        "opa_harness_exit_zero",
                        harness_exit == 0,
                        "OPA process exited zero but the harness did not",
                    )
    else:
        if require_run_record:
            problems.append("run record is missing")
            checks["run_record"] = False

    # H09/H10/H11: generation evidence is primary, not supplemental.
    if generation is not None:
        gv = schemas.validate_generation(generation)
        checks["generation"] = gv.valid
        problems.extend(gv.problems)
        evaluation = generation.get("evaluation") if isinstance(generation, dict) else None
        if isinstance(evaluation, dict):
            check(
                "plan_json_from_show",
                evaluation.get("show_stdout_sha256") == evaluation.get("plan_json_sha256"),
                "show stdout and plan JSON hashes differ",
            )
            check(
                "input_matches_plan_json",
                execution.get("input_sha256_before") == evaluation.get("plan_json_sha256"),
                "OPA input is not the plan JSON bound in generation evidence",
            )
            check(
                "plan_file_hash",
                phase0_primitives.is_digest(evaluation.get("plan_file_sha256")),
                "plan file hash is missing or malformed",
            )
    else:
        problems.append("generation evidence is missing")
        checks["generation"] = False

    return VerificationReport(not problems, tuple(problems), checks)


def verify_provenance_class(provenance: dict[str, Any]) -> bool:
    return provenance.get("class") == GENERATED and provenance.get("genuine_opentofu_output") is True


def verify_plan_file(plan_file_path: Path, expected_sha256: Any) -> bool:
    """R4.4: binary-plan digest must match the recorded plan-file hash."""
    if not phase0_primitives.is_digest(expected_sha256):
        return False
    if not Path(plan_file_path).is_file():
        return False
    return phase0_primitives.sha256_file(Path(plan_file_path)) == expected_sha256


def verify_plan_timestamp(plan: Any, generation: Any) -> bool:
    """R4.6: plan timestamp must fall inside the recorded evaluation window."""
    if not isinstance(plan, dict) or not isinstance(generation, dict):
        return False
    evaluation = generation.get("evaluation")
    window = evaluation.get("evaluation_window") if isinstance(evaluation, dict) else None
    if not isinstance(window, dict):
        return False
    started = _parse_utc(window.get("started_at"))
    finished = _parse_utc(window.get("finished_at"))
    timestamp = _parse_utc(plan.get("timestamp"))
    if started is None or finished is None or timestamp is None:
        return False
    return started <= timestamp <= finished
