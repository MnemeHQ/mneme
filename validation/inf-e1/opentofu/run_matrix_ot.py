"""OT2 matrix runner.

OT2.1 implements row selection, frozen-expectation validation and an artifact
runner that derives binding, configuration, subject and execution status from
the actual verification components. It never hardcodes PASS-enabling inputs.

The artifact context is produced by the OT2.2 orchestration path. OT2.1 does not
generate plans, evaluate OPA or run the matrix.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from adapter_ot import approval_ot, case_eval, integrity_ot, schemas, subject, verify
from adapter_ot.inventory import inventory_as_dict
from adapter_ot.phase0_reuse import phase0_adapter, phase0_binding, phase0_primitives
from harness import attest

OT_ROOT = Path(__file__).resolve().parent
EXPECTATIONS = OT_ROOT / "EXPECTATIONS-OT.json"
REQUIRED_CASE_FIELDS = ("id", "fixture", "expected_classification", "provenance_class", "decision")
VALID_OUTCOMES = frozenset({"PASS", "BLOCK", "UNEVALUATED", "NO_VERIFIED_PASS", "REJECT_EVIDENCE"})
CONTEXT_KEYS = (
    "case_id",
    "plan",
    "plan_binary",
    "profile",
    "decisions",
    "executions",
    "provenance",
    "binding_set",
    "owner_approval",
    "revision",
    "policy_dir",
    "manifest",
    "capabilities",
    "exclusions",
    "memory",
    "expectations",
    "regressions",
    "toolchain_lock",
    "config_lock",
    "opa",
    "harness",
    "entrypoint_sources",
    "binding_entrypoints",
    "queries",
)


@dataclass(frozen=True)
class CaseResult:
    case_id: str
    expected: str
    observed: str
    match: bool
    detail: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "expected": self.expected,
            "observed": self.observed,
            "match": self.match,
            "detail": self.detail,
        }


def load_expectations(path: Path = EXPECTATIONS) -> dict[str, Any]:
    document = phase0_primitives.load_json(path)
    cases = document.get("cases")
    if not isinstance(cases, list):
        raise TypeError("expectations cases is missing or not a list")
    return document


def check_expectations(document: dict[str, Any]) -> tuple[list[str], list[str]]:
    problems: list[str] = []
    warnings: list[str] = []
    cases = document.get("cases") or []
    ids = [case.get("id") for case in cases if isinstance(case, dict)]
    if len(ids) != 23:
        problems.append(f"expected 23 acceptance rows, found {len(ids)}")
    if len(set(ids)) != len(ids):
        problems.append("acceptance row IDs are not unique")
    for case in cases:
        if not isinstance(case, dict):
            problems.append("case is not an object")
            continue
        for field in REQUIRED_CASE_FIELDS:
            if not case.get(field):
                problems.append(f"case {case.get('id')} lacks {field}")
        if case.get("expected_classification") not in VALID_OUTCOMES:
            problems.append(f"case {case.get('id')} has an invalid expected classification")
        if not case_eval.parse_decisions(case.get("decision")):
            problems.append(f"case {case.get('id')} lacks required decisions")
        fixture = OT_ROOT / str(case.get("fixture"))
        if not fixture.is_file():
            warnings.append(f"case {case.get('id')} fixture is not generated yet: {fixture}")
    return problems, warnings


def _resolve(root: Path, value: Any) -> Path:
    path = Path(str(value))
    return path if path.is_absolute() else root / path


def _load_context(prepared: Path, case_id: str) -> dict[str, Any]:
    directory = prepared / case_id
    context_path = directory / "context.json"
    if not context_path.is_file():
        raise FileNotFoundError(f"{case_id}: context.json is missing")
    context = phase0_primitives.load_json(context_path)
    missing = [key for key in CONTEXT_KEYS if key not in context]
    if missing:
        raise ValueError(f"{case_id}: context is missing {missing}")
    if context.get("case_id") != case_id:
        raise ValueError(f"{case_id}: context case_id does not match")
    context["directory"] = directory
    return context


def _derive_binding_set(
    context: dict[str, Any], policy_digest: str, revision_record: dict[str, Any]
):
    root = Path(context["directory"])
    config_lock = phase0_primitives.load_json(_resolve(root, context["config_lock"]))
    candidate = phase0_primitives.load_json(_resolve(root, context["binding_set"]))
    approval = approval_ot.validate_owner_approval_ot(
        approval_path=_resolve(root, context["owner_approval"]),
        candidate_document=candidate,
        policy_digest=policy_digest,
        config_lock_sha256=phase0_primitives.sha256_file(_resolve(root, context["config_lock"])),
        implementation_revision=revision_record.get("revision"),
        commit_timestamp=revision_record.get("commit_timestamp"),
        policy_frozen_at=config_lock.get("policy_frozen_at"),
    )
    if approval.valid and approval.binding_document is not None:
        derived_path = root / "derived-binding-set.json"
        phase0_primitives.write_json(derived_path, approval.binding_document)
    else:
        derived_path = _resolve(root, context["binding_set"])
    bindings = phase0_binding.load_binding_set(
        derived_path,
        policy_dir=_resolve(root, context["policy_dir"]),
        memory=phase0_primitives.load_json(_resolve(root, context["memory"])),
        manifest=phase0_primitives.load_json(_resolve(root, context["manifest"])),
        policy_digest=policy_digest,
        policy_frozen_at=phase0_binding.parse_rfc3339(config_lock.get("policy_frozen_at")),
    )
    return bindings, approval


def _derive_config_integrity(context: dict[str, Any]):
    root = Path(context["directory"])
    return integrity_ot.verify_config_ot(
        config_lock_path=_resolve(root, context["config_lock"]),
        policy_dir=_resolve(root, context["policy_dir"]),
        manifest_path=_resolve(root, context["manifest"]),
        capabilities_path=_resolve(root, context["capabilities"]),
        exclusions_path=_resolve(root, context["exclusions"]),
        provenance_path=_resolve(root, context["provenance"]),
        toolchain_lock_path=_resolve(root, context["toolchain_lock"]),
        memory_path=_resolve(root, context["memory"]),
        expectations_path=_resolve(root, context["expectations"]),
        regressions_path=_resolve(root, context["regressions"]),
    )


def evaluate_context(context: dict[str, Any], case: dict[str, Any]) -> CaseResult:
    root = Path(context["directory"])
    plan_path = _resolve(root, context["plan"])
    plan_binary_path = _resolve(root, context["plan_binary"])
    plan = phase0_primitives.load_json(plan_path)
    profile = phase0_primitives.load_json(_resolve(root, context["profile"]))
    toolchain = phase0_primitives.load_json(_resolve(root, context["toolchain_lock"]))
    policy_dir = _resolve(root, context["policy_dir"])
    policy_digest = phase0_primitives.policy_bundle_digest(policy_dir)
    provenance_document = phase0_primitives.load_json(_resolve(root, context["provenance"]))
    provenance_entry = next(
        (
            entry
            for entry in provenance_document.get("fixtures", [])
            if entry.get("fixture") == case.get("fixture")
        ),
        None,
    )
    if not isinstance(provenance_entry, dict):
        raise TypeError(f"{case['id']}: fixture provenance entry is missing")
    provenance_verification = integrity_ot.verify_fixture_provenance_ot(
        plan_path=plan_path,
        relative_fixture=case["fixture"],
        provenance=provenance_entry,
        toolchain_lock=toolchain,
        ot_root=OT_ROOT,
    )
    config_integrity = _derive_config_integrity(context)
    revision_record = phase0_primitives.load_json(_resolve(root, context["revision"]))
    bindings, _approval = _derive_binding_set(context, policy_digest, revision_record)
    exclusions = phase0_adapter.load_exclusions(_resolve(root, context["exclusions"]))
    required = case_eval.parse_decisions(case["decision"])

    decision_documents: dict[str, Any] = {}
    execution_verified: dict[str, bool] = {}
    binding_status: dict[str, str] = {}
    per_decision_verification: dict[str, Any] = {}
    subject_status = None
    for decision in required:
        decision_path = _resolve(root, context["decisions"][decision])
        execution_info = context["executions"][decision]
        execution_path = _resolve(root, execution_info["execution"])
        execution = phase0_primitives.load_json(execution_path)
        generation = phase0_primitives.load_json(_resolve(root, execution_info["generation"]))
        run_record = phase0_primitives.load_json(_resolve(root, execution_info["run_record"]))
        binding_view = phase0_primitives.load_json(_resolve(root, execution_info["binding_view"]))
        attestation_report = attest.attest_run(
            run_record_path=_resolve(root, execution_info["run_record"]),
            verification_path=_resolve(root, execution_info["verification"]),
            generation_path=_resolve(root, execution_info["generation"]),
            execution_path=execution_path,
            binding_view_path=_resolve(root, execution_info["binding_view"]),
            expected_binding_entrypoint=context["binding_entrypoints"][decision],
            expected_opa_query=context["queries"][decision],
        )
        document = phase0_primitives.load_json(decision_path)
        schema = schemas.validate_policy_document(document, decision)
        report = verify.verify_execution_ot(
            execution,
            input_path=plan_path,
            policy_dir=policy_dir,
            exclusions_path=_resolve(root, context["exclusions"]),
            capabilities_path=_resolve(root, context["capabilities"]),
            opa_path=_resolve(root, context["opa"]),
            harness_path=_resolve(root, context["harness"]),
            entrypoint_source=_resolve(root, context["entrypoint_sources"][decision]),
            executable_opa_query=context["queries"][decision],
            expected_policy_digest=policy_digest,
            decision=document,
            decision_schema_valid=schema.valid,
            decision_status=document.get("status") if isinstance(document, dict) else "UNKNOWN",
            stdout_path=_resolve(root, execution_info["stdout"]),
            stderr_path=_resolve(root, execution_info["stderr"]),
            timeout_seconds=execution_info.get("timeout_seconds", 120),
            binding_view=binding_view,
            expected_binding_entrypoint=context["binding_entrypoints"][decision],
            run_record=run_record,
            generation=generation,
            expected_container_image=context.get("container_image"),
        )
        decision_documents[decision] = document
        execution_verified[decision] = report.verified and attestation_report.valid
        resolution = bindings.decisions.get(decision)
        if bindings.set_status != "valid":
            binding_status[decision] = bindings.set_status
        else:
            binding_status[decision] = resolution.status if resolution is not None else "invalid"
        per_decision_verification[decision] = report.as_dict()
        if subject_status is None:
            subject_status = subject.derive_subject_status(
                plan_binary_path=plan_binary_path,
                plan_json_path=plan_path,
                execution=execution,
                provenance=provenance_entry,
                revision_record=phase0_primitives.load_json(_resolve(root, context["revision"])),
                expected_revision=context.get("expected_revision"),
                snapshot_root=_resolve(root, context.get("snapshot_root", ".")),
                require_revision=True,
            )

    evaluated = case_eval.evaluate_case(
        plan=plan,
        profile=profile,
        toolchain_lock=toolchain,
        decision_documents=decision_documents,
        exclusions=exclusions,
        execution_verified_by_decision=execution_verified,
        binding_status_by_decision=binding_status,
        plan_provenance_class=str(provenance_entry.get("class")),
        plan_provenance_valid=provenance_verification.valid,
        subject_status=subject_status.status if subject_status is not None else "unverified",
        config_integrity="valid" if config_integrity.valid else "invalid",
        required_decisions=required,
    )
    return CaseResult(
        case_id=case["id"],
        expected=case["expected_classification"],
        observed=evaluated.aggregate,
        match=evaluated.aggregate == case["expected_classification"],
        detail={
            "evaluation": evaluated.as_dict(),
            "binding_set": bindings.as_dict(),
            "config_integrity": config_integrity.as_dict(),
            "provenance": provenance_verification.as_dict(),
            "subject": subject_status.as_dict() if subject_status is not None else None,
            "verification": per_decision_verification,
            "inventory": inventory_as_dict(
                evaluated.decisions[required[0]].inventory if evaluated.decisions else None
            )
            if evaluated.decisions
            else {},
        },
    )


def run_prepared(prepared: Path, document: dict[str, Any]) -> list[CaseResult]:
    results: list[CaseResult] = []
    for case in document["cases"]:
        context = _load_context(prepared, case["id"])
        results.append(evaluate_context(context, case))
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--prepared", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    document = load_expectations()
    problems, warnings = check_expectations(document)
    if problems:
        print(json.dumps({"valid": False, "problems": problems, "warnings": warnings}, indent=2))
        return 1
    if args.prepared is None:
        print(json.dumps({
            "valid": True,
            "mode": "check_only",
            "cases": len(document["cases"]),
            "warnings": warnings,
            "note": "OT2.2 orchestration artifacts are required to execute rows.",
        }, indent=2))
        return 0
    results = run_prepared(args.prepared, document)
    summary = {
        "schema": "mneme.inf-e1.opentofu.matrix-summary/v0",
        "cases": len(results),
        "matched": sum(1 for result in results if result.match),
        "results": [result.as_dict() for result in results],
    }
    if args.out is not None:
        phase0_primitives.write_json(args.out, summary)
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if summary["matched"] == summary["cases"] else 1


if __name__ == "__main__":
    sys.exit(main())
