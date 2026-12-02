from __future__ import annotations

import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from adapter.binding import (
    BINDING_SCHEMA,
    BINDING_SET_SCHEMA,
    binding_id_of,
    load_binding_set,
    load_policy_manifest,
    parse_rfc3339,
    resolve_canonical_decision,
)
from adapter.primitives import load_json, policy_bundle_digest, write_json

ROOT = Path(__file__).resolve().parents[2]
POLICY_DIR = ROOT / "policy"
MANIFEST = load_policy_manifest(POLICY_DIR / "policy-manifest.json")
MEMORY = load_json(ROOT / "fixture-memory" / "project_memory.json")
POLICY_DIGEST = policy_bundle_digest(POLICY_DIR)
FROZEN_AT = parse_rfc3339("2026-12-01T19:03:46Z")


def canonical(decision: str) -> tuple[str, str]:
    resolved = resolve_canonical_decision(MEMORY, decision)
    assert resolved.resolved
    return resolved.active_version_id, MANIFEST["decisions"][decision]["entrypoint"]


def valid_binding(decision: str) -> dict:
    version, entrypoint = canonical(decision)
    return {
        "schema": BINDING_SCHEMA,
        "binding_id": binding_id_of(decision, version, entrypoint, POLICY_DIGEST),
        "decision_id": decision,
        "decision_version_id": version,
        "external_policy_entrypoint": entrypoint,
        "policy_digest": POLICY_DIGEST,
        "policy_digest_algorithm": "sha256",
        "policy_digest_scope": "bundle",
        "approval": {
            "approved_by": "review-human",
            "approved_at": "2026-12-02T00:00:00Z",
            "approval_reference": "#999",
        },
        "status": "valid",
    }


def binding_set(bindings=None, **overrides) -> dict:
    document = {
        "schema": BINDING_SET_SCHEMA,
        "phase": 0,
        "policy_digest": POLICY_DIGEST,
        "policy_digest_algorithm": "sha256",
        "policy_digest_scope": "bundle",
        "status": "valid",
        "bindings": bindings
        if bindings is not None
        else [valid_binding(decision) for decision in ("INF-001", "INF-002", "INF-003")],
    }
    document.update(overrides)
    return document


def load(tmp_path: Path, document, memory=None, policy_dir=None):
    path = tmp_path / "bindings.json"
    write_json(path, document)
    return load_binding_set(
        path,
        policy_dir=policy_dir or POLICY_DIR,
        memory=memory or MEMORY,
        manifest=MANIFEST,
        policy_digest=POLICY_DIGEST,
        policy_frozen_at=FROZEN_AT,
    )


def test_structurally_valid_synthetic_binding_set_is_valid(tmp_path):
    result = load(tmp_path, binding_set())
    assert result.set_status == "valid", result.as_dict()
    assert all(resolution.status == "valid" for resolution in result.decisions.values())


def test_real_candidate_is_unbound_and_binding_ids_are_exact(tmp_path):
    result = load_binding_set(
        ROOT / "policy" / "bindings" / "candidate.json",
        policy_dir=POLICY_DIR,
        memory=MEMORY,
        manifest=MANIFEST,
        policy_digest=POLICY_DIGEST,
        policy_frozen_at=FROZEN_AT,
    )
    assert result.set_status == "unbound"
    assert result.decisions["INF-001"].binding_id == "b0b26a3c09562bf3c134397e7221c21a33baa1f0da982814845bf36492e6b227"
    assert result.decisions["INF-002"].binding_id == "ca36abfec8b9efcb4547adac1ed8f8ad4765351298be03284ff6af5f09c5bf74"
    assert result.decisions["INF-003"].binding_id == "127e383bc78eddf19f54a153e958d261837a2caaf9c99e3966ef4aea49a84e65"
    assert all(resolution.status == "unbound" for resolution in result.decisions.values())


def test_duplicate_decision_binding_is_rejected(tmp_path):
    bindings = [valid_binding(decision) for decision in ("INF-001", "INF-002", "INF-003")]
    bindings.append(copy.deepcopy(bindings[0]))
    result = load(tmp_path, binding_set(bindings))
    assert result.decisions["INF-001"].status == "duplicate"
    assert result.set_status == "duplicate"


def test_reused_binding_id_is_rejected(tmp_path):
    bindings = [valid_binding(decision) for decision in ("INF-001", "INF-002", "INF-003")]
    bindings[1]["binding_id"] = bindings[0]["binding_id"]
    result = load(tmp_path, binding_set(bindings))
    assert result.decisions["INF-001"].status == "duplicate"
    assert result.decisions["INF-002"].status == "duplicate"


def test_stale_policy_digest_is_rejected(tmp_path):
    bindings = [valid_binding(decision) for decision in ("INF-001", "INF-002", "INF-003")]
    stale_digest = "a1" * 32
    bindings[1]["policy_digest"] = stale_digest
    bindings[1]["binding_id"] = binding_id_of(
        "INF-002", bindings[1]["decision_version_id"], bindings[1]["external_policy_entrypoint"], stale_digest
    )
    result = load(tmp_path, binding_set(bindings))
    assert result.decisions["INF-002"].status == "stale"
    assert any("stale" in reason for reason in result.decisions["INF-002"].reasons)


def test_malformed_binding_schema_is_rejected(tmp_path):
    bindings = [valid_binding(decision) for decision in ("INF-001", "INF-002", "INF-003")]
    bindings[0].pop("schema")
    result = load(tmp_path, binding_set(bindings))
    assert result.decisions["INF-001"].status == "invalid"


def test_inactive_decision_is_rejected(tmp_path):
    memory = copy.deepcopy(MEMORY)
    for row in memory["decision_index"]["decisions"]:
        if row["decision_id"] == "INF-002":
            row["lifecycle_status"] = "inactive"
    result = load(tmp_path, binding_set(), memory=memory)
    assert result.decisions["INF-002"].status == "inactive"
    assert result.set_status == "inactive"


