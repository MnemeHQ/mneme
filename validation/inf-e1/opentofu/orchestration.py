"""OT2.2 orchestration path (implemented, not authorized in OT2.1).

The orchestration path runs the frozen OpenTofu plan/show artifacts through the
byte-identical Phase 0 OPA harness, records the verifier exit in an outer
supervisor, binds the attestation, and writes the context consumed by the matrix
runner. It is gated by a separate H2 execution authorization.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from adapter_ot.phase0_reuse import phase0_primitives
from harness import attest, supervise

AUTHORIZATION_SCHEMA = "mneme.inf-e1.opentofu.execution-authorization/v0"
AUTHORIZATION_PHASE = "OT2"


@dataclass(frozen=True)
class Authorization:
    valid: bool
    problems: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return {"valid": self.valid, "problems": list(self.problems)}


def validate_execution_authorization(
    authorization: Any,
    *,
    implementation_revision: str,
    config_lock_sha256: str,
    policy_digest: str,
) -> Authorization:
    problems: list[str] = []
    if not isinstance(authorization, dict):
        return Authorization(False, ("execution authorization is missing",))
    if authorization.get("schema") != AUTHORIZATION_SCHEMA:
        problems.append("execution authorization schema is wrong")
    if authorization.get("phase") != AUTHORIZATION_PHASE:
        problems.append("execution authorization phase is not OT2")
    if authorization.get("status") != "authorized":
        problems.append("execution authorization is not authorized")
    if authorization.get("implementation_revision") != implementation_revision:
        problems.append("execution authorization revision does not match")
    if authorization.get("config_lock_sha256") != config_lock_sha256:
        problems.append("execution authorization config lock does not match")
    if authorization.get("policy_digest") != policy_digest:
        problems.append("execution authorization policy digest does not match")
    if not isinstance(authorization.get("authorized_by"), str) or not authorization["authorized_by"]:
        problems.append("execution authorization lacks authorized_by")
    if not isinstance(authorization.get("authorized_at"), str) or not authorization["authorized_at"]:
        problems.append("execution authorization lacks authorized_at")
    return Authorization(not problems, tuple(problems))


def validate_isolation_bundle(negative: Any, positive: Any, expected_image: str | None) -> tuple[bool, tuple[str, ...]]:
    problems: list[str] = []
    if not isinstance(negative, dict):
        return False, ("negative isolation record is missing",)
    if negative.get("mode") != "docker_network_none":
        problems.append("negative isolation mode is not docker_network_none")
    if negative.get("verified") is not True:
        problems.append("negative isolation is not verified")
    probe = negative.get("probe")
    if not isinstance(probe, dict) or probe.get("blocked") is not True:
        problems.append("negative isolation probe.blocked is not true")
    elif not str(probe.get("dns", "")).startswith("blocked:") or not str(probe.get("tcp", "")).startswith("blocked:"):
        problems.append("negative isolation DNS/TCP are not blocked")
    if expected_image is not None and negative.get("container_image") != expected_image:
        problems.append("negative isolation container image does not match")
    if not isinstance(positive, dict):
        problems.append("positive control record is missing")
    else:
        if positive.get("pass") is not True:
            problems.append("positive control did not pass")
        if positive.get("network") != "bridge":
            problems.append("positive control did not run on bridge network")
        observed = positive.get("observed")
        if not isinstance(observed, dict) or observed.get("dns") != "resolved" or observed.get("tcp") != "connected":
            problems.append("positive control did not observe DNS resolution and TCP connection")
        if observed.get("blocked") is not False:
            problems.append("positive control reports blocked connectivity")
    return not problems, tuple(problems)


def _write_context(
    *,
    output: Path,
    case_id: str,
    files: dict[str, Any],
) -> Path:
    context = {"case_id": case_id, **files}
    path = output / "context.json"
    phase0_primitives.write_json(path, context)
    return path


def execute_case(
    *,
    case_id: str,
    output: Path,
    plan_path: Path,
    plan_binary_path: Path,
    profile_path: Path,
    generation_path: Path,
    policy_dir: Path,
    manifest_path: Path,
    capabilities_path: Path,
    exclusions_path: Path,
    memory_path: Path,
    expectations_path: Path,
    regressions_path: Path,
    toolchain_lock_path: Path,
    config_lock_path: Path,
    provenance_path: Path,
    binding_set_path: Path,
    revision_path: Path,
    expected_revision: str,
    opa_path: Path,
    harness_path: Path,
    queries: dict[str, str],
    entrypoints: dict[str, str],
    entrypoint_sources: dict[str, Path],
    timeout_seconds: float,
    authorization_path: Path,
    isolation_record_path: Path,
    positive_control_path: Path,
    owner_approval_path: Path,
    snapshot_root: Path | None = None,
    container_image: str | None = None,
) -> dict[str, Any]:
    """Execute one case through the supervised OPA/verify path.

    This function is intentionally not invoked by OT2.1. Genuine execution
    requires H2 authorization. It fails closed before any OPA call when the
    authorization document is missing or mismatched.
    """
    policy_digest = phase0_primitives.policy_bundle_digest(policy_dir)
    authorization = phase0_primitives.load_json(authorization_path)
    auth = validate_execution_authorization(
        authorization,
        implementation_revision=phase0_primitives.load_json(revision_path).get("revision", ""),
        config_lock_sha256=phase0_primitives.sha256_file(config_lock_path),
        policy_digest=policy_digest,
    )
    if not auth.valid:
        raise PermissionError(f"execution is not authorized: {auth.problems}")

    negative_isolation = phase0_primitives.load_json(isolation_record_path)
    positive_control = phase0_primitives.load_json(positive_control_path)
    isolation_ok, isolation_problems = validate_isolation_bundle(
        negative_isolation, positive_control, container_image
    )
    if not isolation_ok:
        raise PermissionError(f"isolation evidence is not acceptable: {isolation_problems}")

    output.mkdir(parents=True, exist_ok=False)
    generation = phase0_primitives.load_json(generation_path)
    generation_steps = generation.get("steps") if isinstance(generation, dict) else None
    if not isinstance(generation_steps, dict):
        raise TypeError("generation record must include plan/show step records")

    context_files: dict[str, Any] = {
        "plan": str(plan_path),
        "plan_binary": str(plan_binary_path),
        "profile": str(profile_path),
        "decisions": {},
        "executions": {},
        "provenance": str(provenance_path),
        "binding_set": str(binding_set_path),
        "owner_approval": str(owner_approval_path),
        "revision": str(revision_path),
        "expected_revision": expected_revision,
        "snapshot_root": str(snapshot_root) if snapshot_root is not None else ".",
        "policy_dir": str(policy_dir),
        "manifest": str(manifest_path),
        "capabilities": str(capabilities_path),
        "exclusions": str(exclusions_path),
        "memory": str(memory_path),
        "expectations": str(expectations_path),
        "regressions": str(regressions_path),
        "toolchain_lock": str(toolchain_lock_path),
        "config_lock": str(config_lock_path),
        "opa": str(opa_path),
        "harness": str(harness_path),
        "entrypoint_sources": {key: str(value) for key, value in entrypoint_sources.items()},
        "binding_entrypoints": dict(entrypoints),
        "queries": dict(queries),
        "container_image": container_image,
    }
    python = sys.executable
    for decision, query in queries.items():
        run_dir = output / "logs" / decision
        opa_output = output / "opa" / decision
        run_dir.mkdir(parents=True)
        if opa_output.exists():
            raise FileExistsError(f"OPA output directory must not exist: {opa_output}")
        opa_argv = [
            python,
            str(harness_path),
            "--opa",
            str(opa_path),
            "--policy",
            str(policy_dir),
            "--exclusions",
            str(exclusions_path),
            "--capabilities",
            str(capabilities_path),
            "--entrypoint-source",
            str(entrypoint_sources[decision]),
            "--input",
            str(plan_path),
            "--entrypoint",
            query,
            "--output",
            str(opa_output),
            "--toolchain-lock",
            str(toolchain_lock_path),
            "--config-lock",
            str(config_lock_path),
            "--isolation-record",
            str(isolation_record_path),
            "--timeout",
            str(timeout_seconds),
        ]
        opa_step = supervise.run_step(
            "opa",
            opa_argv,
            cwd=run_dir,
            timeout_seconds=timeout_seconds,
            stdout_path=run_dir / "opa.stdout.txt",
            stderr_path=run_dir / "opa.stderr.txt",
        )
        supervise.write_binding_view(
            execution_path=opa_output / "execution.json",
            output_path=run_dir / "binding-view.json",
            canonical_binding_entrypoint=entrypoints[decision],
            executable_opa_query=query,
        )
        verify_argv = [
            python,
            str(Path(__file__).parent / "harness" / "verify_cli.py"),
            "--execution",
            str(opa_output / "execution.json"),
            "--input",
            str(plan_path),
            "--policy",
            str(policy_dir),
            "--exclusions",
            str(exclusions_path),
            "--capabilities",
            str(capabilities_path),
            "--opa",
            str(opa_path),
            "--harness",
            str(harness_path),
            "--entrypoint-source",
            str(entrypoint_sources[decision]),
            "--query",
            query,
            "--binding-entrypoint",
            entrypoints[decision],
            "--policy-digest",
            policy_digest,
            "--decision",
            str(opa_output / "decision.json"),
            "--decision-id",
            decision,
            "--stdout",
            str(opa_output / "stdout.txt"),
            "--stderr",
            str(opa_output / "stderr.txt"),
            "--timeout",
            str(timeout_seconds),
            "--binding-view",
            str(run_dir / "binding-view.json"),
            "--generation",
            str(generation_path),
            "--container-image",
            container_image or "",
            "--out",
            str(run_dir / "verification.json"),
        ]
        verify_step = supervise.run_step(
            "verify",
            verify_argv,
            cwd=run_dir,
            stdout_path=run_dir / "verify.stdout.txt",
            stderr_path=run_dir / "verify.stderr.txt",
        )
        run_record = supervise.build_run_record(
            steps={
                "plan": supervise.Step(**{**generation_steps["plan"], "name": "plan"}),
                "show": supervise.Step(**{**generation_steps["show"], "name": "show"}),
                "opa": opa_step,
                "verify": verify_step,
            },
            implementation_revision=phase0_primitives.load_json(revision_path).get("revision", ""),
            supervisor_sha256=phase0_primitives.sha256_file(Path(supervise.__file__)),
            artifacts={
                "verification.json": phase0_primitives.sha256_file(
                    run_dir / "verification.json"
                )
            },
        )
        phase0_primitives.write_json(run_dir / "run-record.json", run_record)
        attestation = attest.attest_run(
            run_record_path=run_dir / "run-record.json",
            verification_path=run_dir / "verification.json",
            generation_path=generation_path,
            execution_path=opa_output / "execution.json",
            binding_view_path=run_dir / "binding-view.json",
            expected_binding_entrypoint=entrypoints[decision],
            expected_opa_query=query,
        )
        phase0_primitives.write_json(run_dir / "attestation.json", attestation.as_dict())
        context_files["decisions"][decision] = str(opa_output / "decision.json")
        context_files["executions"][decision] = {
            "execution": str(opa_output / "execution.json"),
            "stdout": str(opa_output / "stdout.txt"),
            "stderr": str(opa_output / "stderr.txt"),
            "verification": str(run_dir / "verification.json"),
            "generation": str(generation_path),
            "run_record": str(run_dir / "run-record.json"),
            "binding_view": str(run_dir / "binding-view.json"),
            "attestation": str(run_dir / "attestation.json"),
            "timeout_seconds": timeout_seconds,
        }

    _write_context(output=output, case_id=case_id, files=context_files)
    context_files["directory"] = str(output)
    return context_files


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--case-id", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--plan-binary", type=Path, required=True)
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--generation", type=Path, required=True)
    parser.add_argument("--policy", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--capabilities", type=Path, required=True)
    parser.add_argument("--exclusions", type=Path, required=True)
    parser.add_argument("--memory", type=Path, required=True)
    parser.add_argument("--expectations", type=Path, required=True)
    parser.add_argument("--regressions", type=Path, required=True)
    parser.add_argument("--toolchain-lock", type=Path, required=True)
    parser.add_argument("--config-lock", type=Path, required=True)
    parser.add_argument("--provenance", type=Path, required=True)
    parser.add_argument("--binding-set", type=Path, required=True)
    parser.add_argument("--revision", type=Path, required=True)
    parser.add_argument("--expected-revision", required=True)
    parser.add_argument("--opa", type=Path, required=True)
    parser.add_argument("--harness", type=Path, required=True)
    parser.add_argument("--authorization", type=Path, required=True)
    parser.add_argument("--isolation-record", type=Path, required=True)
    parser.add_argument("--positive-control", type=Path, required=True)
    parser.add_argument("--owner-approval", type=Path, required=True)
    parser.add_argument("--snapshot-root", type=Path)
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--container-image")
    parser.add_argument("--queries", required=True, help="JSON decision->query map")
    parser.add_argument("--entrypoints", required=True, help="JSON decision->canonical entrypoint map")
    parser.add_argument("--entrypoint-sources", required=True, help="JSON decision->source path map")
    args = parser.parse_args(argv)
    execute_case(
        case_id=args.case_id,
        output=args.output,
        plan_path=args.plan,
        plan_binary_path=args.plan_binary,
        profile_path=args.profile,
        generation_path=args.generation,
        policy_dir=args.policy,
        manifest_path=args.manifest,
        capabilities_path=args.capabilities,
        exclusions_path=args.exclusions,
        memory_path=args.memory,
        expectations_path=args.expectations,
        regressions_path=args.regressions,
        toolchain_lock_path=args.toolchain_lock,
        config_lock_path=args.config_lock,
        provenance_path=args.provenance,
        binding_set_path=args.binding_set,
        revision_path=args.revision,
        expected_revision=args.expected_revision,
        opa_path=args.opa,
        harness_path=args.harness,
        queries=json.loads(args.queries),
        entrypoints=json.loads(args.entrypoints),
        entrypoint_sources={key: Path(value) for key, value in json.loads(args.entrypoint_sources).items()},
        timeout_seconds=args.timeout,
        authorization_path=args.authorization,
        isolation_record_path=args.isolation_record,
        positive_control_path=args.positive_control,
        owner_approval_path=args.owner_approval,
        snapshot_root=args.snapshot_root,
        container_image=args.container_image,
    )
    print(json.dumps({"context": "context.json", "case_id": args.case_id}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
