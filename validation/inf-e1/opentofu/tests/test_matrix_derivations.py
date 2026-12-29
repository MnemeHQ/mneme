from __future__ import annotations

import json
from pathlib import Path

from adapter_ot import case_eval, subject
from adapter_ot.phase0_reuse import phase0_binding, phase0_primitives
from conftest import PHASE0_ROOT, decision, ingress_plan, profile

EXCLUSIONS = (frozenset(), frozenset({"aws_security_group"}))
ALL = ("INF-001", "INF-002", "INF-003")


def test_unbound_binding_derived_from_real_validator_cannot_pass(lock):
    bindings = phase0_binding.load_binding_set(
        PHASE0_ROOT / "policy" / "bindings" / "candidate.json",
        policy_dir=PHASE0_ROOT / "policy",
        memory=phase0_primitives.load_json(PHASE0_ROOT / "fixture-memory" / "project_memory.json"),
        manifest=phase0_primitives.load_json(PHASE0_ROOT / "policy" / "policy-manifest.json"),
        policy_digest="6e4f7616186bc7506fe66c0df1ac03d73e96867bd48dbe3a1359b118541016ce",
        policy_frozen_at="2026-12-01T19:03:46Z",
    )
    assert bindings.set_status == "unbound"
    docs = {decision_id: decision() for decision_id in ALL}
    result = case_eval.evaluate_case(
        plan=ingress_plan(),
        profile=profile(lock),
        toolchain_lock=lock,
        decision_documents=docs,
        exclusions=EXCLUSIONS,
        execution_verified_by_decision={decision_id: True for decision_id in ALL},
        binding_status_by_decision={decision_id: "unbound" for decision_id in ALL},
        plan_provenance_class="toolchain_generated_opentofu",
        plan_provenance_valid=True,
        subject_status="verified",
        config_integrity="valid",
        required_decisions=ALL,
    )
    assert result.aggregate != "PASS"


def test_stale_subject_derived_from_hashes_cannot_pass(lock, tmp_path):
    plan_json = tmp_path / "stale-plan.json"
    plan_json.write_text(json.dumps(ingress_plan()), encoding="utf-8")
    binary = tmp_path / "stale-plan.tfplan"
    binary.write_bytes(b"binary-plan")
    execution = {"input_sha256_before": "f1" * 32}
    provenance = {
        "fixture_sha256": phase0_primitives.sha256_file(plan_json),
        "class": "toolchain_generated_opentofu",
    }
    result = subject.derive_subject_status(
        plan_binary_path=binary,
        plan_json_path=plan_json,
        execution=execution,
        provenance=provenance,
        revision_record=None,
        expected_revision=None,
        require_revision=False,
    )
    assert result.status == "mismatch"
    docs = {decision_id: decision() for decision_id in ALL}
    evaluation = case_eval.evaluate_case(
        plan=ingress_plan(),
        profile=profile(lock),
        toolchain_lock=lock,
        decision_documents=docs,
        exclusions=EXCLUSIONS,
        execution_verified_by_decision={decision_id: True for decision_id in ALL},
        binding_status_by_decision={decision_id: "valid" for decision_id in ALL},
        plan_provenance_class="toolchain_generated_opentofu",
        plan_provenance_valid=True,
        subject_status=result.status,
        config_integrity="valid",
        required_decisions=ALL,
    )
    assert evaluation.aggregate != "PASS"


def test_generation_lock_rejects_replaced_lock():
    result = subject.derive_subject_status(
        plan_binary_path=Path(__file__),
        plan_json_path=Path(__file__),
        execution={"input_sha256_before": "a1" * 32},
        provenance={"fixture_sha256": "b2" * 32, "class": "toolchain_generated_opentofu"},
        revision_record=None,
        expected_revision=None,
        require_revision=False,
    )
    assert result.status == "mismatch"
