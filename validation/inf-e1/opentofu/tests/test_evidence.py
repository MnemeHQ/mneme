from __future__ import annotations

from adapter_ot import evidence
from adapter_ot.verify import VerificationReport


def test_claim_requires_verified_execution():
    execution = {"capture": "direct"}
    assert evidence.execution_claim(execution, VerificationReport(False, ("bad",), {})) == "no_observation"
    assert evidence.execution_claim(execution, VerificationReport(True, (), {})) == "execution_observed"


def test_claim_requires_direct_capture():
    assert evidence.execution_claim({"capture": "hash_only"}, VerificationReport(True, (), {})) == "no_observation"


def test_evidence_schema_is_opentofu_specific():
    record = evidence.build_evidence_ot(
        envelope={},
        inventory={},
        coverage={"status": "complete"},
        applicability={"status": "valid"},
        execution={"capture": "direct"},
        execution_verification=VerificationReport(True, (), {}),
        generation={},
        plan_provenance={"class": "toolchain_generated_opentofu"},
        provenance_verification={},
        subject={"status": "verified"},
        decision={"decision_version_id": "dver-x"},
        binding={},
        policy_outcome={"status": "PASS", "violations": []},
        verified_policy_status="PASS",
        classification="PASS",
        config_integrity={},
        isolation={},
    )
    assert record["schema"] == "mneme.inf-e1.opentofu.evidence/v0"
    assert record["claim"] == "execution_observed"
    assert record["binding_dimensions"]["rule"] == "missing"
