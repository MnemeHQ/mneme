from __future__ import annotations

from adapter_ot import case_eval
from conftest import decision, ingress_plan, profile

ALL = ("INF-001", "INF-002", "INF-003")
EXCLUSIONS = (frozenset(), frozenset({"aws_security_group"}))


def _documents():
    return {
        "INF-001": decision(
            coverage=[
                {
                    "decision_id": "INF-001",
                    "resource_address": "aws_vpc_security_group_ingress_rule.ssh",
                    "change_action": "create",
                    "outcome": "APPLIED",
                    "reason_code": "supported_resource_evaluated",
                    "reason": "x",
                }
            ]
        ),
        "INF-002": decision(
            coverage=[
                {
                    "decision_id": "INF-002",
                    "resource_address": "aws_vpc_security_group_ingress_rule.ssh",
                    "change_action": "create",
                    "outcome": "APPLIED",
                    "reason_code": "supported_resource_evaluated",
                    "reason": "x",
                }
            ]
        ),
        "INF-003": decision(),
    }


def _evaluate(lock, **overrides):
    values = dict(  # noqa: C408 - keyword form is clearer for overrides
        plan=ingress_plan(),
        profile=profile(lock),
        toolchain_lock=lock,
        decision_documents=_documents(),
        exclusions=EXCLUSIONS,
        execution_verified_by_decision={decision: True for decision in ALL},
        binding_status_by_decision={decision: "valid" for decision in ALL},
        plan_provenance_class="toolchain_generated_opentofu",
        plan_provenance_valid=True,
        subject_status="verified",
        config_integrity="valid",
        required_decisions=ALL,
    )
    values.update(overrides)
    return case_eval.evaluate_case(**values)


def test_all_three_decisions_aggregate_pass(lock):
    result = _evaluate(lock)
    assert set(result.decisions) == set(ALL)
    assert result.aggregate == "PASS"


def test_missing_inf_002_cannot_aggregate_pass(lock):
    docs = _documents()
    docs.pop("INF-002")
    result = _evaluate(lock, decision_documents=docs)
    assert result.aggregate != "PASS"
    assert any("missing required decision" in problem for problem in result.problems)


def test_missing_inf_003_cannot_aggregate_pass(lock):
    docs = _documents()
    docs.pop("INF-003")
    result = _evaluate(lock, decision_documents=docs)
    assert result.aggregate != "PASS"


def test_invalid_binding_cannot_aggregate_pass(lock):
    result = _evaluate(
        lock,
        binding_status_by_decision={"INF-001": "invalid", "INF-002": "valid", "INF-003": "valid"},
    )
    assert result.aggregate != "PASS"


def test_invalid_subject_cannot_aggregate_pass(lock):
    result = _evaluate(lock, subject_status="mismatch")
    assert result.aggregate != "PASS"


def test_schema_failure_cannot_aggregate_pass(lock):
    docs = _documents()
    docs["INF-001"]["coverage"][0]["outcome"] = "MAYBE"
    result = _evaluate(lock, decision_documents=docs)
    assert result.aggregate != "PASS"


def test_unverified_execution_cannot_aggregate_pass(lock):
    result = _evaluate(
        lock,
        execution_verified_by_decision={"INF-001": False, "INF-002": True, "INF-003": True},
    )
    assert result.aggregate != "PASS"


def test_parse_decisions_accepts_frozen_forms():
    assert case_eval.parse_decisions("INF-001/002/003") == ("INF-001", "INF-002", "INF-003")
    assert case_eval.parse_decisions(["INF-001", "INF-002"]) == ("INF-001", "INF-002")
