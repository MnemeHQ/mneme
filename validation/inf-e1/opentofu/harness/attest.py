"""Attestation binder for a supervised OpenTofu run.

This module is not the verifier. It binds the verifier's output and the
supervisor's direct exit capture without creating a circular self-attestation.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from adapter_ot import schemas
from adapter_ot.phase0_reuse import phase0_primitives

ATTESTATION_SCHEMA = "mneme.inf-e1.opentofu.attestation/v0"


@dataclass(frozen=True)
class Attestation:
    valid: bool
    problems: tuple[str, ...]
    checks: dict[str, bool]

    def as_dict(self) -> dict[str, Any]:
        return {
            "schema": ATTESTATION_SCHEMA,
            "valid": self.valid,
            "problems": list(self.problems),
            "checks": dict(self.checks),
        }


def attest_run(
    *,
    run_record_path: Path,
    verification_path: Path,
    generation_path: Path,
    execution_path: Path,
    binding_view_path: Path,
    expected_binding_entrypoint: str,
    expected_opa_query: str,
) -> Attestation:
    problems: list[str] = []
    checks: dict[str, bool] = {}

    def check(name: str, ok: bool, problem: str) -> None:
        checks[name] = bool(ok)
        if not ok:
            problems.append(problem)

    run_record = phase0_primitives.load_json(Path(run_record_path))
    verification = phase0_primitives.load_json(Path(verification_path))
    generation = phase0_primitives.load_json(Path(generation_path))
    execution = phase0_primitives.load_json(Path(execution_path))
    binding_view = phase0_primitives.load_json(Path(binding_view_path))

    steps = run_record.get("steps") if isinstance(run_record, dict) else None
    check("steps_object", isinstance(steps, dict), "run record steps are missing")
    if isinstance(steps, dict):
        for name in schemas.STEP_NAMES:
            sv = schemas.validate_step(steps.get(name), name)
            check(f"step_{name}", sv.valid, f"step {name} is invalid")
            problems.extend(sv.problems)
        verify_step = steps.get("verify")
        check(
            "verifier_exit_zero",
            isinstance(verify_step, dict) and verify_step.get("exit_code") == 0,
            "directly captured verifier exit is not zero",
        )
        check(
            "verifier_no_signal",
            isinstance(verify_step, dict) and verify_step.get("signal") is None,
            "verifier was signalled or timed out",
        )

    check(
        "verification_verified",
        isinstance(verification, dict) and verification.get("verified") is True,
        "verification report is not verified",
    )
    check(
        "verification_hash",
        isinstance(run_record, dict)
        and isinstance(run_record.get("artifacts"), dict)
        and run_record["artifacts"].get("verification.json")
        == phase0_primitives.sha256_file(Path(verification_path)),
        "run record does not bind the verification report hash",
    )

    gv = schemas.validate_generation(generation)
    check("generation", gv.valid, "generation evidence is invalid")
    problems.extend(gv.problems)

    bv = schemas.validate_binding_view(
        binding_view, expected_binding_entrypoint, expected_opa_query
    )
    check("binding_view", bv.valid, "binding view is invalid")
    problems.extend(bv.problems)
    check(
        "binding_view_execution_hash",
        isinstance(binding_view, dict)
        and binding_view.get("execution_sha256")
        == phase0_primitives.sha256_json(execution),
        "binding view is not bound to the execution record",
    )

    return Attestation(not problems, tuple(problems), checks)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run-record", type=Path, required=True)
    parser.add_argument("--verification", type=Path, required=True)
    parser.add_argument("--generation", type=Path, required=True)
    parser.add_argument("--execution", type=Path, required=True)
    parser.add_argument("--binding-view", type=Path, required=True)
    parser.add_argument("--entrypoint", required=True)
    parser.add_argument("--opa-query", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    result = attest_run(
        run_record_path=args.run_record,
        verification_path=args.verification,
        generation_path=args.generation,
        execution_path=args.execution,
        binding_view_path=args.binding_view,
        expected_binding_entrypoint=args.entrypoint,
        expected_opa_query=args.opa_query,
    )
    phase0_primitives.write_json(args.out, result.as_dict())
    print(json.dumps(result.as_dict(), indent=2, sort_keys=True))
    return 0 if result.valid else 1


if __name__ == "__main__":
    sys.exit(main())
