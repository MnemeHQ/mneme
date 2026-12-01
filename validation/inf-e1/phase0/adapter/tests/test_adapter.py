from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from adapter.adapter import (
    APPLIED_REASON,
    DELETE_REASON,
    TRUST_ASSUMPTION,
    UNKNOWN_REASON,
    build_inventory,
    classify,
    execution_claim,
    load_exclusions,
    validate_applicability,
    validate_coverage,
)

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "fixtures"


def load(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def coverage_for(inventory):
    records = []
    for entry in inventory.entries:
        if entry.expected_outcome is None or entry.action == "invalid":
            continue
        for decision in entry.decisions:
            records.append({
                "decision_id": decision,
                "resource_address": entry.address,
                "change_action": entry.action,
                "outcome": entry.expected_outcome,
                "reason_code": entry.reason_code,
                "reason": entry.reason,
            })
    return records


def test_compliant_plan_coverage_and_applicability_are_complete():
    inventory = build_inventory(load("compliant.plan.json"), load_exclusions(FIXTURES / "EXCLUSIONS.json"))
    coverage = validate_coverage(inventory, coverage_for(inventory))
    applicability = validate_applicability(inventory, coverage)
    assert coverage.status == "complete"
    assert applicability.status == "valid"
    assert len(coverage.expected_keys) == 5


def test_missing_coverage_is_incomplete_and_not_applicable():
    inventory = build_inventory(load("compliant.plan.json"), load_exclusions(FIXTURES / "EXCLUSIONS.json"))
    records = coverage_for(inventory)[:-1]
    coverage = validate_coverage(inventory, records)
    applicability = validate_applicability(inventory, coverage)
    assert coverage.status == "incomplete"
    assert coverage.missing
    assert applicability.status == "invalid"


def test_duplicate_coverage_is_incomplete():
    inventory = build_inventory(load("compliant.plan.json"), load_exclusions(FIXTURES / "EXCLUSIONS.json"))
    records = coverage_for(inventory)
    coverage = validate_coverage(inventory, records + [records[0]])
    assert coverage.status == "incomplete"
    assert coverage.duplicates


def test_excluded_on_applicable_ingress_is_invalid_applicability():
    inventory = build_inventory(load("public-ssh.plan.json"), load_exclusions(FIXTURES / "EXCLUSIONS.json"))
    records = coverage_for(inventory)
    for record in records:
        if record["decision_id"] == "INF-001":
            record["outcome"] = "EXCLUDED"
            record["reason_code"] = DELETE_REASON
    coverage = validate_coverage(inventory, records)
    applicability = validate_applicability(inventory, coverage)
    assert coverage.status == "complete"
    assert applicability.status == "invalid"


def test_unknown_type_requires_unevaluated_coverage():
    plan = {
        "format_version": "1.2",
        "terraform_version": "1.17.0",
        "applyable": True,
        "complete": True,
        "errored": False,
        "resource_changes": [{
            "address": "aws_unknown_firewall_thing.example",
            "mode": "managed",
            "type": "aws_unknown_firewall_thing",
            "name": "example",
            "provider_name": "aws",
            "change": {"actions": ["create"], "before": None, "after": {}, "after_unknown": {}},
        }],
    }
    inventory = build_inventory(plan, load_exclusions(FIXTURES / "EXCLUSIONS.json"))
    assert len(inventory.unknown_or_unsupported) == 1
    assert len(inventory.expected_keys()) == 3
    records = coverage_for(inventory)
    assert {r["outcome"] for r in records} == {"UNEVALUATED"}
    assert {r["reason_code"] for r in records} == {UNKNOWN_REASON}
    coverage = validate_coverage(inventory, records)
    applicability = validate_applicability(inventory, coverage)
    assert coverage.status == "complete"
    assert applicability.status == "valid"


def test_supported_delete_requires_explicit_record():
    inventory = build_inventory(load("delete-violating.plan.json"), load_exclusions(FIXTURES / "EXCLUSIONS.json"))
    assert len(inventory.expected_keys()) == 2
    empty = validate_coverage(inventory, [])
    assert empty.status == "incomplete"
    records = coverage_for(inventory)
    coverage = validate_coverage(inventory, records)
    applicability = validate_applicability(inventory, coverage)
    assert coverage.status == "complete"
    assert applicability.status == "valid"
    assert {r["reason_code"] for r in records} == {DELETE_REASON}


def test_malformed_action_is_an_explicit_input_error():
    plan = {
        "format_version": "1.2",
        "terraform_version": "1.17.0",
        "applyable": True,
        "complete": True,
        "errored": False,
        "resource_changes": [{
            "address": "aws_vpc_security_group_ingress_rule.bad",
            "mode": "managed",
            "type": "aws_vpc_security_group_ingress_rule",
            "name": "bad",
            "provider_name": "aws",
            "change": {"actions": ["create", "update"], "before": None, "after": {}, "after_unknown": {}},
        }],
    }
    inventory = build_inventory(plan, load_exclusions(FIXTURES / "EXCLUSIONS.json"))
    assert inventory.input_errors
    assert inventory.expected_keys() == set()
    coverage = validate_coverage(inventory, [])
    applicability = validate_applicability(inventory, coverage)
    result = classify(
        inventory=inventory,
        coverage=coverage,
        applicability=applicability,
        violations=[],
        binding_status="valid",
        plan_provenance_class="toolchain_generated",
        execution={"capture": "direct"},
    )
    assert result == "UNEVALUATED"


def test_incomplete_plan_is_an_input_error():
    plan = {
        "format_version": "1.2",
        "terraform_version": "1.17.2",
        "applyable": True,
        "complete": False,
        "errored": False,
        "resource_changes": [],
    }
    inventory = build_inventory(plan, load_exclusions(FIXTURES / "EXCLUSIONS.json"))
    assert inventory.input_errors


def test_execution_claim_requires_direct_consistent_record():
    assert execution_claim(None) == "no_observation"
    assert execution_claim({"capture": "absent"}) == "no_observation"
    incomplete = {"capture": "direct", "harness_sha256": "x", "exit_code": 0}
    assert execution_claim(incomplete) == "no_observation"
    complete = {
        "capture": "direct",
        "harness_sha256": "x",
        "argv": ["opa"],
        "cwd": ".",
        "input_sha256_before": "x",
        "policy_bundle_sha256_before": "x",
        "opa_sha256": "x",
        "started_at": "2026-01-01T00:00:00Z",
        "finished_at": "2026-01-01T00:00:01Z",
        "exit_code": 0,
        "stdout_sha256": "x",
        "stderr_sha256": "x",
        "decision_sha256": "x",
    }
    assert execution_claim(complete) == "execution_observed"


def test_pass_requires_toolchain_provenance_and_valid_binding():
    inventory = build_inventory(load("compliant.plan.json"), load_exclusions(FIXTURES / "EXCLUSIONS.json"))
    coverage = validate_coverage(inventory, coverage_for(inventory))
    applicability = validate_applicability(inventory, coverage)
    execution = {
        "capture": "direct",
        "harness_sha256": "x",
        "argv": ["opa"],
        "cwd": ".",
        "input_sha256_before": "x",
        "policy_bundle_sha256_before": "x",
        "opa_sha256": "x",
        "started_at": "2026-01-01T00:00:00Z",
        "finished_at": "2026-01-01T00:00:01Z",
        "exit_code": 0,
        "stdout_sha256": "x",
        "stderr_sha256": "x",
        "decision_sha256": "x",
    }
    base = dict(
        inventory=inventory,
        coverage=coverage,
        applicability=applicability,
        violations=[],
        binding_status="valid",
        plan_provenance_class="toolchain_generated",
        execution=execution,
    )
    assert classify(**base) == "PASS"
    assert classify(**{**base, "binding_status": "stale"}) == "NO_VERIFIED_PASS"
    assert classify(**{**base, "plan_provenance_class": "synthetic_fault_injection"}) == "UNEVALUATED"
    assert classify(**{**base, "execution": {"capture": "absent"}}) == "UNEVALUATED"


def test_trust_assumption_is_stable():
    assert TRUST_ASSUMPTION == "harness_local_not_independently_authenticated"


def test_applied_reason_constant():
    assert APPLIED_REASON == "supported_resource_evaluated"
