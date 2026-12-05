"""Tests for the OA-MVP publication-only profile contract (MnemeHQ/mneme#862).

All data is synthetic. Negative cases are small named mutations of the valid
fixture; no real project analysis and no Batch 01 content.
"""

from __future__ import annotations

import copy
import json
import os
import shutil
import subprocess
import sys
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator

from mneme.open_architecture import publication
from mneme.open_architecture.publication import (
    MANIFEST_SCHEMA_FILE,
    PROFILE_SCHEMA_FILE,
    PublicationContractError,
    assert_publishable,
    canonical_json,
    check_publishable,
    check_successor,
    directory_source_reader,
    load_json_file,
    load_json_strict,
    load_schema,
    manifest_digest,
    pinned_github_url,
    profile_digest,
    sha256_digest,
    span_sha256,
    validate_manifest,
    validate_profile,
    verify_anchor,
)

FIXTURES = Path(__file__).parent / "fixtures" / "publication"
VALID_DIR = FIXTURES / "valid"
SOURCE_ROOT = FIXTURES / "source"
SHA = "0a5f1c7e" * 5
REPO = "example/synthetic-architecture"
BLOB_REL = Path("example") / "synthetic-architecture" / SHA / "docs" / "adr" / "0001-example.md"

GOLDEN_PROFILE_DIGEST = "sha256:0f0d810bcca82c4c5819228783fcf5825f43903290736746dc8035807b44135c"
GOLDEN_SNAPSHOT_DIGEST = "sha256:26d5f29d51e25239d3f72d7c6014e617993a23b89253f3bd246981455a864b45"


# ── Helpers ─────────────────────────────────────────────────────────────────


def _profile() -> dict[str, Any]:
    return load_json_file(VALID_DIR / "profile.json")


def _manifest() -> dict[str, Any]:
    return load_json_file(VALID_DIR / "manifest.json")


def _reader() -> Callable[[str, str, str], bytes]:
    return directory_source_reader(SOURCE_ROOT)


def _seal(profile: dict[str, Any], manifest: dict[str, Any]) -> dict[str, Any]:
    """Re-seal manifest digests so only the intended mutation is wrong."""
    manifest = copy.deepcopy(manifest)
    digest = profile_digest(profile)
    manifest["profile_sha256"] = digest
    if isinstance(manifest.get("approval"), dict):
        manifest["approval"]["approved_profile_sha256"] = digest
    manifest["snapshot_digest"] = manifest_digest(manifest)
    return manifest


