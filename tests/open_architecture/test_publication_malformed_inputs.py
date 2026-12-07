"""
Malformed-shape fuzzing for the OA-MVP publication contract (MnemeHQ/mneme#862).

Every field of the valid synthetic profile and manifest is replaced, one at a
time, by each JSON value type. The validators and the public export gate must
return reason codes for every such input and never raise (for example
``TypeError: unhashable type`` from a list or object used as a set member or
dict key in a semantic check).
"""

from __future__ import annotations

import copy
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from mneme.open_architecture import publication
from mneme.open_architecture.publication import (
    MANIFEST_SCHEMA_FILE,
    PROFILE_SCHEMA_FILE,
    PublicationContractError,
    check_publishable,
    directory_source_reader,
    load_json_file,
    manifest_digest,
    manifest_reasons,
    profile_digest,
    profile_reasons,
    validate_manifest,
    validate_profile,
)

FIXTURES = Path(__file__).parent / "fixtures" / "publication"
VALID_DIR = FIXTURES / "valid"
SOURCE_ROOT = FIXTURES / "source"

Path_ = tuple[Any, ...]

# One representative per JSON type, including non-empty containers whose
# members are themselves unhashable.
WRONG_VALUES: dict[str, Any] = {
    "null": None,
    "true": True,
    "int": 7,
    "zero": 0,
    "str": "x",
    "empty_list": [],
    "list": ["x", ["y"], {"k": "v"}],
    "empty_object": {},
    "object": {"k": ["v"]},
}


def _profile() -> dict[str, Any]:
    return load_json_file(VALID_DIR / "profile.json")


def _manifest() -> dict[str, Any]:
    return load_json_file(VALID_DIR / "manifest.json")


def _paths(value: Any, prefix: Path_ = ()) -> Iterator[Path_]:
    """Every path to a dict entry or list element in the tree (containers included)."""
    if isinstance(value, dict):
        for key, item in value.items():
            yield prefix + (key,)
            yield from _paths(item, prefix + (key,))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield prefix + (index,)
            yield from _paths(item, prefix + (index,))


def _replace(document: Any, path: Path_, new: Any) -> Any:
    out = copy.deepcopy(document)
    target = out
    for part in path[:-1]:
        target = target[part]
    target[path[-1]] = copy.deepcopy(new)
    return out


def _cases(document: dict[str, Any]) -> list[Any]:
    cases = []
    for path in _paths(document):
        original = document
        for part in path:
            original = original[part]
        for label, value in WRONG_VALUES.items():
            if value == original and type(value) is type(original):
                continue
            path_id = "/".join(str(p) for p in path)
            cases.append(pytest.param(path, value, id=f"{path_id}={label}"))
    return cases


PROFILE_CASES = _cases(_profile())
MANIFEST_CASES = _cases(_manifest())


def _schema_invalid(instance: Any, schema_name: str) -> bool:
    return bool(publication._schema_errors(instance, schema_name))


def _seal(profile: Any, manifest: dict[str, Any]) -> dict[str, Any]:
    """Re-seal manifest digests where possible so only the mutation is wrong."""
    manifest = copy.deepcopy(manifest)
    try:
        digest = profile_digest(profile)
    except (TypeError, ValueError):
        return manifest
    manifest["profile_sha256"] = digest
    if isinstance(manifest.get("approval"), dict):
        manifest["approval"]["approved_profile_sha256"] = digest
    try:
        manifest["snapshot_digest"] = manifest_digest(manifest)
    except (TypeError, ValueError):
        pass
    return manifest


