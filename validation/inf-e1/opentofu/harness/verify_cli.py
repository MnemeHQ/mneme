"""Verifier process used by the supervised orchestration path."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from adapter_ot import schemas, verify
from adapter_ot.phase0_reuse import phase0_primitives


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--execution", type=Path, required=True)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--policy", type=Path, required=True)
    parser.add_argument("--exclusions", type=Path, required=True)
    parser.add_argument("--capabilities", type=Path, required=True)
    parser.add_argument("--opa", type=Path, required=True)
    parser.add_argument("--harness", type=Path, required=True)
    parser.add_argument("--entrypoint-source", type=Path, required=True)
    parser.add_argument("--query", required=True)
    parser.add_argument("--binding-entrypoint", required=True)
    parser.add_argument("--policy-digest", required=True)
    parser.add_argument("--decision", type=Path, required=True)
    parser.add_argument("--decision-id", required=True)
    parser.add_argument("--stdout", type=Path, required=True)
    parser.add_argument("--stderr", type=Path, required=True)
    parser.add_argument("--timeout", type=float, required=True)
    parser.add_argument("--binding-view", type=Path, required=True)
    parser.add_argument("--generation", type=Path, required=True)
    parser.add_argument("--container-image", default="")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)

    execution = phase0_primitives.load_json(args.execution)
    decision = phase0_primitives.load_json(args.decision)
    schema = schemas.validate_policy_document(decision, args.decision_id)
    report = verify.verify_execution_ot(
        execution,
        input_path=args.input,
        policy_dir=args.policy,
        exclusions_path=args.exclusions,
        capabilities_path=args.capabilities,
        opa_path=args.opa,
        harness_path=args.harness,
        entrypoint_source=args.entrypoint_source,
        executable_opa_query=args.query,
        expected_policy_digest=args.policy_digest,
        decision=decision,
        decision_schema_valid=schema.valid,
        decision_status=decision.get("status") if isinstance(decision, dict) else "UNKNOWN",
        stdout_path=args.stdout,
        stderr_path=args.stderr,
        timeout_seconds=args.timeout,
        binding_view=phase0_primitives.load_json(args.binding_view),
        expected_binding_entrypoint=args.binding_entrypoint,
        run_record=None,
        require_run_record=False,
        generation=phase0_primitives.load_json(args.generation),
        expected_container_image=args.container_image or None,
    )
    phase0_primitives.write_json(args.out, report.as_dict())
    print(json.dumps(report.as_dict(), indent=2, sort_keys=True))
    return 0 if report.verified else 1


if __name__ == "__main__":
    sys.exit(main())