def _write_bundle(
    tmp_path: Path, profile: Any, manifest: Any, *, seal: bool = True, name: str = "bundle"
) -> Path:
    bundle = tmp_path / name
    bundle.mkdir()
    if seal and isinstance(profile, dict) and isinstance(manifest, dict):
        manifest = _seal(profile, manifest)
    (bundle / "profile.json").write_text(json.dumps(profile, indent=2), encoding="utf-8")
    (bundle / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return bundle


def _gate(bundle: Path, reader: Any = "default", allow_synthetic: bool = True) -> list[str]:
    return check_publishable(
        bundle,
        source_reader=_reader() if reader == "default" else reader,
        allow_synthetic=allow_synthetic,
    )


def _profile_reasons(profile: Any) -> tuple[str, ...]:
    with pytest.raises(PublicationContractError) as exc:
        validate_profile(profile)
    return exc.value.reasons


def _manifest_reasons(manifest: Any, profile: Any) -> tuple[str, ...]:
    with pytest.raises(PublicationContractError) as exc:
        validate_manifest(manifest, profile)
    return exc.value.reasons


# ── Valid fixture ───────────────────────────────────────────────────────────


class TestValidFixture:
    def test_schemas_are_valid_draft_2020_12(self):
        Draft202012Validator.check_schema(load_schema(PROFILE_SCHEMA_FILE))
        Draft202012Validator.check_schema(load_schema(MANIFEST_SCHEMA_FILE))

    def test_valid_profile_and_manifest_pass(self):
        profile = _profile()
        validate_profile(profile)
        validate_manifest(_manifest(), profile)

    def test_valid_bundle_passes_gate_with_synthetic_allowed(self):
        assert _gate(VALID_DIR) == []
        assert_publishable(VALID_DIR, source_reader=_reader(), allow_synthetic=True)

    def test_valid_fixture_fails_real_gate_because_synthetic(self):
        assert check_publishable(VALID_DIR, source_reader=_reader()) == ["synthetic_bundle"]
        with pytest.raises(PublicationContractError) as exc:
            assert_publishable(VALID_DIR, source_reader=_reader())
        assert exc.value.reasons == ("synthetic_bundle",)

    def test_fixture_shape_matches_plan(self):
        profile = _profile()
        interpretations = [d["interpretation"] for d in profile["decisions"]]
        assert interpretations == ["documented", "inferred"]
        assert profile["decisions"][0]["rationale"] and profile["decisions"][0]["scope"] is None
        assert profile["decisions"][1]["lifecycle"] is None
        assert len(profile["components"]) == 2
        assert len(profile["relationships"]) == 1
        assert [c["status"] for c in profile["controls"]] == ["observed"]
        assert len(profile["evidence"]) == 3
        assert _manifest()["synthetic"] is True

    def test_independent_validation_must_be_deferred(self):
        for value in ("passed", "validated", "waived", None):
            profile = _profile()
            profile["independent_validation"] = value
            assert "profile_schema_invalid" in _profile_reasons(profile)


# ── Anchor gate ─────────────────────────────────────────────────────────────


class TestAnchorGate:
    def _copy_source(self, tmp_path: Path) -> Path:
        root = tmp_path / "source"
        shutil.copytree(SOURCE_ROOT, root)
        return root

    def test_one_byte_blob_mutation_is_hash_mismatch(self, tmp_path):
        root = self._copy_source(tmp_path)
        blob = root / BLOB_REL
        data = bytearray(blob.read_bytes())
        data[2] = ord("X") if data[2] != ord("X") else ord("Y")
        blob.write_bytes(bytes(data))
        reasons = _gate(VALID_DIR, reader=directory_source_reader(root))
        assert reasons == ["anchor_hash_mismatch"]

    def test_edited_content_sha256_is_hash_mismatch_at_gate_level(self, tmp_path):
        profile = _profile()
        profile["evidence"][1]["content_sha256"] = "sha256:" + "0" * 64
        bundle = _write_bundle(tmp_path, profile, _manifest())
        assert _gate(bundle) == ["anchor_hash_mismatch"]

    def test_end_line_beyond_blob_is_out_of_range(self, tmp_path):
        profile = _profile()
        profile["evidence"][2]["end_line"] = 999
        bundle = _write_bundle(tmp_path, profile, _manifest())
        assert _gate(bundle) == ["anchor_span_out_of_range"]

    def test_missing_blob_is_unreadable(self, tmp_path):
        root = self._copy_source(tmp_path)
        (root / BLOB_REL).unlink()
        assert _gate(VALID_DIR, reader=directory_source_reader(root)) == [
            "anchor_source_unreadable"
        ]

    @pytest.mark.parametrize("exc", [OSError("io"), LookupError("nope"), ValueError("bug")])
    def test_reader_that_raises_is_unreadable(self, exc):
        def reader(repository, commit_sha, path):
            raise exc

        assert _gate(VALID_DIR, reader=reader) == ["anchor_source_unreadable"]

    def test_reader_returning_non_bytes_is_unreadable(self):
        assert _gate(VALID_DIR, reader=lambda r, c, p: "text") == ["anchor_source_unreadable"]

    def test_none_reader_is_verification_unavailable(self):
        assert _gate(VALID_DIR, reader=None) == ["anchor_verification_unavailable"]

    def test_missing_source_reader_argument_is_type_error(self):
        with pytest.raises(TypeError):
            check_publishable(VALID_DIR)  # type: ignore[call-arg]
        with pytest.raises(TypeError):
            assert_publishable(VALID_DIR)  # type: ignore[call-arg]

    def test_directory_reader_refuses_path_outside_root(self, tmp_path):
        root = tmp_path / "root"
        root.mkdir()
        (tmp_path / "outside.md").write_bytes(b"secret\n")
        reader = directory_source_reader(root)
        with pytest.raises(PublicationContractError) as exc:
            reader(REPO, SHA, "../../../../outside.md")
        assert exc.value.reasons == ("anchor_source_outside_root",)

    def test_directory_reader_rejects_bad_locator(self):
        reader = _reader()
        for args in ((f"{REPO}/x", SHA, "a"), ("example/..", SHA, "a"), (REPO, "abc", "a")):
            with pytest.raises(PublicationContractError) as exc:
                reader(*args)
            assert exc.value.reasons == ("anchor_source_unreadable",)

    def test_directory_reader_missing_file(self):
        with pytest.raises(PublicationContractError) as exc:
            _reader()(REPO, SHA, "docs/missing.md")
        assert exc.value.reasons == ("anchor_source_unreadable",)


# ── Deterministic serialisation ─────────────────────────────────────────────


class TestDeterministicSerialisation:
    def test_canonical_json_ignores_key_order(self):
        a = {"b": 1, "a": {"y": [1, 2], "x": "é"}}
        b = {"a": {"x": "é", "y": [1, 2]}, "b": 1}
        assert canonical_json(a) == canonical_json(b) == canonical_json(copy.deepcopy(a))
        assert canonical_json(a) == b'{"a":{"x":"\\u00e9","y":[1,2]},"b":1}'

    def test_canonical_json_rejects_nan(self):
        with pytest.raises(ValueError):
            canonical_json({"x": float("nan")})

    def test_sha256_digest_format(self):
        assert sha256_digest(b"") == (
            "sha256:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        )

    def test_golden_digests(self):
        profile, manifest = _profile(), _manifest()
        assert profile_digest(profile) == GOLDEN_PROFILE_DIGEST
        assert manifest["profile_sha256"] == GOLDEN_PROFILE_DIGEST
        assert manifest_digest(manifest) == GOLDEN_SNAPSHOT_DIGEST
        assert manifest["snapshot_digest"] == GOLDEN_SNAPSHOT_DIGEST
        assert profile_digest(_profile()) == profile_digest(profile)

    def test_snapshot_digest_excludes_its_own_field(self):
        manifest = _manifest()
        manifest["snapshot_digest"] = "sha256:" + "f" * 64
        assert manifest_digest(manifest) == GOLDEN_SNAPSHOT_DIGEST


# ── Tampering ───────────────────────────────────────────────────────────────


class TestTampering:
    def test_statement_change_breaks_profile_digest(self):
        profile = _profile()
        profile["decisions"][0]["statement"] += "!"
        assert "profile_digest_mismatch" in _manifest_reasons(_manifest(), profile)

    def test_approval_change_breaks_snapshot_digest(self):
        manifest = _manifest()
        manifest["approval"]["approved_by"] = "someone-else"
        reasons = _manifest_reasons(manifest, _profile())
        assert reasons == ("snapshot_digest_mismatch",)

    def test_approved_profile_digest_must_equal_profile_digest(self):
        manifest = _manifest()
        manifest["approval"]["approved_profile_sha256"] = "sha256:" + "1" * 64
        manifest["snapshot_digest"] = manifest_digest(manifest)
        assert _manifest_reasons(manifest, _profile()) == ("approval_digest_mismatch",)


# ── Malformed hashes and SHAs ───────────────────────────────────────────────


BAD_DIGESTS = [
    "0" * 64,
    "sha256:" + "0" * 63,
    "sha256:" + "0" * 65,
    "sha256:" + "A" * 64,
    "SHA256:" + "0" * 64,
    "sha256:" + "0" * 64 + "\n",
]


class TestMalformedHashes:
    @pytest.mark.parametrize("bad", BAD_DIGESTS)
    def test_bad_content_sha256(self, bad):
        profile = _profile()
        profile["evidence"][0]["content_sha256"] = bad
        assert "profile_schema_invalid" in _profile_reasons(profile)

    @pytest.mark.parametrize("bad", BAD_DIGESTS)
    def test_bad_profile_sha256(self, bad):
        manifest = _manifest()
        manifest["profile_sha256"] = bad
        assert "manifest_schema_invalid" in _manifest_reasons(manifest, _profile())

    @pytest.mark.parametrize("bad", BAD_DIGESTS)
    def test_bad_parent_snapshot_digest(self, bad):
        manifest = _manifest()
        manifest["profile_version"] = 2
        manifest["snapshot_id"] = "synthetic-example@v2"
        manifest["parent_snapshot_digest"] = bad
        assert "manifest_schema_invalid" in _manifest_reasons(manifest, _profile())

    @pytest.mark.parametrize(
        "bad", ["0" * 39, "0" * 41, "g" * 40, "A" * 40, SHA + "\n"]
    )
    def test_bad_commit_sha(self, bad):
        profile = _profile()
        profile["source_revisions"][0]["commit_sha"] = bad
        assert "profile_schema_invalid" in _profile_reasons(profile)
        profile = _profile()
        profile["evidence"][0]["commit_sha"] = bad
        assert "profile_schema_invalid" in _profile_reasons(profile)


# ── Duplicates ──────────────────────────────────────────────────────────────


class TestDuplicates:
    def test_duplicate_decision_id(self):
        profile = _profile()
        profile["decisions"][1]["id"] = profile["decisions"][0]["id"]
        assert "duplicate_id" in _profile_reasons(profile)

    def test_duplicate_component_id(self):
        profile = _profile()
        profile["components"][1]["id"] = "cmp-web-layer"
        profile["relationships"] = []
        assert "duplicate_id" in _profile_reasons(profile)

    def test_duplicate_control_id(self):
        profile = _profile()
        profile["controls"].append(copy.deepcopy(profile["controls"][0]))
        assert "duplicate_id" in _profile_reasons(profile)

    def test_duplicate_evidence_id(self):
        profile = _profile()
        profile["evidence"].append(copy.deepcopy(profile["evidence"][0]))
        assert "duplicate_evidence_id" in _profile_reasons(profile)

    def test_duplicate_source_revision(self):
        profile = _profile()
        profile["source_revisions"].append(copy.deepcopy(profile["source_revisions"][0]))
        assert "duplicate_source_revision" in _profile_reasons(profile)

    def test_duplicate_relationship_triple(self):
        profile = _profile()
        profile["relationships"].append(copy.deepcopy(profile["relationships"][0]))
        assert "duplicate_relationship" in _profile_reasons(profile)

    def test_duplicate_json_key_rejected_by_strict_loader(self, tmp_path):
        with pytest.raises(PublicationContractError) as exc:
            load_json_strict(b'{"a": 1, "a": 2}')
        assert exc.value.reasons == ("json_duplicate_key",)
        bundle = tmp_path / "bundle"
        shutil.copytree(VALID_DIR, bundle)
        raw = (bundle / "profile.json").read_text(encoding="utf-8")
        raw = raw.replace('"summary":', '"summary": "dup",\n  "summary":', 1)
        (bundle / "profile.json").write_text(raw, encoding="utf-8")
        reasons = _gate(bundle)
        assert "profile_unparseable" in reasons and "json_duplicate_key" in reasons

    @pytest.mark.parametrize(
        "raw,code",
        [
            (b'{"a": NaN}', "json_non_finite_number"),
            (b'{"a": Infinity}', "json_non_finite_number"),
            (b'{"a": 1.0}', "json_float_not_allowed"),
            (b'{"a": "\xff"}', "json_not_utf8"),
            (b"\xef\xbb\xbf{}", "json_invalid"),
            (b"{", "json_invalid"),
        ],
    )
    def test_strict_loader_rejects(self, raw, code):
        with pytest.raises(PublicationContractError) as exc:
            load_json_strict(raw)
        assert exc.value.reasons == (code,)

    @pytest.mark.parametrize("collection", ["decisions", "components", "relationships", "controls"])
    def test_duplicate_evidence_ids_within_one_entry(self, collection):
        profile = _profile()
        entry = profile[collection][0]
        entry["evidence_ids"] = entry["evidence_ids"] * 2
        assert "profile_schema_invalid" in _profile_reasons(profile)


# ── Dangling and orphan references ──────────────────────────────────────────


class TestReferences:
    @pytest.mark.parametrize("collection", ["decisions", "components", "relationships", "controls"])
    def test_dangling_evidence_id(self, collection):
        profile = _profile()
        profile[collection][0]["evidence_ids"].append("ev-does-not-exist")
        assert "dangling_evidence_ref" in _profile_reasons(profile)

    def test_orphan_evidence(self):
        profile = _profile()
        orphan = copy.deepcopy(profile["evidence"][0])
        orphan["id"] = "ev-orphan"
        profile["evidence"].append(orphan)
        assert _profile_reasons(profile) == ("orphan_evidence",)

    def test_evidence_revision_not_in_source_revisions(self):
        profile = _profile()
        profile["evidence"][0]["repository"] = "example/other-repo"
        assert "evidence_revision_not_pinned" in _profile_reasons(profile)


# ── Optional sourced structure ──────────────────────────────────────────────


class TestSourcedStructure:
    @pytest.mark.parametrize("end", ["from", "to"])
    def test_relationship_unknown_component(self, end):
        profile = _profile()
        profile["relationships"][0][end] = "cmp-unknown"
        assert "unknown_relationship_component" in _profile_reasons(profile)

    def test_self_edge(self):
        profile = _profile()
        profile["relationships"][0]["to"] = "cmp-web-layer"
        assert "self_relationship" in _profile_reasons(profile)

    @pytest.mark.parametrize("collection", ["components", "relationships", "controls"])
    def test_empty_or_missing_evidence_ids(self, collection):
        profile = _profile()
        profile[collection][0]["evidence_ids"] = []
        assert "profile_schema_invalid" in _profile_reasons(profile)
        profile = _profile()
        del profile[collection][0]["evidence_ids"]
        assert "profile_schema_invalid" in _profile_reasons(profile)

    @pytest.mark.parametrize("status", ["enforced", "verified", "protected"])
    def test_control_status_enum(self, status):
        profile = _profile()
        profile["controls"][0]["status"] = status
        assert "profile_schema_invalid" in _profile_reasons(profile)

    def test_component_unknown_key(self):
        profile = _profile()
        profile["components"][0]["type"] = "service"
        assert "profile_schema_invalid" in _profile_reasons(profile)

    def test_relationship_kind_is_label_pattern(self):
        profile = _profile()
        profile["relationships"][0]["kind"] = "Calls Into"
        assert "profile_schema_invalid" in _profile_reasons(profile)


# ── Explicit unknowns ───────────────────────────────────────────────────────


class TestExplicitUnknowns:
    @pytest.mark.parametrize("key", ["rationale", "scope", "lifecycle"])
    def test_nullable_decision_fields(self, key):
        profile = _profile()
        del profile["decisions"][0][key]
        assert "profile_schema_invalid" in _profile_reasons(profile)
        profile = _profile()
        profile["decisions"][0][key] = None
        validate_profile(profile)
        profile = _profile()
        profile["decisions"][0][key] = ""
        assert "profile_schema_invalid" in _profile_reasons(profile)

    @pytest.mark.parametrize("key", ["components", "relationships", "controls"])
    def test_required_possibly_empty_arrays(self, key):
        profile = _profile()
        del profile[key]
        assert "profile_schema_invalid" in _profile_reasons(profile)

    def test_empty_arrays_pass(self):
        profile = _profile()
        profile["components"] = []
        profile["relationships"] = []
        profile["controls"] = []
        profile["evidence"] = [e for e in profile["evidence"] if e["id"] != "ev-adr-lint-rule"]
        validate_profile(profile)

    def test_license_key_required_but_null_schema_valid_and_gate_fails(self, tmp_path):
        profile = _profile()
        del profile["source_revisions"][0]["license"]
        assert "profile_schema_invalid" in _profile_reasons(profile)

        profile = _profile()
        manifest = _manifest()
        profile["source_revisions"][0]["license"] = None
        manifest["approved_public_source_refs"][0]["license"] = None
        validate_profile(profile)
        validate_manifest(_seal(profile, manifest), profile)
        assert _gate(_write_bundle(tmp_path, profile, manifest)) == ["license_basis_missing"]


# ── Invalid spans, paths and revisions ──────────────────────────────────────


class TestSpansAndPaths:
    def test_start_line_zero(self):
        profile = _profile()
        profile["evidence"][0]["start_line"] = 0
        assert "profile_schema_invalid" in _profile_reasons(profile)

    def test_end_before_start(self):
        profile = _profile()
        profile["evidence"][0]["start_line"] = 5
        profile["evidence"][0]["end_line"] = 4
        assert _profile_reasons(profile) == ("invalid_line_span",)

    def test_boolean_line_rejected(self):
        profile = _profile()
        profile["evidence"][0]["start_line"] = True
        assert "profile_schema_invalid" in _profile_reasons(profile)

    @pytest.mark.parametrize(
        "path",
        ["../etc/passwd", "docs/../x.md", "/abs.md", "docs\\adr.md", "docs//adr.md",
         "docs/adr.md/", "docs/\x01.md", "./docs/a.md", "docs/a.md\n", ""],
    )
    def test_bad_paths(self, path):
        profile = _profile()
        profile["evidence"][0]["path"] = path
        assert "profile_schema_invalid" in _profile_reasons(profile)

    def test_allowed_unusual_path_characters(self):
        profile = _profile()
        profile["evidence"][0]["path"] = "docs/my adr #1?ü.md"
        validate_profile(profile)

    def test_evidence_commit_differs_from_pinned_revision(self):
        profile = _profile()
        profile["evidence"][0]["commit_sha"] = "1b2c3d4e" * 5
        assert "evidence_revision_not_pinned" in _profile_reasons(profile)


# ── Anchor semantics ────────────────────────────────────────────────────────


class TestAnchorSemantics:
    def test_lf_crlf_and_no_trailing_newline(self):
        lf = b"a\nb\nc\n"
        crlf = b"a\r\nb\r\nc\r\n"
        bare = b"a\nb\nc"
        assert span_sha256(lf, 2, 3) == sha256_digest(b"b\nc\n")
        assert span_sha256(crlf, 2, 3) == sha256_digest(b"b\r\nc\r\n")
        assert span_sha256(bare, 3, 3) == sha256_digest(b"c")
        assert span_sha256(bare, 1, 3) == sha256_digest(bare)
        # A lone CR is not a line delimiter.
        assert span_sha256(b"a\rb\nc", 1, 1) == sha256_digest(b"a\rb\n")

    @pytest.mark.parametrize("start,end", [(0, 1), (2, 1), (1, 4), (4, 4)])
    def test_out_of_range(self, start, end):
        with pytest.raises(PublicationContractError) as exc:
            span_sha256(b"a\nb\nc\n", start, end)
        assert exc.value.reasons == ("anchor_span_out_of_range",)

    def test_empty_blob_has_no_lines(self):
        with pytest.raises(PublicationContractError):
            span_sha256(b"", 1, 1)

    def test_verify_anchor_on_committed_blob_and_after_mutation(self):
        raw = (SOURCE_ROOT / BLOB_REL).read_bytes()
        for ev in _profile()["evidence"]:
            verify_anchor(ev, raw)
        mutated = raw.replace(b"web layer calls", b"web layer Calls", 1)
        with pytest.raises(PublicationContractError) as exc:
            verify_anchor(_profile()["evidence"][1], mutated)
        assert exc.value.reasons == ("anchor_hash_mismatch",)

    def test_committed_blob_is_lf_only(self):
        assert b"\r" not in (SOURCE_ROOT / BLOB_REL).read_bytes()

    def test_pinned_github_url(self):
        ev = _profile()["evidence"][1]
        assert pinned_github_url(ev) == (
            f"https://github.com/{REPO}/blob/{SHA}/docs/adr/0001-example.md#L12-L12"
        )

    def test_pinned_url_percent_encoding(self):
        ev = dict(_profile()["evidence"][0], path="docs/my adr #1?.md", start_line=1, end_line=2)
        assert pinned_github_url(ev) == (
            f"https://github.com/{REPO}/blob/{SHA}/docs/my%20adr%20%231%3F.md#L1-L2"
        )

    def test_pinned_url_non_ascii_and_percent(self):
        ev = dict(_profile()["evidence"][0], path="docs/décision 100%.md", start_line=3, end_line=3)
        url = pinned_github_url(ev)
        assert url == f"https://github.com/{REPO}/blob/{SHA}/docs/d%C3%A9cision%20100%25.md#L3-L3"
        assert pinned_github_url(ev) == url

    def test_pinned_url_rejects_bad_anchor(self):
        ev = dict(_profile()["evidence"][0], path="../x.md")
        with pytest.raises(PublicationContractError):
            pinned_github_url(ev)


# ── Statuses and consent ────────────────────────────────────────────────────


class TestStatuses:
    def test_unknown_interpretation(self):
        profile = _profile()
        profile["decisions"][0]["interpretation"] = "verified"
        assert "profile_schema_invalid" in _profile_reasons(profile)

    @pytest.mark.parametrize("status", ["protected", "validated", "endorsed"])
    def test_unknown_review_status(self, status):
        profile = _profile()
        profile["decisions"][0]["review_status"] = status
        assert "profile_schema_invalid" in _profile_reasons(profile)

    @pytest.mark.parametrize("status", ["maintainer_confirmed", "maintainer_corrected"])
    def test_maintainer_status_requires_consent(self, status):
        profile = _profile()
        profile["decisions"][0]["review_status"] = status
        reasons = _profile_reasons(profile)
        assert {"profile_schema_invalid", "maintainer_consent_mismatch"} <= set(reasons)
        profile["decisions"][0]["maintainer_consent_ref"] = "synthetic-consent-dec-v1"
        validate_profile(profile)

    @pytest.mark.parametrize("status", ["unreviewed", "mneme_reviewed", "disputed"])
    def test_consent_forbidden_without_maintainer_status(self, status):
        profile = _profile()
        profile["decisions"][0]["review_status"] = status
        profile["decisions"][0]["maintainer_consent_ref"] = "synthetic-consent-dec-v1"
        reasons = _profile_reasons(profile)
        assert {"profile_schema_invalid", "maintainer_consent_mismatch"} <= set(reasons)


# ── Gate: approval, licence, holdout, private sources ───────────────────────


class TestGatePolicy:
    def test_absent_approval_block(self, tmp_path):
        manifest = _manifest()
        del manifest["approval"]
        reasons = _gate(_write_bundle(tmp_path, _profile(), manifest))
        assert "approval_missing" in reasons

    @pytest.mark.parametrize("field", ["approval_ref", "approved_by", "approval_date"])
    def test_empty_approval_field(self, tmp_path, field):
        manifest = _manifest()
        manifest["approval"][field] = ""
        reasons = _gate(_write_bundle(tmp_path, _profile(), manifest))
        assert "approval_missing" in reasons

    @pytest.mark.parametrize(
        "where,field",
        [
            ("source_revisions", "license"),
            ("source_revisions", "license_ref"),
            ("approved_public_source_refs", "license"),
            ("approved_public_source_refs", "license_ref"),
        ],
    )
    def test_null_licence_basis_fails_gate(self, tmp_path, where, field):
        profile, manifest = _profile(), _manifest()
        doc = profile if where == "source_revisions" else manifest
        doc[where][0][field] = None
        reasons = _gate(_write_bundle(tmp_path, profile, manifest))
        assert "license_basis_missing" in reasons

    def test_cohort_declaration_missing_or_altered(self, tmp_path):
        manifest = _manifest()
        del manifest["cohort_declaration"]
        assert "active_holdout_risk" in _gate(_write_bundle(tmp_path, _profile(), manifest, name="a"))
        manifest = _manifest()
        manifest["cohort_declaration"] = "blind_efficacy_cohort"
        assert "active_holdout_risk" in _gate(_write_bundle(tmp_path, _profile(), manifest, name="b"))

    def test_source_repository_not_approved(self, tmp_path):
        manifest = _manifest()
        manifest["approved_public_source_refs"][0]["repository"] = "example/another"
        reasons = _gate(_write_bundle(tmp_path, _profile(), manifest))
        assert "private_source" in reasons
        assert "source_revision_not_approved" in reasons

    def test_non_github_upstream(self, tmp_path):
        profile = _profile()
        profile["upstream_url"] = "https://gitlab.com/example/synthetic-architecture"
        reasons = _gate(_write_bundle(tmp_path, profile, _manifest()))
        assert "private_source" in reasons

    def test_upstream_not_in_approved_refs(self, tmp_path):
        profile = _profile()
        profile["upstream_url"] = "https://github.com/example/unapproved"
        assert "private_source" in _gate(_write_bundle(tmp_path, profile, _manifest()))


# ── Forbidden and unknown fields ────────────────────────────────────────────


class TestForbiddenFields:
    @pytest.mark.parametrize(
        "key", ["coverage_percent", "protected", "enforced", "protected_label", "enforced_by"]
    )
    def test_top_level_unknown_keys(self, tmp_path, key):
        profile = _profile()
        profile[key] = 100 if key == "coverage_percent" else True
        assert "profile_schema_invalid" in _profile_reasons(profile)
        reasons = _gate(_write_bundle(tmp_path, profile, _manifest()))
        assert {"profile_schema_invalid", "denylisted_key"} <= set(reasons)

    @pytest.mark.parametrize(
        "key",
        ["gold", "adjudication", "reference_decision_id", "holdout", "token", "api_key",
         "secret", "private", "expected_governing_decision_ids", "scenarios", "password"],
    )
    def test_nested_denylisted_keys(self, tmp_path, key):
        profile = _profile()
        profile["decisions"][0][key] = "x"
        reasons = _gate(_write_bundle(tmp_path, profile, _manifest()))
        assert "denylisted_key" in reasons
        assert "profile_schema_invalid" in reasons

    def test_denylisted_key_in_manifest(self, tmp_path):
        manifest = _manifest()
        manifest["license_attribution"]["private_note"] = "x"
        assert "denylisted_key" in _gate(_write_bundle(tmp_path, _profile(), manifest))

    @pytest.mark.parametrize("prefix", ["ref-", "cand-", "ddec-"])
    def test_banned_id_prefixes(self, prefix):
        profile = _profile()
        profile["decisions"][0]["id"] = f"{prefix}example"
        assert {"banned_id_prefix", "profile_schema_invalid"} <= set(_profile_reasons(profile))
        profile = _profile()
        profile["decisions"][0]["evidence_ids"] = [f"{prefix}x"]
        assert "banned_id_prefix" in _profile_reasons(profile)


# ── Unsafe data ─────────────────────────────────────────────────────────────


UNSAFE = ["bad\x00char", "bell\x07", "esc\x1b[0m", "\x7f", "-----BEGIN RSA", "ghp_abc", "AKIAXYZ",
          "<script>alert(1)</script>", "<SCRIPT src=x>"]


class TestUnsafeData:
    @pytest.mark.parametrize("value", UNSAFE)
    @pytest.mark.parametrize(
        "locate",
        [
            lambda p: (p, "summary"),
            lambda p: (p["decisions"][0], "statement"),
            lambda p: (p["components"][0], "description"),
            lambda p: (p["controls"][0], "description"),
            lambda p: (p["limitations"], 0),
        ],
        ids=["summary", "decision", "component", "control", "limitation"],
    )
    def test_unsafe_strings_fail_gate(self, tmp_path, value, locate):
        profile = _profile()
        container, key = locate(profile)
        container[key] = value
        assert "unsafe_string_content" in _gate(_write_bundle(tmp_path, profile, _manifest()))

    def test_unsafe_relationship_string(self, tmp_path):
        profile = _profile()
        profile["relationships"][0]["kind"] = "calls<script"
        assert "unsafe_string_content" in _gate(_write_bundle(tmp_path, profile, _manifest()))

    def test_newline_and_tab_allowed(self, tmp_path):
        profile = _profile()
        profile["summary"] = "line one\n\tline two"
        assert _gate(_write_bundle(tmp_path, profile, _manifest())) == []


# ── Bundle allowlist ────────────────────────────────────────────────────────


class TestBundleAllowlist:
    @pytest.mark.parametrize("extra", ["notes.json", "gold.jsonl"])
    def test_extra_file(self, tmp_path, extra):
        bundle = tmp_path / "bundle"
        shutil.copytree(VALID_DIR, bundle)
        (bundle / extra).write_text("{}", encoding="utf-8")
        assert "bundle_file_set_invalid" in _gate(bundle)

    def test_extra_subdirectory(self, tmp_path):
        bundle = tmp_path / "bundle"
        shutil.copytree(VALID_DIR, bundle)
        (bundle / "source").mkdir()
        assert "bundle_file_set_invalid" in _gate(bundle)

    def test_missing_manifest(self, tmp_path):
        bundle = tmp_path / "bundle"
        shutil.copytree(VALID_DIR, bundle)
        (bundle / "manifest.json").unlink()
        reasons = _gate(bundle)
        assert {"bundle_file_set_invalid", "manifest_unparseable"} <= set(reasons)

    def test_missing_bundle_dir(self, tmp_path):
        assert "bundle_file_set_invalid" in _gate(tmp_path / "nope")


# ── Version chain ───────────────────────────────────────────────────────────


def _successor(prev: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    new = copy.deepcopy(prev)
    new["profile_version"] = prev["profile_version"] + 1
    new["snapshot_id"] = f"{prev['profile_slug']}@v{new['profile_version']}"
    new["parent_snapshot_digest"] = prev["snapshot_digest"]
    return _seal(profile, new)


class TestVersionChain:
    def test_version_one_requires_null_parent(self):
        manifest = _manifest()
        manifest["parent_snapshot_digest"] = "sha256:" + "a" * 64
        manifest["snapshot_digest"] = manifest_digest(manifest)
        reasons = _manifest_reasons(manifest, _profile())
        assert {"parent_digest_rule_violation", "manifest_schema_invalid"} <= set(reasons)

    def test_version_two_requires_parent(self):
        profile = _profile()
        manifest = _successor(_manifest(), profile)
        manifest["parent_snapshot_digest"] = None
        manifest["snapshot_digest"] = manifest_digest(manifest)
        assert "parent_digest_rule_violation" in _manifest_reasons(manifest, profile)

    def test_valid_successor(self):
        prev = _manifest()
        profile = _profile()
        profile["decisions"][0]["statement"] += " (corrected)"
        new = _successor(prev, profile)
        validate_manifest(new, profile)
        check_successor(prev, new)
        assert new["parent_snapshot_digest"] == prev["snapshot_digest"]

    def test_successor_slug_change(self):
        prev = _manifest()
        new = _successor(prev, _profile())
        new["profile_slug"] = "renamed"
        with pytest.raises(PublicationContractError) as exc:
            check_successor(prev, new)
        assert "successor_slug_changed" in exc.value.reasons

    def test_successor_version_skip(self):
        prev = _manifest()
        new = _successor(prev, _profile())
        new["profile_version"] = 3
        with pytest.raises(PublicationContractError) as exc:
            check_successor(prev, new)
        assert "successor_version_not_incremented" in exc.value.reasons

    def test_reused_version_with_different_content(self):
        prev = _manifest()
        profile = _profile()
        profile["summary"] += " changed"
        new = _seal(profile, prev)
        with pytest.raises(PublicationContractError) as exc:
            check_successor(prev, new)
        assert "successor_version_reused" in exc.value.reasons

    def test_successor_parent_mismatch(self):
        prev = _manifest()
        new = _successor(prev, _profile())
        new["parent_snapshot_digest"] = "sha256:" + "b" * 64
        with pytest.raises(PublicationContractError) as exc:
            check_successor(prev, new)
        assert exc.value.reasons == ("successor_parent_mismatch",)

    def test_snapshot_id_and_slug_must_match(self):
        manifest = _manifest()
        manifest["snapshot_id"] = "synthetic-example@v2"
        manifest["snapshot_digest"] = manifest_digest(manifest)
        assert _manifest_reasons(manifest, _profile()) == ("snapshot_id_mismatch",)


# ── Repository hygiene ──────────────────────────────────────────────────────


def test_synthetic_blob_is_stored_without_text_conversion():
    repo_root = Path(__file__).resolve().parents[2]
    rel = (FIXTURES / "source" / BLOB_REL).resolve().relative_to(repo_root).as_posix()
    try:
        out = subprocess.run(
            ["git", "check-attr", "text", "--", rel],
            cwd=repo_root, capture_output=True, text=True, check=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("git is not available")
    assert out.strip().endswith("text: unset")


# ── Reviewer follow-ups (PR #864) ───────────────────────────────────────────


class TestGateOrderingAndManifestCoupling:
    def test_multi_reason_result_is_exact_and_ordered(self, tmp_path):
        manifest = _manifest()
        manifest["cohort_declaration"] = "blind_efficacy_cohort"
        manifest["approval"]["approval_ref"] = ""
        bundle = _write_bundle(tmp_path, _profile(), manifest)
        assert check_publishable(bundle, source_reader=_reader()) == [
            "active_holdout_risk",
            "approval_missing",
            "manifest_schema_invalid",
            "synthetic_bundle",
        ]

    def test_profile_slug_mismatch(self):
        profile = _profile()
        manifest = _manifest()
        manifest["profile_slug"] = "other-example"
        manifest["snapshot_id"] = "other-example@v1"
        manifest = _seal(profile, manifest)
        assert _manifest_reasons(manifest, profile) == ("profile_slug_mismatch",)

    def test_approved_ref_license_mismatch(self):
        profile = _profile()
        manifest = _manifest()
        manifest["approved_public_source_refs"][0]["license"] = "Apache-2.0"
        manifest = _seal(profile, manifest)
        assert _manifest_reasons(manifest, profile) == ("approved_ref_license_mismatch",)

    def test_bundle_edited_on_disk_without_reseal_fails(self, tmp_path):
        profile = _profile()
        profile["summary"] += " edited after approval"
        bundle = _write_bundle(tmp_path, profile, _manifest(), seal=False)
        assert _gate(bundle) == ["profile_digest_mismatch"]


class TestStrictLoaderLimits:
    HUGE_INT = b"1" * 5000
    DEEP = b"[" * 100_000 + b"]" * 100_000

    @pytest.mark.parametrize("raw", [b'{"a": ' + HUGE_INT + b"}", DEEP], ids=["huge_int", "deep"])
    def test_loader_maps_to_json_invalid(self, raw):
        with pytest.raises(PublicationContractError) as exc:
            load_json_strict(raw)
        assert exc.value.reasons == ("json_invalid",)

    @pytest.mark.parametrize("which", ["huge_int", "deep"])
    def test_gate_maps_to_json_invalid(self, tmp_path, which):
        bundle = tmp_path / "bundle"
        shutil.copytree(VALID_DIR, bundle)
        raw = (bundle / "profile.json").read_bytes()
        if which == "huge_int":
            raw = raw.replace(b'"summary":', b'"big": ' + self.HUGE_INT + b',\n  "summary":', 1)
        else:
            raw = self.DEEP
        (bundle / "profile.json").write_bytes(raw)
        reasons = _gate(bundle)
        assert {"profile_unparseable", "json_invalid"} <= set(reasons)


class TestSymlinkRejection:
    def test_symlinked_bundle_file_rejected(self, tmp_path):
        bundle = tmp_path / "bundle"
        bundle.mkdir()
        shutil.copy(VALID_DIR / "manifest.json", bundle / "manifest.json")
        target = (VALID_DIR / "profile.json").resolve()
        try:
            (bundle / "profile.json").symlink_to(target)
        except (OSError, NotImplementedError) as exc:
            pytest.skip(f"symlinks unavailable: {exc}")
        reasons = _gate(bundle)
        assert {"bundle_file_set_invalid", "profile_unparseable"} <= set(reasons)


class TestInvisibleCharacters:
    @pytest.mark.parametrize(
        "char", ["\u202a", "\u202e", "\u2066", "\u2069", "\u200b", "\u200d", "\u2060", "\ufeff"]
    )
    def test_bidi_and_zero_width_fail_gate(self, tmp_path, char):
        profile = _profile()
        profile["summary"] = f"looks{char}harmless"
        assert "unsafe_string_content" in _gate(_write_bundle(tmp_path, profile, _manifest()))


class TestCanonicalJsonReuse:
    def test_matches_rule_identity_for_accepted_values(self):
        from mneme.rule_identity import canonical_json as rule_identity_canonical_json

        value = {"b": [1, "é", None, True], "a": {"z": -3}}
        assert canonical_json(value) == rule_identity_canonical_json(value).encode("ascii")

    @pytest.mark.parametrize("bad", [float("inf"), float("-inf"), [{"x": float("nan")}]])
    def test_rejects_non_finite_anywhere(self, bad):
        with pytest.raises(ValueError):
            canonical_json({"nested": bad})


# ── Packaged schemas (non-editable install) ─────────────────────────────────

REPO_ROOT = Path(__file__).resolve().parents[2]
PACKAGE_SCHEMA_DIR = REPO_ROOT / "mneme" / "open_architecture" / "schema"
DOCS_SCHEMA_DIR = REPO_ROOT / "docs" / "research" / "open-architecture" / "schema"
SCHEMA_FILES = (PROFILE_SCHEMA_FILE, MANIFEST_SCHEMA_FILE)
_OFFLINE_MARKERS = (
    "no matching distribution", "could not find a version", "connection",
    "temporary failure", "network is unreachable", "getaddrinfo", "proxyerror",
    "max retries exceeded", "ssl", "no module named pip",
)


class TestPackagedSchemas:
    @pytest.mark.parametrize("name", SCHEMA_FILES)
    def test_package_and_docs_copies_are_byte_identical(self, name):
        assert (PACKAGE_SCHEMA_DIR / name).read_bytes() == (DOCS_SCHEMA_DIR / name).read_bytes()

    def test_package_schema_set_matches_docs(self):
        assert sorted(p.name for p in PACKAGE_SCHEMA_DIR.glob("*.json")) == sorted(SCHEMA_FILES)
        assert sorted(p.name for p in DOCS_SCHEMA_DIR.glob("*.json")) == sorted(SCHEMA_FILES)

    def test_schemas_load_through_importlib_resources(self):
        import importlib.resources

        for name in SCHEMA_FILES:
            text = importlib.resources.files("mneme.open_architecture").joinpath(
                "schema", name
            ).read_text(encoding="utf-8")
            assert json.loads(text) == load_schema(name)

    def test_pyproject_declares_schema_package_data(self):
        import tomllib

        config = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        package_data = config["tool"]["setuptools"]["package-data"]
        assert "schema/*.json" in package_data["mneme.open_architecture"]

    def test_unknown_schema_is_schema_unavailable(self):
        with pytest.raises(PublicationContractError) as exc:
            load_schema("missing.v0.schema.json")
        assert exc.value.reasons == ("schema_unavailable",)

    @pytest.mark.parametrize(
        "failure",
        [FileNotFoundError("gone"), PermissionError("denied"), ValueError("not json")],
    )
    def test_unreadable_schema_maps_to_reason_code(self, monkeypatch, tmp_path, failure):
        def broken(name: str) -> str:
            raise failure

        load_schema.cache_clear()
        monkeypatch.setattr(publication, "_read_schema_text", broken)
        try:
            assert "schema_unavailable" in _profile_reasons(_profile())
            assert "schema_unavailable" in _manifest_reasons(_manifest(), _profile())
            assert "schema_unavailable" in _gate(VALID_DIR)
        finally:
            load_schema.cache_clear()

    def test_invalid_json_schema_maps_to_reason_code(self, monkeypatch):
        load_schema.cache_clear()
        monkeypatch.setattr(publication, "_read_schema_text", lambda name: '{"type": 7}')
        try:
            with pytest.raises(PublicationContractError) as exc:
                load_schema(PROFILE_SCHEMA_FILE)
            assert exc.value.reasons == ("schema_unavailable",)
        finally:
            load_schema.cache_clear()

    def test_built_wheel_ships_and_resolves_schemas(self, tmp_path):
        """Build a wheel from a minimal source copy and load schemas from it.

        Uses an isolated build (pip fetches setuptools). Skips only when the
        build backend cannot be obtained offline; any other failure fails.
        """
        src = tmp_path / "src"
        src.mkdir()
        shutil.copy2(REPO_ROOT / "pyproject.toml", src / "pyproject.toml")
        shutil.copy2(REPO_ROOT / "README.md", src / "README.md")
        shutil.copytree(
            REPO_ROOT / "mneme", src / "mneme",
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
        out = tmp_path / "wheel"
        proc = subprocess.run(
            [sys.executable, "-m", "pip", "wheel", str(src), "--no-deps",
             "--disable-pip-version-check", "-q", "-w", str(out)],
            capture_output=True, text=True, timeout=600, check=False,
        )
        if proc.returncode != 0:
            combined = (proc.stdout + proc.stderr).lower()
            if any(marker in combined for marker in _OFFLINE_MARKERS):
                pytest.skip(f"wheel build tooling unavailable: {combined[-300:]}")
            pytest.fail(f"pip wheel failed: {proc.stdout} {proc.stderr}")
        wheels = list(out.glob("mneme_hq-*.whl"))
        assert len(wheels) == 1, wheels
        with zipfile.ZipFile(wheels[0]) as zf:
            names = set(zf.namelist())
            for name in SCHEMA_FILES:
                member = f"mneme/open_architecture/schema/{name}"
                assert member in names, sorted(n for n in names if "open_architecture" in n)
                assert zf.read(member) == (DOCS_SCHEMA_DIR / name).read_bytes()
            installed = tmp_path / "installed"
            zf.extractall(installed)

        probe = "; ".join([
            "import mneme, pathlib, sys",
            "from mneme.open_architecture.publication import load_schema",
            "root = pathlib.Path(sys.argv[1]).resolve()",
            "assert pathlib.Path(mneme.__file__).resolve().is_relative_to(root), mneme.__file__",
            f"[load_schema(n) for n in {list(SCHEMA_FILES)!r}]",
            "print('ok')",
        ])
        env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
        env["PYTHONPATH"] = str(installed)
        run = subprocess.run(
            [sys.executable, "-P", "-c", probe, str(installed)],
            capture_output=True, text=True, cwd=tmp_path, env=env, timeout=120, check=False,
        )
        assert run.returncode == 0 and run.stdout.strip() == "ok", run.stderr
