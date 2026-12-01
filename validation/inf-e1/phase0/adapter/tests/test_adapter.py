from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from adapter.adapter import (
    APPLIED_REASON,
    DELETE_REASON,
    TRUST_ASSUMPTION,
    UNKNOWN_REASON,
    VerificationResult,
    build_inventory,
    classify,
    execution_claim,
    load_exclusions,
    validate_applicability,
    validate_coverage,
    validate_policy_document,
    verified_policy_status,
)

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "fixtures"


def load(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def coverage_for(inventory, decision=None):
    records = []
    for entry in inventory.entries:
        if entry.expected_outcome is None or entry.action == "invalid":
            continue
        for entry_decision in entry.decisions:
            if decision is not None and entry_decision != decision:
                continue
            records.append({
                "decision_id": entry_decision,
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
        plan_provenance_valid=True,
        execution_verified=True,
        policy_status="PASS",
        subject_status="verified",
        config_integrity="valid",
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


def test_policy_document_validation_rejects_missing_and_malformed():
    missing = validate_policy_document(None, "INF-001")
    assert missing.status == "MISSING"
    malformed = validate_policy_document({"status": "MAYBE"}, "INF-001")
    assert malformed.status == "MALFORMED"
    wrong_decision = validate_policy_document(
        {
            "status": "BLOCK",
            "violations": [{
                "decision_id": "INF-002",
                "resource_address": "x",
                "change_action": "create",
                "reason": "r",
            }],
            "coverage": [],
            "incomplete": [],
            "input_errors": [],
        },
        "INF-001",
    )
    assert wrong_decision.status == "MALFORMED"
    block_without_violation = validate_policy_document(
        {
            "status": "BLOCK",
            "violations": [],
            "coverage": [],
            "incomplete": [],
            "input_errors": [],
        },
        "INF-001",
    )
    assert block_without_violation.status == "MALFORMED"


def test_verified_policy_status_is_independent_of_raw_status():
    inventory = build_inventory(load("deferred.plan.json"), load_exclusions(FIXTURES / "EXCLUSIONS.json"))
    coverage = validate_coverage(inventory, [])
    applicability = validate_applicability(inventory, coverage)
    outcome = validate_policy_document(
        {
            "status": "PASS",
            "violations": [],
            "coverage": [],
            "incomplete": [],
            "input_errors": [],
        },
        "INF-001",
    )
    assert outcome.status == "PASS"
    assert verified_policy_status(
        inventory=inventory,
        coverage=coverage,
        applicability=applicability,
        policy_outcome=outcome,
    ) == "UNEVALUATED"


def test_execution_claim_requires_an_explicit_verified_result():
    assert execution_claim(None, None) == "no_observation"
    assert execution_claim({"capture": "direct"}, None) == "no_observation"
    assert execution_claim(
        {"capture": "direct"},
        VerificationResult(False, ("bad",), {}),
    ) == "no_observation"
    assert execution_claim(
        {"capture": "direct"},
        VerificationResult(True, (), {}),
    ) == "execution_observed"


def test_classify_has_no_permissive_execution_default():
    inventory = build_inventory(load("compliant.plan.json"), load_exclusions(FIXTURES / "EXCLUSIONS.json"))
    coverage = validate_coverage(inventory, coverage_for(inventory))
    applicability = validate_applicability(inventory, coverage)
    base = {
        "inventory": inventory,
        "coverage": coverage,
        "applicability": applicability,
        "violations": [],
        "binding_status": "valid",
        "plan_provenance_class": "toolchain_generated",
        "plan_provenance_valid": True,
        "policy_status": "PASS",
        "subject_status": "verified",
        "config_integrity": "valid",
    }
    with pytest.raises(TypeError):
        classify(**base)
    assert classify(**{**base, "execution_verified": False}) == "UNEVALUATED"
    assert classify(**{**base, "execution_verified": True}) == "PASS"
    assert classify(**{**base, "execution_verified": True, "binding_status": "stale"}) == "NO_VERIFIED_PASS"
    assert classify(**{
        **base,
        "execution_verified": True,
        "plan_provenance_class": "synthetic_fault_injection",
    }) == "UNEVALUATED"
    assert classify(**{
        **base,
        "execution_verified": True,
        "subject_status": "mismatch",
    }) == "REJECT_EVIDENCE"
    assert classify(**{
        **base,
        "execution_verified": True,
        "config_integrity": "invalid",
    }) == "UNEVALUATED"


def test_trust_assumption_is_stable():
    assert TRUST_ASSUMPTION == "harness_local_not_independently_authenticated"


def test_applied_reason_constant():
    assert APPLIED_REASON == "supported_resource_evaluated"
