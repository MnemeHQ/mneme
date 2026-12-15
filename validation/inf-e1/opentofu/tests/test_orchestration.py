from __future__ import annotations

import json

import pytest
from conftest import OT_ROOT, PHASE0_ROOT
from orchestration import (
    AUTHORIZATION_SCHEMA,
    execute_case,
    validate_execution_authorization,
    validate_isolation_bundle,
)


def _auth(revision: str, lock: str, policy: str) -> dict:
    return {
        "schema": AUTHORIZATION_SCHEMA,
        "phase": "OT2",
        "status": "authorized",
        "implementation_revision": revision,
        "config_lock_sha256": lock,
        "policy_digest": policy,
        "authorized_by": "TheoV823",
        "authorized_at": "2026-12-02T21:00:00Z",
    }


def test_execution_authorization_matches_revision_lock_and_policy():
    result = validate_execution_authorization(
        _auth("a" * 40, "b" * 64, "c" * 64),
        implementation_revision="a" * 40,
        config_lock_sha256="b" * 64,
        policy_digest="c" * 64,
    )
    assert result.valid is True


def test_execution_authorization_rejects_mismatch():
    result = validate_execution_authorization(
        _auth("a" * 40, "b" * 64, "c" * 64),
        implementation_revision="d" * 40,
        config_lock_sha256="e" * 64,
        policy_digest="f" * 64,
    )
    assert result.valid is False


def test_isolation_bundle_requires_negative_and_positive_controls():
    negative = {"mode": "docker_network_none", "verified": True, "probe": {"blocked": True, "dns": "blocked:x", "tcp": "blocked:y"}, "container_image": "img"}
    positive = {"pass": True, "network": "bridge", "observed": {"dns": "resolved", "tcp": "connected", "blocked": False}}
    ok, problems = validate_isolation_bundle(negative, positive, "img")
    assert ok is True, problems
    negative["probe"]["blocked"] = False
    assert validate_isolation_bundle(negative, positive, "img")[0] is False


def test_execute_case_refuses_without_authorization(tmp_path):
    revision = tmp_path / "revision.json"
    revision.write_text(json.dumps({"revision": "a" * 40}), encoding="utf-8")
    authorization = tmp_path / "authorization.json"
    authorization.write_text(json.dumps(_auth("d" * 40, "e" * 64, "f" * 64)), encoding="utf-8")
    with pytest.raises(PermissionError):
        execute_case(
            case_id="P1",
            output=tmp_path / "out",
            plan_path=tmp_path / "plan.json",
            plan_binary_path=tmp_path / "plan.tfplan",
            profile_path=tmp_path / "profile.json",
            generation_path=tmp_path / "generation.json",
            policy_dir=PHASE0_ROOT / "policy",
            manifest_path=PHASE0_ROOT / "policy" / "policy-manifest.json",
            capabilities_path=PHASE0_ROOT / "policy" / "capabilities.json",
            exclusions_path=PHASE0_ROOT / "fixtures" / "EXCLUSIONS.json",
            memory_path=PHASE0_ROOT / "fixture-memory" / "project_memory.json",
            expectations_path=OT_ROOT / "EXPECTATIONS-OT.json",
            regressions_path=OT_ROOT / "REGRESSIONS-OT.json",
            toolchain_lock_path=OT_ROOT / "toolchain.lock.json",
            config_lock_path=OT_ROOT / "experiment.lock.json",
            provenance_path=OT_ROOT / "fixtures" / "PROVENANCE.json",
            binding_set_path=PHASE0_ROOT / "policy" / "bindings" / "candidate.json",
            revision_path=revision,
            expected_revision="a" * 40,
            opa_path=tmp_path / "opa",
            harness_path=PHASE0_ROOT / "harness" / "run_opa.py",
            queries={"INF-001": "data.inf_e1.admin_ingress.decision"},
            entrypoints={"INF-001": "inf_e1/admin_ingress/decision"},
            entrypoint_sources={"INF-001": PHASE0_ROOT / "policy" / "admin_ingress.rego"},
            timeout_seconds=120,
            authorization_path=authorization,
            isolation_record_path=tmp_path / "isolation.json",
            positive_control_path=tmp_path / "positive.json",
            owner_approval_path=tmp_path / "owner.json",
        )
    assert not (tmp_path / "out").exists()