def _write_bundle(tmp_path: Path, profile: Any, manifest: Any) -> Path:
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "profile.json").write_text(json.dumps(profile), encoding="utf-8")
    (bundle / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return bundle


# ── Fuzz: profile field paths x wrong types ─────────────────────────────────


@pytest.mark.parametrize(("path", "value"), PROFILE_CASES)
def test_mutated_profile_yields_reasons_never_raises(path: Path_, value: Any, tmp_path: Path):
    profile = _replace(_profile(), path, value)
    manifest = _seal(profile, _manifest())

    reasons, _ = profile_reasons(profile)
    m_reasons, _ = manifest_reasons(manifest, profile)
    if _schema_invalid(profile, PROFILE_SCHEMA_FILE):
        assert "profile_schema_invalid" in reasons
        with pytest.raises(PublicationContractError):
            validate_profile(profile)
    assert isinstance(m_reasons, list)

    gate = check_publishable(
        _write_bundle(tmp_path, profile, manifest),
        source_reader=directory_source_reader(SOURCE_ROOT),
        allow_synthetic=True,
    )
    if reasons:
        assert gate, "gate passed a profile the validator rejects"


# ── Fuzz: manifest field paths x wrong types ────────────────────────────────


@pytest.mark.parametrize(("path", "value"), MANIFEST_CASES)
def test_mutated_manifest_yields_reasons_never_raises(path: Path_, value: Any, tmp_path: Path):
    profile = _profile()
    manifest = _replace(_manifest(), path, value)

    reasons, _ = manifest_reasons(manifest, profile)
    assert reasons, "a mutated manifest must not validate"
    with pytest.raises(PublicationContractError):
        validate_manifest(manifest, profile)
    if _schema_invalid(manifest, MANIFEST_SCHEMA_FILE):
        assert "manifest_schema_invalid" in reasons

    gate = check_publishable(
        _write_bundle(tmp_path, profile, manifest),
        source_reader=directory_source_reader(SOURCE_ROOT),
        allow_synthetic=True,
    )
    assert gate


# ── Whole-document wrong types ──────────────────────────────────────────────


@pytest.mark.parametrize("value", list(WRONG_VALUES.values()), ids=list(WRONG_VALUES))
def test_whole_document_wrong_type(value: Any, tmp_path: Path):
    assert profile_reasons(value)[0]
    assert manifest_reasons(value, _profile())[0]
    assert "manifest_schema_invalid" not in manifest_reasons(_manifest(), value)[0]
    gate = check_publishable(
        _write_bundle(tmp_path, value, value),
        source_reader=directory_source_reader(SOURCE_ROOT),
        allow_synthetic=True,
    )
    assert gate


# ── Regressions for the shapes that raised TypeError ────────────────────────


def test_regression_unhashable_source_revision_fields():
    profile = _profile()
    profile["source_revisions"][0]["repository"] = ["example/synthetic-architecture"]
    profile["source_revisions"][0]["commit_sha"] = {"sha": "x"}
    reasons, _ = profile_reasons(profile)
    assert "profile_schema_invalid" in reasons
    m_reasons, _ = manifest_reasons(_seal(profile, _manifest()), profile)
    assert "source_revision_not_approved" in m_reasons


def test_regression_unhashable_evidence_and_relationship_fields():
    profile = _profile()
    profile["evidence"][0]["repository"] = ["r"]
    profile["relationships"][0]["from"] = ["cmp-web-layer"]
    profile["relationships"][0]["kind"] = {"k": "v"}
    profile["decisions"][0]["review_status"] = ["maintainer_confirmed"]
    reasons, _ = profile_reasons(profile)
    assert {
        "profile_schema_invalid",
        "evidence_revision_not_pinned",
        "unknown_relationship_component",
    } <= set(reasons)


def test_regression_unhashable_manifest_source_ref():
    manifest = _manifest()
    manifest["approved_public_source_refs"][0]["repository"] = ["example/synthetic-architecture"]
    reasons, _ = manifest_reasons(manifest, _profile())
    assert {"manifest_schema_invalid", "source_revision_not_approved"} <= set(reasons)


def test_valid_fixture_reasons_and_digests_unchanged():
    profile, manifest = _profile(), _manifest()
    assert profile_reasons(profile) == ([], [])
    assert manifest_reasons(manifest, profile) == ([], [])
    assert profile_digest(profile) == manifest["profile_sha256"]
    assert manifest_digest(manifest) == manifest["snapshot_digest"]
