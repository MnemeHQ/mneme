from __future__ import annotations

import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import run_matrix
from adapter.approval import (
    APPROVAL_SCHEMA,
    apply_owner_approval,
    validate_owner_approval,
)
from adapter.binding import (
    load_binding_set,
    load_policy_manifest,
    parse_rfc3339,
)
from adapter.primitives import load_json, policy_bundle_digest, sha256_file, write_json

ROOT = Path(__file__).resolve().parents[2]
POLICY_DIR = ROOT / "policy"
MANIFEST = load_policy_manifest(POLICY_DIR / "policy-manifest.json")
MEMORY = load_json(ROOT / "fixture-memory" / "project_memory.json")
CANDIDATE_PATH = POLICY_DIR / "bindings" / "candidate.json"
CANDIDATE = load_json(CANDIDATE_PATH)
POLICY_DIGEST = policy_bundle_digest(POLICY_DIR)
CONFIG_SHA = sha256_file(ROOT / "experiment.lock.json")
REVISION = "a" * 40
PROVENANCE = {
    entry["fixture"]: entry
    for entry in load_json(ROOT / "fixtures" / "PROVENANCE.json")["fixtures"]
}


def candidate_bindings() -> list[dict]:
    return [
        {
            "decision_id": binding["decision_id"],
            "decision_version_id": binding["decision_version_id"],
            "external_policy_entrypoint": binding["external_policy_entrypoint"],
            "binding_id": binding["binding_id"],
        }
        for binding in CANDIDATE["bindings"]
    ]


def approval_document(**overrides) -> dict:
    document = {
        "schema": APPROVAL_SCHEMA,
        "phase": 0,
        "status": "approved",
        "implementation_revision": REVISION,
        "config_lock_sha256": CONFIG_SHA,
        "policy_digest": POLICY_DIGEST,
        "bindings": candidate_bindings(),
        "approval": {
            "approved_by": "review-human",
            "approved_at": "2026-12-02T00:00:00Z",
            "approval_reference": "#857",
        },
    }
    document.update(overrides)
    return document


def validate(tmp_path: Path, document: dict, **overrides):
    path = tmp_path / "owner-approval.json"
    write_json(path, document)
    arguments = {
        "approval_path": path,
        "candidate_document": CANDIDATE,
        "policy_digest": POLICY_DIGEST,
        "config_lock_sha256": CONFIG_SHA,
        "implementation_revision": REVISION,
        "commit_timestamp": "2026-12-01T00:00:00Z",
        "policy_frozen_at": "2026-12-01T19:03:46Z",
    }
    arguments.update(overrides)
    return validate_owner_approval(**arguments)


def test_valid_external_approval_produces_a_structurally_valid_binding_set(tmp_path):
    result = validate(tmp_path, approval_document())
    assert result.valid, result.problems
    assert result.binding_document is not None
    assert result.as_dict()["structural_validation"] == "valid"
    assert result.as_dict()["human_approval_source"] == "external_document"
    assert result.as_dict()["human_approval_authenticated"] is False
    derived_path = tmp_path / "derived-bindings.json"
    write_json(derived_path, result.binding_document)
    bindings = load_binding_set(
        derived_path,
        policy_dir=POLICY_DIR,
        memory=MEMORY,
        manifest=MANIFEST,
        policy_digest=POLICY_DIGEST,
        policy_frozen_at=parse_rfc3339("2026-12-01T19:03:46Z"),
    )
    assert bindings.set_status == "valid", bindings.as_dict()


def test_committed_candidate_remains_unbound(tmp_path):
    validate(tmp_path, approval_document())
    assert load_json(CANDIDATE_PATH)["status"] == "unbound"
    assert all(binding["status"] == "unbound" for binding in load_json(CANDIDATE_PATH)["bindings"])


def test_apply_approval_does_not_mutate_the_candidate():
    original = copy.deepcopy(CANDIDATE)
    derived = apply_owner_approval(CANDIDATE, approval_document())
    assert CANDIDATE == original
    assert derived["status"] == "valid"
    assert all(binding["status"] == "valid" for binding in derived["bindings"])


def test_wrong_revision_config_lock_or_policy_invalidates_approval(tmp_path):
    assert not validate(
        tmp_path,
        approval_document(implementation_revision="b" * 40),
    ).valid
    assert not validate(
        tmp_path,
        approval_document(config_lock_sha256="a1" * 32),
    ).valid
    assert not validate(
        tmp_path,
        approval_document(policy_digest="b2" * 32),
    ).valid


def test_regenerated_configuration_lock_invalidates_approval(tmp_path):
    regenerated = "c3" * 32
    result = validate(tmp_path, approval_document(), config_lock_sha256=regenerated)
    assert not result.valid
    assert any("config_lock_sha256" in problem for problem in result.problems)


def test_binding_tuple_substitution_invalidates_approval(tmp_path):
    document = approval_document()
    document["bindings"][1]["decision_version_id"] = document["bindings"][0]["decision_version_id"]
    result = validate(tmp_path, document)
    assert not result.valid
    assert any("INF-002" in problem for problem in result.problems)


