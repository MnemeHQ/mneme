"""OT-R2.4 at the actual Phase 0 boundary.

Phase 0 has no evidence-file consumer. These tests use the real Phase 0
verification/classification functions, not ``build_evidence`` and not
``run_variant`` (which re-executes OPA and is therefore OT2.2-only).
"""
from __future__ import annotations

from pathlib import Path

from adapter_ot.phase0_reuse import phase0_adapter


def test_phase0_classify_rejects_opentofu_provenance():
    plan = {"resource_changes": [{"address": "r", "type": "aws_vpc_security_group_ingress_rule", "mode": "managed", "change": {"actions": ["create"]}}]}
    inventory = phase0_adapter.build_inventory(plan, phase0_adapter.load_exclusions(Path("validation/inf-e1/phase0/fixtures/EXCLUSIONS.json")))
    coverage_records = [
        {
            "decision_id": decision_id,
            "resource_address": "r",
            "change_action": "create",
            "outcome": "APPLIED",
            "reason_code": "supported_resource_evaluated",
            "reason": "supported change is in decision scope",
        }
        for decision_id, _address, _action in sorted(inventory.expected_keys())
    ]
    coverage = phase0_adapter.validate_coverage(inventory, coverage_records)
    applicability = phase0_adapter.validate_applicability(inventory, coverage)
    assert coverage.status == "complete"
    assert applicability.status == "valid"
    result = phase0_adapter.classify(
        inventory=inventory,
        coverage=coverage,
        applicability=applicability,
        violations=[],
        binding_status="valid",
        plan_provenance_class="toolchain_generated_opentofu",
        plan_provenance_valid=True,
        execution_verified=True,
        policy_status="PASS",
        subject_status="verified",
        config_integrity="valid",
    )
    assert result == "UNEVALUATED"


def test_phase0_execution_verifier_rejects_opentofu_record(tmp_path):
    from conftest import PHASE0_ROOT

    ot_execution = {
        "canonical_binding_entrypoint": "inf_e1/admin_ingress/decision",
        "executable_opa_query": "data.inf_e1.admin_ingress.decision",
        "capture": "direct",
    }
    opa = tmp_path / "opa"
    opa.write_bytes(b"fake-opa")
    result = phase0_adapter.verify_execution(
        ot_execution,
        input_path=PHASE0_ROOT / "fixtures" / "compliant.plan.json",
        policy_dir=PHASE0_ROOT / "policy",
        exclusions_path=PHASE0_ROOT / "fixtures" / "EXCLUSIONS.json",
        capabilities_path=PHASE0_ROOT / "policy" / "capabilities.json",
        opa_path=opa,
        harness_path=PHASE0_ROOT / "harness" / "run_opa.py",
        entrypoint="data.inf_e1.admin_ingress.decision",
        entrypoint_source=PHASE0_ROOT / "policy" / "admin_ingress.rego",
        decision=None,
        decision_schema_valid=False,
        decision_status="UNKNOWN",
        stdout_path=None,
        stderr_path=None,
        require_isolation=True,
        expected_isolation_mode="docker_network_none",
    )
    assert result.verified is False
    assert any("entrypoint" in problem for problem in result.problems)