def test_version_substitution_is_rejected(tmp_path):
    bindings = [valid_binding(decision) for decision in ("INF-001", "INF-002", "INF-003")]
    inf001_version, _ = canonical("INF-001")
    bindings[1]["decision_version_id"] = inf001_version
    bindings[1]["binding_id"] = binding_id_of(
        "INF-002", inf001_version, bindings[1]["external_policy_entrypoint"], POLICY_DIGEST
    )
    result = load(tmp_path, binding_set(bindings))
    assert result.decisions["INF-002"].status == "invalid"
    assert any("substitutes" in reason for reason in result.decisions["INF-002"].reasons)


def test_content_digest_tamper_is_rejected(tmp_path):
    memory = copy.deepcopy(MEMORY)
    version = next(
        row
        for row in memory["decision_index"]["versions"]
        if row["version_id"] == canonical("INF-002")[0]
    )
    version["statement"] = "Tampered statement."
    result = load(tmp_path, binding_set(), memory=memory)
    assert result.decisions["INF-002"].status == "invalid"
    assert any("content_digest mismatch" in reason for reason in result.decisions["INF-002"].reasons)


def test_version_identity_tamper_is_rejected(tmp_path):
    memory = copy.deepcopy(MEMORY)
    version = next(
        row
        for row in memory["decision_index"]["versions"]
        if row["version_id"] == canonical("INF-003")[0]
    )
    version["occurrence_source_identity"] = ["tampered", "INF-003"]
    result = load(tmp_path, binding_set(), memory=memory)
    assert result.decisions["INF-003"].status == "invalid"
    assert any("identity mismatch" in reason for reason in result.decisions["INF-003"].reasons)


def test_binding_id_substitution_is_rejected(tmp_path):
    bindings = [valid_binding(decision) for decision in ("INF-001", "INF-002", "INF-003")]
    bindings[2]["binding_id"] = "b" * 64
    result = load(tmp_path, binding_set(bindings))
    assert result.decisions["INF-003"].status == "invalid"
    assert any("binding_id" in reason for reason in result.decisions["INF-003"].reasons)


def test_entrypoint_substitution_is_rejected(tmp_path):
    bindings = [valid_binding(decision) for decision in ("INF-001", "INF-002", "INF-003")]
    bindings[0]["external_policy_entrypoint"] = "inf_e1/database_ingress/decision"
    bindings[0]["binding_id"] = binding_id_of(
        "INF-001",
        bindings[0]["decision_version_id"],
        bindings[0]["external_policy_entrypoint"],
        POLICY_DIGEST,
    )
    result = load(tmp_path, binding_set(bindings))
    assert result.decisions["INF-001"].status == "invalid"
    assert any("entrypoint" in reason for reason in result.decisions["INF-001"].reasons)


def test_wrapper_document_substitution_is_rejected(tmp_path):
    policy_dir = tmp_path / "policy"
    policy_dir.mkdir()
    for source in POLICY_DIR.glob("*.rego"):
        (policy_dir / source.name).write_text(source.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
    (policy_dir / "admin_ingress.rego").write_text(
        "package inf_e1.admin_ingress\n\nimport rego.v1\n\ndecision := data.inf_e1.database_decision\n",
        encoding="utf-8",
        newline="\n",
    )
    result = load(tmp_path, binding_set(), policy_dir=policy_dir)
    assert result.decisions["INF-001"].status == "invalid"
    assert any("does not bind decision" in reason for reason in result.decisions["INF-001"].reasons)


def test_placeholder_approval_is_rejected(tmp_path):
    bindings = [valid_binding(decision) for decision in ("INF-001", "INF-002", "INF-003")]
    bindings[0]["approval"]["approved_by"] = "TBD"
    result = load(tmp_path, binding_set(bindings))
    assert result.decisions["INF-001"].status == "invalid"


def test_agent_approval_is_rejected(tmp_path):
    bindings = [valid_binding(decision) for decision in ("INF-001", "INF-002", "INF-003")]
    bindings[0]["approval"]["approved_by"] = "codex-agent"
    result = load(tmp_path, binding_set(bindings))
    assert result.decisions["INF-001"].status == "invalid"


def test_approval_before_policy_freeze_is_rejected(tmp_path):
    bindings = [valid_binding(decision) for decision in ("INF-001", "INF-002", "INF-003")]
    bindings[0]["approval"]["approved_at"] = "2026-11-01T00:00:00Z"
    result = load(tmp_path, binding_set(bindings))
    assert result.decisions["INF-001"].status == "invalid"
    assert any("predates" in reason for reason in result.decisions["INF-001"].reasons)


def test_missing_binding_is_rejected(tmp_path):
    bindings = [valid_binding(decision) for decision in ("INF-001", "INF-002")]
    result = load(tmp_path, binding_set(bindings))
    assert result.decisions["INF-003"].status == "missing"
    assert result.set_status == "missing"


def test_unbound_set_status_blocks_valid_individual_bindings(tmp_path):
    result = load(tmp_path, binding_set(status="unbound"))
    assert result.set_status == "unbound"
    assert all(resolution.status == "unbound" for resolution in result.decisions.values())


def test_unknown_decision_binding_invalidates_the_set(tmp_path):
    bindings = [valid_binding(decision) for decision in ("INF-001", "INF-002", "INF-003")]
    extra = valid_binding("INF-001")
    extra["decision_id"] = "INF-999"
    bindings.append(extra)
    result = load(tmp_path, binding_set(bindings))
    assert result.set_status == "invalid"
    assert all(resolution.status == "invalid" for resolution in result.decisions.values())
