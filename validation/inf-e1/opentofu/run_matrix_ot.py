"""OT2 matrix runner.

OT2.1 implements row selection, frozen-expectation validation, artifact
consumption and comparison. It never executes OpenTofu or OPA. OT2.2 produces
the prepared per-case artifacts; this runner consumes them.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from adapter_ot import inventory as ot_inventory
from adapter_ot import pipeline
from adapter_ot.phase0_reuse import phase0_primitives

OT_ROOT = Path(__file__).resolve().parent
EXPECTATIONS = OT_ROOT / "EXPECTATIONS-OT.json"
REQUIRED_CASE_FIELDS = ("id", "fixture", "expected_classification", "provenance_class", "decision")
VALID_OUTCOMES = frozenset({"PASS", "BLOCK", "UNEVALUATED", "NO_VERIFIED_PASS", "REJECT_EVIDENCE"})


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
        fixture = OT_ROOT / str(case.get("fixture"))
        if not fixture.is_file():
            warnings.append(f"case {case.get('id')} fixture is not generated yet: {fixture}")
    return problems, warnings


def _load_case_bundle(prepared: Path, case_id: str) -> dict[str, Any]:
    directory = prepared / case_id
    required = (
        "plan.json",
        "profile.json",
        "decision.json",
        "coverage.json",
        "execution.json",
        "verification.json",
        "generation.json",
        "run-record.json",
        "binding-view.json",
        "provenance.json",
    )
    missing = [name for name in required if not (directory / name).is_file()]
    if missing:
        raise FileNotFoundError(f"{case_id}: prepared bundle is missing {missing}")
    return {
        name: phase0_primitives.load_json(directory / name)
        for name in required
    } | {"directory": directory}


def run_prepared(prepared: Path, document: dict[str, Any]) -> list[CaseResult]:
    toolchain = phase0_primitives.load_json(OT_ROOT / "toolchain.lock.json")
    exclusions = phase0_primitives.load_json(OT_ROOT.parent / "phase0" / "fixtures" / "EXCLUSIONS.json")
    excluded = frozenset(exclusions.get("excluded_resource_types", []))
    unsupported = frozenset(exclusions.get("unsupported_security_group_resource_types", []))
    results: list[CaseResult] = []
    for case in document["cases"]:
        bundle = _load_case_bundle(prepared, case["id"])
        plan = bundle["plan.json"]
        profile = bundle["profile.json"]
        decision = bundle["decision.json"]
        provenance = bundle["provenance.json"]
        verification = bundle["verification.json"]
        generation = bundle["generation.json"]
        run_record = bundle["run-record.json"]
        binding_view = bundle["binding-view.json"]
        decision_id = case["decision"].split("/")[0]
        evaluation = pipeline.evaluate_plan(
            plan=plan,
            profile=profile,
            toolchain_lock=toolchain,
            decision_document=decision,
            decision_id=decision_id,
            exclusions=(excluded, unsupported),
            binding_status="valid",
            plan_provenance_class=provenance.get("class", ""),
            plan_provenance_valid=verification.get("verified") is True,
            execution_verified=verification.get("verified") is True,
            subject_status="verified",
            config_integrity="valid",
        )
        observed = evaluation.classification
        results.append(
            CaseResult(
                case_id=case["id"],
                expected=case["expected_classification"],
                observed=observed,
                match=observed == case["expected_classification"],
                detail={
                    "envelope": evaluation.envelope.as_dict(),
                    "inventory": ot_inventory.inventory_as_dict(evaluation.inventory),
                    "coverage": evaluation.coverage.as_dict(),
                    "applicability": evaluation.applicability.as_dict(),
                    "schema": evaluation.schema_validation.as_dict(),
                    "run_record_present": bool(run_record),
                    "binding_view_present": bool(binding_view),
                    "generation_present": bool(generation),
                },
            )
        )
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
            "note": "OT2.2 prepared artifacts are required to execute rows.",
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