def test_missing_or_duplicate_binding_invalidates_approval(tmp_path):
    document = approval_document()
    document["bindings"] = document["bindings"][:2]
    assert not validate(tmp_path, document).valid
    document = approval_document()
    document["bindings"].append(copy.deepcopy(document["bindings"][0]))
    assert not validate(tmp_path, document).valid


def test_approval_before_reviewed_revision_or_policy_freeze_is_rejected(tmp_path):
    document = approval_document()
    document["approval"]["approved_at"] = "2026-11-01T00:00:00Z"
    result = validate(tmp_path, document)
    assert not result.valid
    assert any("predates" in problem for problem in result.problems)


def test_placeholder_and_agent_approvers_are_rejected(tmp_path):
    document = approval_document()
    document["approval"]["approved_by"] = "TBD"
    assert not validate(tmp_path, document).valid
    document = approval_document()
    document["approval"]["approved_by"] = "codex-agent"
    assert not validate(tmp_path, document).valid
    document = approval_document()
    document["approval"]["approval_reference"] = "placeholder"
    assert not validate(tmp_path, document).valid


def test_missing_approval_file_is_rejected(tmp_path):
    result = validate_owner_approval(
        approval_path=tmp_path / "missing.json",
        candidate_document=CANDIDATE,
        policy_digest=POLICY_DIGEST,
        config_lock_sha256=CONFIG_SHA,
        implementation_revision=REVISION,
        commit_timestamp="2026-12-01T00:00:00Z",
        policy_frozen_at="2026-12-01T19:03:46Z",
    )
    assert not result.valid


def test_approval_binding_ids_must_match_when_present(tmp_path):
    document = approval_document()
    document["bindings"][0]["binding_id"] = "0" * 64
    result = validate(tmp_path, document)
    assert not result.valid
    assert any("binding_id" in problem for problem in result.problems)


def make_e6_base(bindings) -> run_matrix.BaseCase:
    return run_matrix.make_base(
        case_id="E6",
        fixture_name="fixtures/compliant.plan.json",
        provenance=PROVENANCE,
        manifest=MANIFEST,
        bindings=bindings,
        memory=MEMORY,
        policy_dir=POLICY_DIR,
        exclusions_path=ROOT / "fixtures" / "EXCLUSIONS.json",
        capabilities_path=ROOT / "policy" / "capabilities.json",
        expected_revision=REVISION,
        revision_record=None,
    )


def test_e6_final_baseline_uses_derived_approved_binding_set(tmp_path):
    approval = validate(tmp_path, approval_document())
    assert approval.valid
    derived_path = tmp_path / "derived-bindings.json"
    write_json(derived_path, approval.binding_document)
    derived = load_binding_set(
        derived_path,
        policy_dir=POLICY_DIR,
        memory=MEMORY,
        manifest=MANIFEST,
        policy_digest=POLICY_DIGEST,
        policy_frozen_at=parse_rfc3339("2026-12-01T19:03:46Z"),
    )
    assert derived.set_status == "valid", derived.as_dict()
    base = make_e6_base(derived)
    specs = run_matrix.fault_specs(
        case_id="E6",
        base=base,
        output=tmp_path,
        manifest=MANIFEST,
        memory=MEMORY,
        policy_digest=POLICY_DIGEST,
        policy_frozen_at=parse_rfc3339("2026-12-01T19:03:46Z"),
        baseline_bindings_path=derived_path,
    )
    by_name = {spec.name: spec for spec in specs}
    assert by_name["missing"].bindings.decisions["INF-002"].status == "missing"
    assert by_name["inactive"].bindings.decisions["INF-002"].status == "inactive"
    assert by_name["substituted_version"].bindings.decisions["INF-002"].status == "invalid"
    for spec in specs:
        assert spec.bindings.decisions["INF-001"].status == "valid"
        assert spec.bindings.decisions["INF-003"].status == "valid"
        assert spec.bindings.set_status != "valid"


def test_e6_development_baseline_remains_unbound(tmp_path):
    candidate = load_binding_set(
        CANDIDATE_PATH,
        policy_dir=POLICY_DIR,
        memory=MEMORY,
        manifest=MANIFEST,
        policy_digest=POLICY_DIGEST,
        policy_frozen_at=parse_rfc3339("2026-12-01T19:03:46Z"),
    )
    assert candidate.set_status == "unbound"
    base = make_e6_base(candidate)
    specs = run_matrix.fault_specs(
        case_id="E6",
        base=base,
        output=tmp_path,
        manifest=MANIFEST,
        memory=MEMORY,
        policy_digest=POLICY_DIGEST,
        policy_frozen_at=parse_rfc3339("2026-12-01T19:03:46Z"),
        baseline_bindings_path=CANDIDATE_PATH,
    )
    by_name = {spec.name: spec for spec in specs}
    assert by_name["missing"].bindings.decisions["INF-002"].status == "missing"
    assert by_name["inactive"].bindings.decisions["INF-002"].status == "inactive"
    assert by_name["substituted_version"].bindings.decisions["INF-002"].status == "invalid"
