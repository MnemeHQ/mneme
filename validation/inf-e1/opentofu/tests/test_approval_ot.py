from __future__ import annotations

import json
from pathlib import Path

from adapter_ot import approval_ot
from adapter_ot.phase0_reuse import phase0_binding

POLICY = "6e4f7616186bc7506fe66c0df1ac03d73e96867bd48dbe3a1359b118541016ce"
ENTRYPOINTS = {
    "INF-001": ("dver-84c87cde38c20ab2669cdaa56d4f61e0", "inf_e1/admin_ingress/decision"),
    "INF-002": ("dver-d073c2bc3c4dbde4372cff4ff6e8a11d", "inf_e1/database_ingress/decision"),
    "INF-003": ("dver-7e230c574824d5c00bdfb64e6b203483", "inf_e1/unrestricted_egress/decision"),
}


def _candidate() -> dict:
    bindings = []
    for decision_id, (version, entrypoint) in ENTRYPOINTS.items():
        bindings.append(
            {
                "schema": "mneme.inf-e1.binding/v0",
                "decision_id": decision_id,
                "decision_version_id": version,
                "external_policy_entrypoint": entrypoint,
                "binding_id": phase0_binding.binding_id_of(decision_id, version, entrypoint, POLICY),
                "status": "unbound",
            }
        )
    return {"schema": "mneme.inf-e1.binding-set/v0", "status": "unbound", "bindings": bindings}


def _approval() -> dict:
    bindings = []
    for decision_id, (version, entrypoint) in ENTRYPOINTS.items():
        query = "data." + entrypoint.replace("/", ".")
        bindings.append(
            {
                "decision_id": decision_id,
                "decision_version_id": version,
                "canonical_binding_entrypoint": entrypoint,
                "executable_opa_query": query,
                "binding_id": phase0_binding.binding_id_of(decision_id, version, entrypoint, POLICY),
            }
        )
    return {
        "schema": approval_ot.APPROVAL_SCHEMA,
        "phase": "opentofu",
        "experiment_id": "OT2",
        "status": "approved",
        "implementation_revision": "a" * 40,
        "config_lock_sha256": "b" * 64,
        "policy_digest": POLICY,
        "bindings": bindings,
        "approval": {
            "approved_by": "Theo Valmis",
            "approved_at": "2026-12-02T20:00:00Z",
            "approval_reference": "https://github.com/MnemeHQ/mneme-enterprise/issues/32#issuecomment-1",
        },
    }


def _validate(tmp_path: Path, approval: dict, **overrides):
    path = tmp_path / "approval.json"
    path.write_text(json.dumps(approval), encoding="utf-8")
    values = dict(  # noqa: C408 - keyword form is clearer for overrides
        approval_path=path,
        candidate_document=_candidate(),
        policy_digest=POLICY,
        config_lock_sha256="b" * 64,
        implementation_revision="a" * 40,
        commit_timestamp="2026-12-02T19:00:00Z",
        policy_frozen_at="2026-12-01T19:03:46Z",
    )
    values.update(overrides)
    return approval_ot.validate_owner_approval_ot(**values)


def test_valid_opentofu_approval(tmp_path):
    result = _validate(tmp_path, _approval())
    assert result.valid is True
    assert result.binding_document is not None


def test_phase0_approval_is_rejected(tmp_path):
    approval = _approval()
    approval["schema"] = "mneme.inf-e1.owner-approval/v0"
    approval["phase"] = 0
    result = _validate(tmp_path, approval)
    assert result.valid is False


def test_wrong_config_lock_is_rejected(tmp_path):
    result = _validate(tmp_path, _approval(), config_lock_sha256="c" * 64)
    assert result.valid is False


def test_version_substitution_is_rejected(tmp_path):
    approval = _approval()
    approval["bindings"][0]["decision_version_id"] = ENTRYPOINTS["INF-002"][0]
    result = _validate(tmp_path, approval)
    assert result.valid is False


def test_missing_decision_is_rejected(tmp_path):
    approval = _approval()
    approval["bindings"].pop()
    result = _validate(tmp_path, approval)
    assert result.valid is False


def test_agent_approver_is_rejected(tmp_path):
    approval = _approval()
    approval["approval"]["approved_by"] = "claude-code agent"
    result = _validate(tmp_path, approval)
    assert result.valid is False


def test_entrypoint_and_query_substitution_is_rejected(tmp_path):
    approval = _approval()
    approval["bindings"][0]["executable_opa_query"] = "data.inf_e1.database_ingress.decision"
    result = _validate(tmp_path, approval)
    assert result.valid is False
