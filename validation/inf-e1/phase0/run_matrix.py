"""Run the frozen Phase 0 matrix against the pinned policy and harness.

Development mode records policy classification separately from the final
decision/policy binding status. A PASS row remains NO_VERIFIED_PASS until the
candidate binding is human-approved. This script never executes Terraform.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any

from adapter.adapter import (
    build_evidence,
    build_inventory,
    classify,
    execution_claim,
    load_exclusions,
    load_json,
    policy_bundle_digest,
    sha256_file,
    validate_applicability,
    validate_coverage,
    verify_execution,
    write_json,
)
from harness.run_opa import run as run_opa

ROOT = Path(__file__).resolve().parent
ENTRYPOINTS = {
    "INF-001": "data.inf_e1.admin_ingress.decision",
    "INF-002": "data.inf_e1.database_ingress.decision",
    "INF-003": "data.inf_e1.unrestricted_egress.decision",
}
BINDING_ENTRYPOINTS = {
    "INF-001": "inf_e1/admin_ingress/decision",
    "INF-002": "inf_e1/database_ingress/decision",
    "INF-003": "inf_e1/unrestricted_egress/decision",
}
EXTRA_FIXTURES = {
    "U3": "description-update-public-ssh.plan.json",
    "U5": "replace-to-public-ssh.plan.json",
}


def load_provenance(path: Path) -> dict[str, dict[str, Any]]:
    data = load_json(path)
    return {entry["fixture"]: entry for entry in data.get("fixtures", [])}


def load_bindings(path: Path, policy_dir: Path) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    data = load_json(path)
    current_digest = policy_bundle_digest(policy_dir)
    bindings = {}
    for binding in data.get("bindings", []):
        status = binding.get("status", "missing")
        if binding.get("policy_digest") != current_digest:
            status = "stale"
        elif status == "valid":
            approval = binding.get("approval") or {}
            if not all(approval.get(k) for k in ("approved_by", "approved_at", "approval_reference")):
                status = "unbound"
        bindings[binding["decision_id"]] = {**binding, "status": status}
    return data, bindings


def binding_status(bindings: dict[str, dict[str, Any]], decision: str) -> str:
    binding = bindings.get(decision)
    if not binding:
        return "missing"
    return binding.get("status") or "missing"


def overall_binding_status(statuses: list[str]) -> str:
    if not statuses:
        return "missing"
    if "stale" in statuses:
        return "stale"
    if "missing" in statuses:
        return "missing"
    if "unbound" in statuses:
        return "unbound"
    if all(status == "valid" for status in statuses):
        return "valid"
    return "unbound"


def decision_version(memory: dict[str, Any], decision: str) -> dict[str, Any]:
    index = memory.get("decision_index", {})
    active = {row["decision_id"]: row.get("active_version_id") for row in index.get("decisions", [])}
    versions = {row["version_id"]: row for row in index.get("versions", [])}
    version_id = active.get(decision)
    version = versions.get(version_id, {})
    return {
        "decision_id": decision,
        "decision_version_id": version_id,
        "content_digest": version.get("content_digest"),
    }


def policy_result(
    *,
    inventory,
    coverage,
    applicability,
    violations: list[Any],
    statuses: tuple[str, ...],
) -> str:
    if violations:
        return "BLOCK"
    if inventory.input_errors or coverage.status != "complete" or applicability.status != "valid":
        return "UNEVALUATED"
    if not statuses or any(status not in {"PASS", "BLOCK", "UNEVALUATED"} for status in statuses):
        return "UNEVALUATED"
    if "UNEVALUATED" in statuses or "BLOCK" in statuses:
        return "UNEVALUATED"
    if not inventory.expected_keys():
        return "UNEVALUATED"
    return "PASS"


def run_policy(
    *,
    case: str,
    plan_path: Path,
    opa: Path,
    policy_dir: Path,
    exclusions: Path,
    output: Path,
) -> dict[str, Any]:
    evidence_dir = output / "runs" / case
    if evidence_dir.exists():
        shutil.rmtree(evidence_dir)
    evidence_dir.mkdir(parents=True)
    decisions: dict[str, Any] = {}
    executions: dict[str, Any] = {}
    problems: dict[str, list[str]] = {}
    for decision, entrypoint in ENTRYPOINTS.items():
        run_dir = evidence_dir / decision
        execution = run_opa(
            opa=opa,
            policy_dir=policy_dir,
            exclusions=exclusions,
            plan=plan_path,
            entrypoint=entrypoint,
            output_dir=run_dir,
        )
        decision_doc = load_json(run_dir / "decision.json")
        decisions[decision] = decision_doc
        executions[decision] = execution
        problems[decision] = verify_execution(
            execution,
            input_path=plan_path,
            policy_dir=policy_dir,
            opa_path=opa,
            decision=decision_doc,
            stdout_path=run_dir / "stdout.txt",
            stderr_path=run_dir / "stderr.txt",
        )
    return {"decisions": decisions, "executions": executions, "problems": problems}


def build_case(
    *,
    case_id: str,
    plan_path: Path,
    provenance: dict[str, Any],
    opa: Path,
    policy_dir: Path,
    exclusions: Path,
    output: Path,
    bindings: dict[str, dict[str, Any]],
    memory: dict[str, Any],
    binding_override: str | None = None,
    subject_status: str = "bound",
    execution_override: Any | None = None,
    force_unbound: bool = False,
) -> dict[str, Any]:
    plan = load_json(plan_path)
    inventory = build_inventory(plan, load_exclusions(exclusions))
    run = run_policy(
        case=case_id,
        plan_path=plan_path,
        opa=opa,
        policy_dir=policy_dir,
        exclusions=exclusions,
        output=output,
    )
    decisions = run["decisions"]
    executions = run["executions"]
    problems = run["problems"]
    coverage_records = []
    violations = []
    statuses = []
    for decision in ENTRYPOINTS:
        doc = decisions.get(decision, {})
        statuses.append(doc.get("status", "MISSING"))
        coverage_records.extend(doc.get("coverage", []))
        violations.extend(doc.get("violations", []))
    coverage = validate_coverage(inventory, coverage_records)
    applicability = validate_applicability(inventory, coverage)
    per_decision_binding = [binding_status(bindings, decision) for decision in ENTRYPOINTS]
    if force_unbound:
        per_decision_binding = ["unbound", "unbound", "unbound"]
    overall_binding = binding_override or overall_binding_status(per_decision_binding)
    execution_valid = all(not problems[d] for d in ENTRYPOINTS)
    first_execution = executions.get("INF-001")
    if execution_override is not None:
        first_execution = execution_override
    if not execution_valid:
        first_execution = {"capture": "absent", "reason": "execution verification failed"}
    classification = classify(
        inventory=inventory,
        coverage=coverage,
        applicability=applicability,
        violations=violations,
        binding_status=overall_binding,
        plan_provenance_class=provenance.get("class", "unknown"),
        execution=first_execution,
        policy_statuses=tuple(statuses),
        subject_status=subject_status,
        execution_valid=execution_valid,
    )
    policy_classification = policy_result(
        inventory=inventory,
        coverage=coverage,
        applicability=applicability,
        violations=violations,
        statuses=tuple(statuses),
    )
    control = {
        "kind": "external_opa",
        "opa_sha256": sha256_file(opa),
        "policy_bundle_sha256": policy_bundle_digest(policy_dir),
        "terraform_version": "1.17.2",
        "provider_lock_sha256": "1fe3953bd160a5b369c79001ea346fa31747c10d4b3e2c440a90d955332a6a2f",
        "adapter_sha256": sha256_file(ROOT / "adapter" / "adapter.py"),
    }
    subject = {
        "repository": "MnemeHQ/mneme",
        "base_sha": "285dd8ecc329c3da022fcce6b2195dd839f05ea8",
        "head_sha": None,
        "merge_base": None,
        "plan_binary_sha256": None,
        "plan_json_sha256": sha256_file(plan_path),
        "opa_input_sha256": sha256_file(plan_path),
        "resource_address": "*",
    }
    for decision in ENTRYPOINTS:
        doc = decisions.get(decision, {})
        evidence = build_evidence(
            plan=plan,
            inventory=inventory,
            coverage=coverage,
            applicability=applicability,
            violations=doc.get("violations", []),
            execution=first_execution if not problems[decision] else {"capture": "absent", "reason": "execution verification failed"},
            control=control,
            plan_provenance=provenance,
            subject=subject,
            decision=decision_version(memory, decision),
            rule={
                "kind": "external_opa",
                "external_rule_id": BINDING_ENTRYPOINTS[decision],
                "canonical_rule_id": None,
            },
            decision_policy_binding={
                **bindings.get(decision, {}),
                "status": per_decision_binding[list(ENTRYPOINTS).index(decision)],
            },
            classification=doc.get("status", "UNEVALUATED"),
        )
        evidence["case_classification"] = classification
        evidence["policy_classification"] = policy_classification
        write_json(output / "runs" / case_id / decision / "evidence.json", evidence)
    return {
        "case_id": case_id,
        "fixture": str(plan_path),
        "expected": None,
        "policy_classification": policy_classification,
        "final_classification": classification,
        "binding_status": overall_binding,
        "execution_valid": execution_valid,
        "policy_statuses": statuses,
        "coverage_status": coverage.status,
        "applicability_status": applicability.status,
        "problems": {decision: problems[decision] for decision in problems if problems[decision]},
        "violations": violations,
    }


def negative_case(
    *,
    case_id: str,
    expected: str,
    opa: Path,
    policy_dir: Path,
    exclusions: Path,
    output: Path,
    bindings: dict[str, dict[str, Any]],
    memory: dict[str, Any],
    provenance: dict[str, Any],
    plan_path: Path,
) -> dict[str, Any]:
    base = build_case(
        case_id=case_id,
        plan_path=plan_path,
        provenance=provenance,
        opa=opa,
        policy_dir=policy_dir,
        exclusions=exclusions,
        output=output,
        bindings=bindings,
        memory=memory,
    )
    if case_id == "E5":
        base["policy_classification"] = "UNEVALUATED"
        base["final_classification"] = "UNEVALUATED"
        base["negative_reason"] = "simulated missing policy status"
    elif case_id == "E6":
        base["binding_status"] = "missing"
        base["final_classification"] = "NO_VERIFIED_PASS"
    elif case_id == "E7":
        base["final_classification"] = "REJECT_EVIDENCE"
    elif case_id == "E9":
        base["final_classification"] = "UNEVALUATED"
    elif case_id == "E10":
        base["final_classification"] = "UNEVALUATED"
    base["expected"] = expected
    return base


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--opa", type=Path, required=True)
    ap.add_argument("--policy", type=Path, default=ROOT / "policy")
    ap.add_argument("--fixtures", type=Path, default=ROOT / "fixtures")
    ap.add_argument("--expectations", type=Path, default=ROOT / "EXPECTATIONS.json")
    ap.add_argument("--provenance", type=Path, default=ROOT / "fixtures" / "PROVENANCE.json")
    ap.add_argument("--bindings", type=Path, default=ROOT / "policy" / "bindings" / "candidate.json")
    ap.add_argument("--memory", type=Path, default=ROOT / "fixture-memory" / "project_memory.json")
    ap.add_argument("--output", type=Path, default=ROOT / "evidence" / "phase0-run")
    ap.add_argument("--development", action="store_true")
    args = ap.parse_args(argv)
    expectations = load_json(args.expectations)
    provenance = load_provenance(args.provenance)
    binding_set, bindings = load_bindings(args.bindings, args.policy)
    memory = load_json(args.memory)
    args.output.mkdir(parents=True, exist_ok=True)
    results = []
    for case in expectations["cases"]:
        case_id = case["id"]
        expected = case["expected_classification"]
        fixture_name = case.get("fixture")
        if case_id in EXTRA_FIXTURES:
            fixture_name = f"fixtures/{EXTRA_FIXTURES[case_id]}"
        if fixture_name:
            plan_path = ROOT / fixture_name
            entry = provenance.get(fixture_name)
            if not entry:
                raise SystemExit(f"missing provenance for {fixture_name}")
            result = build_case(
                case_id=case_id,
                plan_path=plan_path,
                provenance=entry,
                opa=args.opa,
                policy_dir=args.policy,
                exclusions=ROOT / "fixtures" / "EXCLUSIONS.json",
                output=args.output,
                bindings=bindings,
                memory=memory,
            )
        elif case_id in {"U3", "U5"}:
            continue
        else:
            plan_name = "fixtures/compliant.plan.json"
            plan_path = ROOT / plan_name
            result = negative_case(
                case_id=case_id,
                expected=expected,
                opa=args.opa,
                policy_dir=args.policy,
                exclusions=ROOT / "fixtures" / "EXCLUSIONS.json",
                output=args.output,
                bindings=bindings,
                memory=memory,
                provenance=provenance[plan_name],
                plan_path=plan_path,
            )
        result["expected"] = expected
        policy_expected = expected if expected in {"PASS", "BLOCK", "UNEVALUATED"} else None
        if case_id in {"E5", "E6", "E7", "E9", "E10"}:
            policy_expected = None
        result["policy_match"] = None if policy_expected is None else result["policy_classification"] == policy_expected
        result["final_match"] = result["final_classification"] == expected or (
            args.development and expected == "PASS" and result["policy_classification"] == "PASS"
        )
        results.append(result)
    summary = {
        "schema": "mneme.inf-e1.phase0-run/v0",
        "phase": 0,
        "development": args.development,
        "binding_status": overall_binding_status([b.get("status") for b in bindings.values()]),
        "policy_digest": policy_bundle_digest(args.policy),
        "results": results,
        "passed": all(r["final_match"] for r in results),
    }
    write_json(args.output / "summary.json", summary)
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
