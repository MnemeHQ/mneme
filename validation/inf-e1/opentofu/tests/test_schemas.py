from __future__ import annotations

from adapter_ot import schemas
from conftest import decision, generation, step


def test_valid_decision_document():
    result = schemas.validate_policy_document(decision(), "INF-001")
    assert result.valid is True


def test_multi_decision_coverage_is_allowed():
    document = decision(
        coverage=[
            {"decision_id": "INF-001", "resource_address": "r", "change_action": "create", "outcome": "APPLIED", "reason_code": "supported_resource_evaluated", "reason": "x"},
            {"decision_id": "INF-002", "resource_address": "r", "change_action": "create", "outcome": "APPLIED", "reason_code": "supported_resource_evaluated", "reason": "x"},
        ]
    )
    assert schemas.validate_policy_document(document, "INF-001").valid is True


def test_extra_document_key_is_rejected():
    document = decision()
    document["extra"] = True
    result = schemas.validate_policy_document(document, "INF-001")
    assert result.valid is False


def test_violation_extra_key_is_rejected():
    document = decision(
        status="BLOCK",
        violations=[{"decision_id": "INF-001", "resource_address": "r", "change_action": "create", "reason": "x", "extra": 1}],
    )
    result = schemas.validate_policy_document(document, "INF-001")
    assert result.valid is False


def test_violation_wrong_decision_is_rejected():
    document = decision(
        status="BLOCK",
        violations=[{"decision_id": "INF-002", "resource_address": "r", "change_action": "create", "reason": "x"}],
    )
    result = schemas.validate_policy_document(document, "INF-001")
    assert result.valid is False


def test_coverage_missing_reason_code_is_rejected():
    document = decision()
    document["coverage"][0].pop("reason_code")
    result = schemas.validate_policy_document(document, "INF-001")
    assert result.valid is False


def test_coverage_bad_outcome_is_rejected():
    document = decision()
    document["coverage"][0]["outcome"] = "MAYBE"
    result = schemas.validate_policy_document(document, "INF-001")
    assert result.valid is False


def test_block_without_violations_is_rejected():
    result = schemas.validate_policy_document(decision(status="BLOCK"), "INF-001")
    assert result.valid is False


def test_binding_view_requires_separate_fields():
    view = {
        "execution_sha256": "a" * 64,
        "canonical_binding_entrypoint": "inf_e1/admin_ingress/decision",
        "executable_opa_query": "data.inf_e1.admin_ingress.decision",
        "source_execution_entrypoint": "data.inf_e1.admin_ingress.decision",
    }
    result = schemas.validate_binding_view(
        view, "inf_e1/admin_ingress/decision", "data.inf_e1.admin_ingress.decision"
    )
    assert result.valid is True


def test_binding_view_substitution_is_rejected():
    view = {
        "execution_sha256": "a" * 64,
        "canonical_binding_entrypoint": "data.inf_e1.admin_ingress.decision",
        "executable_opa_query": "data.inf_e1.admin_ingress.decision",
        "source_execution_entrypoint": "data.inf_e1.admin_ingress.decision",
    }
    result = schemas.validate_binding_view(
        view, "inf_e1/admin_ingress/decision", "data.inf_e1.admin_ingress.decision"
    )
    assert result.valid is False


def test_generation_requires_a7_booleans():
    document = generation()
    document["a7"]["initialization_writable"] = False
    result = schemas.validate_generation(document)
    assert result.valid is False


def test_generation_requires_owner_acceptance_for_not_instrumented_writes():
    document = generation()
    document["evaluation"]["writes_outside_output_dir"].pop("owner_acceptance_ref")
    result = schemas.validate_generation(document)
    assert result.valid is False


def test_generation_requires_plan_json_from_show():
    document = generation()
    document["evaluation"]["plan_json_source"] = "rerun"
    result = schemas.validate_generation(document)
    assert result.valid is False


def test_valid_step_record():
    assert schemas.validate_step(step("opa", timeout=120), "opa").valid is True


def test_step_requires_timeout_field():
    record = step("opa", timeout=120)
    record.pop("timeout_seconds")
    assert schemas.validate_step(record, "opa").valid is False


def test_step_rejects_string_exit_code():
    record = step("opa", timeout=120)
    record["exit_code"] = "0"
    assert schemas.validate_step(record, "opa").valid is False
