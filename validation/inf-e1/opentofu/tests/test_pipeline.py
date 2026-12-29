from __future__ import annotations

from adapter_ot import pipeline
from conftest import decision, ingress_plan, profile

EXCLUSIONS = (frozenset(), frozenset({"aws_security_group"}))


def _evaluate(lock, doc, **overrides):
    values = dict(  # noqa: C408 - keyword form is clearer for overrides
        plan=ingress_plan(),
        profile=profile(lock),
        toolchain_lock=lock,
        decision_document=doc,
        decision_id="INF-001",
        exclusions=EXCLUSIONS,
        binding_status="valid",
        plan_provenance_class="toolchain_generated_opentofu",
        plan_provenance_valid=True,
        execution_verified=True,
        subject_status="verified",
        config_integrity="valid",
    )
    values.update(overrides)
    return pipeline.evaluate_plan(**values)


def test_pass_requires_generated_provenance_and_binding(lock):
    result = _evaluate(lock, decision())
    assert result.classification == "PASS"


def test_block_preserves_violation(lock):
    doc = decision(
        status="BLOCK",
        violations=[{"decision_id": "INF-001", "resource_address": "aws_vpc_security_group_ingress_rule.ssh", "change_action": "create", "reason": "public"}],
    )
    result = _evaluate(lock, doc)
    assert result.classification == "BLOCK"


def test_unbound_binding_prevents_verified_pass(lock):
    result = _evaluate(lock, decision(), binding_status="unbound")
    assert result.classification == "NO_VERIFIED_PASS"


def test_wrong_provenance_label_is_unevaluated(lock):
    result = _evaluate(lock, decision(), plan_provenance_class="toolchain_generated")
    assert result.classification == "UNEVALUATED"


def test_unverified_execution_is_unevaluated(lock):
    result = _evaluate(lock, decision(), execution_verified=False)
    assert result.classification == "UNEVALUATED"


def test_subject_mismatch_rejects_evidence(lock):
    result = _evaluate(lock, decision(), subject_status="mismatch")
    assert result.classification == "REJECT_EVIDENCE"


def test_envelope_fault_is_unevaluated(lock):
    plan = ingress_plan()
    plan.pop("resource_changes")
    result = _evaluate(lock, decision(), plan=plan)
    assert result.classification == "UNEVALUATED"


def test_schema_validation_is_reported(lock):
    doc = decision()
    doc["coverage"][0]["outcome"] = "MAYBE"
    result = _evaluate(lock, doc)
    assert result.schema_validation.valid is False
    assert result.classification == "UNEVALUATED"
