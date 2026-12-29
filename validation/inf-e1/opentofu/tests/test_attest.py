from __future__ import annotations

import json
from pathlib import Path

from adapter_ot.phase0_reuse import phase0_primitives
from conftest import generation, step
from harness import attest


def _bundle(tmp_path: Path, verify_exit: int = 0):
    execution = {"entrypoint": "data.inf_e1.admin_ingress.decision", "capture": "direct"}
    execution_path = tmp_path / "execution.json"
    execution_path.write_text(json.dumps(execution), encoding="utf-8")
    binding = {
        "execution_sha256": phase0_primitives.sha256_json(execution),
        "canonical_binding_entrypoint": "inf_e1/admin_ingress/decision",
        "executable_opa_query": "data.inf_e1.admin_ingress.decision",
        "source_execution_entrypoint": "data.inf_e1.admin_ingress.decision",
    }
    binding_path = tmp_path / "binding-view.json"
    binding_path.write_text(json.dumps(binding), encoding="utf-8")
    generation_path = tmp_path / "generation.json"
    generation_path.write_text(json.dumps(generation()), encoding="utf-8")
    verification_path = tmp_path / "verification.json"
    verification_path.write_text(json.dumps({"verified": True, "problems": [], "checks": {}}), encoding="utf-8")
    run_record = {
        "schema": "mneme.inf-e1.opentofu.run-record/v0",
        "implementation_revision": "a" * 40,
        "supervisor_sha256": "b" * 64,
        "steps": {
            "plan": step("plan"),
            "show": step("show"),
            "opa": step("opa", exit_code=0, timeout=120),
            "verify": step("verify", exit_code=verify_exit),
        },
        "artifacts": {
            "verification.json": phase0_primitives.sha256_file(verification_path),
        },
    }
    run_record_path = tmp_path / "run-record.json"
    run_record_path.write_text(json.dumps(run_record), encoding="utf-8")
    return run_record_path, verification_path, generation_path, execution_path, binding_path


def test_valid_attestation_binds_verifier_exit(tmp_path):
    paths = _bundle(tmp_path)
    result = attest.attest_run(
        run_record_path=paths[0],
        verification_path=paths[1],
        generation_path=paths[2],
        execution_path=paths[3],
        binding_view_path=paths[4],
        expected_binding_entrypoint="inf_e1/admin_ingress/decision",
        expected_opa_query="data.inf_e1.admin_ingress.decision",
    )
    assert result.valid is True


def test_nonzero_verifier_exit_invalidates_attestation(tmp_path):
    paths = _bundle(tmp_path, verify_exit=1)
    result = attest.attest_run(
        run_record_path=paths[0],
        verification_path=paths[1],
        generation_path=paths[2],
        execution_path=paths[3],
        binding_view_path=paths[4],
        expected_binding_entrypoint="inf_e1/admin_ingress/decision",
        expected_opa_query="data.inf_e1.admin_ingress.decision",
    )
    assert result.valid is False
    assert any("verifier exit" in problem for problem in result.problems)


def test_verification_hash_mismatch_invalidates_attestation(tmp_path):
    run_record_path, verification_path, generation_path, execution_path, binding_path = _bundle(tmp_path)
    record = json.loads(run_record_path.read_text(encoding="utf-8"))
    record["artifacts"]["verification.json"] = "c" * 64
    run_record_path.write_text(json.dumps(record), encoding="utf-8")
    result = attest.attest_run(
        run_record_path=run_record_path,
        verification_path=verification_path,
        generation_path=generation_path,
        execution_path=execution_path,
        binding_view_path=binding_path,
        expected_binding_entrypoint="inf_e1/admin_ingress/decision",
        expected_opa_query="data.inf_e1.admin_ingress.decision",
    )
    assert result.valid is False
