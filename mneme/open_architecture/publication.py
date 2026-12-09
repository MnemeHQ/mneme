"""
OA-MVP publication-only profile contract: validators, source anchors and the
fail-closed public export gate.

This is an exploratory research contract (MnemeHQ/mneme#862), not a Core
runtime capability. A profile is never canonical authority, never benchmark
gold and never independent validation (which is DEFERRED). See
docs/research/open-architecture/oa-mvp-publication-contract.md.

Scope of this module:

- stdlib plus ``jsonschema`` only; no network, no SQLite, no CLI wiring;
- schemas ship as package data (``mneme/open_architecture/schema/``) and are
  loaded with :mod:`importlib.resources`, so a non-editable install resolves
  them; the ``docs/research/open-architecture/schema/`` copies are the
  documented reference and a test pins byte-identical parity;
- a missing or unreadable schema maps to the ``schema_unavailable`` reason code;
- every failure is a :class:`PublicationContractError` carrying reason codes.
"""

from __future__ import annotations

import hashlib
import importlib.resources
import json
import math
import re
from collections.abc import Callable, Iterable
from functools import cache
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

import jsonschema
from jsonschema import Draft202012Validator

from mneme.rule_identity import canonical_json as _rule_identity_canonical_json

# ── Errors ──────────────────────────────────────────────────────────────────


class PublicationContractError(Exception):
    """Raised for any contract violation. ``reasons`` is a sorted tuple of codes."""

    def __init__(self, reasons: Iterable[str], details: Iterable[str] = ()) -> None:
        self.reasons: tuple[str, ...] = tuple(sorted(set(reasons)))
        self.details: tuple[str, ...] = tuple(details)
        message = ", ".join(self.reasons) or "unknown"
        if self.details:
            message += " | " + "; ".join(self.details[:5])
        super().__init__(message)


# ── Constants ───────────────────────────────────────────────────────────────

_SCHEMA_PACKAGE = "mneme.open_architecture"
_SCHEMA_SUBDIR = "schema"
PROFILE_SCHEMA_FILE = "oa-profile.v0.schema.json"
MANIFEST_SCHEMA_FILE = "oa-snapshot-manifest.v0.schema.json"

BUNDLE_FILES = frozenset({"profile.json", "manifest.json"})
COHORT_DECLARATION = "disclosed_excluded_from_blind_efficacy"
MAINTAINER_REVIEW_STATUSES = frozenset({"maintainer_confirmed", "maintainer_corrected"})
BANNED_ID_PREFIXES = ("ref-", "cand-", "ddec-")

# Keys that must never appear anywhere in a public bundle. Single words match a
# whole ``_``/``-`` separated token (plural ``s`` tolerated); compound entries
# match as substrings of the normalised key.
DENYLIST_KEY_TOKENS = frozenset({
    "gold", "adjudication", "scenario", "holdout", "credential", "token",
    "password", "secret", "private", "coverage", "protected", "enforced",
})
DENYLIST_KEY_COMPOUNDS = (
    "api_key", "apikey", "expected_governing_decision_ids", "reference_decision_id",
)
UNSAFE_SUBSTRINGS = ("-----BEGIN", "ghp_", "AKIA")
_SCRIPT_RE = re.compile(r"<script", re.IGNORECASE)
_UNSAFE_CONTROL_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")
# Bidi embedding/override/isolate controls (Trojan Source) and zero-width or
# invisible formatting characters that can disguise text on a public page.
_UNSAFE_FORMAT_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff]")

_SHA256_RE = re.compile(r"sha256:[0-9a-f]{64}")
_COMMIT_RE = re.compile(r"[0-9a-f]{40}")
_REPOSITORY_RE = re.compile(r"[A-Za-z0-9-]+/(?!\.\.?$)[A-Za-z0-9._-]+")
_PATH_RE = re.compile(
    r"(?!\.\.?(/|$))(?!.*/\.\.?(/|$))[^/\\\x00-\x1f\x7f]+(/[^/\\\x00-\x1f\x7f]+)*"
)

SourceReader = Callable[[str, str, str], bytes]


# ── Canonical serialisation and digests ─────────────────────────────────────


def _reject_non_finite(value: Any) -> None:
    """Raise ValueError if any float in the tree is NaN or +/-Infinity."""
    stack = [value]
    while stack:
        item = stack.pop()
        if isinstance(item, float) and not math.isfinite(item):
            raise ValueError(f"non-finite number {item!r} is not allowed in canonical JSON")
        if isinstance(item, dict):
            stack.extend(item.values())
        elif isinstance(item, (list, tuple)):
            stack.extend(item)


def canonical_json(value: Any) -> bytes:
    """Canonical bytes for hashing.

    Reuses ``mneme.rule_identity.canonical_json`` (sorted keys, compact
    separators, ASCII-escaped). That function keeps ``json.dumps``'s default
    ``allow_nan=True`` because ADR-030 rule identity never sees floats, so this
    contract rejects NaN/Infinity first: ``NaN`` is not valid JSON and would
    give a digest no strict consumer can reproduce. Output is identical to
    ``json.dumps(..., allow_nan=False)`` for every accepted value.
    """
    _reject_non_finite(value)
    return _rule_identity_canonical_json(value).encode("ascii")


def sha256_digest(data: bytes) -> str:
    """``sha256:<64 lowercase hex>``, matching the export/discovery convention."""
    return f"sha256:{hashlib.sha256(data).hexdigest()}"


def profile_digest(profile: dict[str, Any]) -> str:
    """Digest of the whole canonical profile."""
    return sha256_digest(canonical_json(profile))


def manifest_digest(manifest: dict[str, Any]) -> str:
    """Digest of the canonical manifest with ``snapshot_digest`` removed."""
    body = {k: v for k, v in manifest.items() if k != "snapshot_digest"}
    return sha256_digest(canonical_json(body))


# ── Strict loader ───────────────────────────────────────────────────────────


def _reject_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise PublicationContractError(["json_duplicate_key"], [f"duplicate key {key!r}"])
        out[key] = value
    return out


def _reject_constant(name: str) -> Any:
    raise PublicationContractError(["json_non_finite_number"], [f"{name} is not allowed"])


def _reject_float(text: str) -> Any:
    raise PublicationContractError(["json_float_not_allowed"], [f"float {text} is not allowed"])


def load_json_strict(data: bytes) -> Any:
    """Parse UTF-8 JSON bytes, rejecting duplicate keys, NaN/Infinity and floats.

    The contract has no fractional numbers; rejecting floats keeps ``1.0`` from
    passing as an integer and changing the canonical digest.
    """
    if not isinstance(data, (bytes, bytearray)):
        raise PublicationContractError(["json_invalid"], ["input must be bytes"])
    try:
        text = bytes(data).decode("utf-8")
    except UnicodeDecodeError as exc:
        raise PublicationContractError(["json_not_utf8"], [str(exc)]) from None
    try:
        return json.loads(
            text,
            object_pairs_hook=_reject_duplicates,
            parse_constant=_reject_constant,
            parse_float=_reject_float,
        )
    except json.JSONDecodeError as exc:
        raise PublicationContractError(["json_invalid"], [str(exc)]) from None
    except (ValueError, RecursionError) as exc:
        # ValueError: e.g. an integer beyond sys.get_int_max_str_digits().
        # RecursionError: pathologically deep nesting. Both fail closed.
        raise PublicationContractError(
            ["json_invalid"], [f"{type(exc).__name__}: {str(exc)[:200]}"]
        ) from None


def load_json_file(path: Path) -> Any:
    return load_json_strict(Path(path).read_bytes())


# ── Schema validation ───────────────────────────────────────────────────────


def _ecma_pattern(validator: Any, pattern: str, instance: Any, schema: Any) -> Any:
    """``pattern`` with ECMA-262 end anchoring.

    Python's ``$`` also matches before a trailing newline, so
    ``"<40 hex>\\n"`` would pass ``^[0-9a-f]{40}$``. JSON Schema patterns are
    ECMA-262 regexes, where ``$`` (non-multiline) means end of input.
    """
    if not isinstance(instance, str):
        return
    compiled = pattern
    if compiled.endswith("$") and not compiled.endswith("\\$"):
        compiled = compiled[:-1] + r"\Z"
    if re.search(compiled, instance) is None:
        yield jsonschema.ValidationError(f"{instance!r} does not match {pattern!r}")


_StrictValidator = jsonschema.validators.extend(
    Draft202012Validator, {"pattern": _ecma_pattern}
)


def _read_schema_text(name: str) -> str:
    """Read a packaged schema via importlib.resources (works from a wheel)."""
    resource = importlib.resources.files(_SCHEMA_PACKAGE).joinpath(_SCHEMA_SUBDIR, name)
    return resource.read_text(encoding="utf-8")


@cache
def load_schema(name: str) -> dict[str, Any]:
    """Load and check a packaged schema.

    Raises PublicationContractError(``schema_unavailable``) if the schema is
    missing, unreadable, not JSON or not a valid Draft 2020-12 schema; an
    install without its schemas must fail closed with a reason code, never an
    uncaught exception. Failures are not cached.
    """
    try:
        schema = json.loads(_read_schema_text(name))
        Draft202012Validator.check_schema(schema)
    except (OSError, UnicodeDecodeError, ValueError, TypeError,
            ModuleNotFoundError, jsonschema.SchemaError) as exc:
        raise PublicationContractError(
            ["schema_unavailable"], [f"{name}: {type(exc).__name__}: {str(exc)[:200]}"]
        ) from None
    return schema


def _schema_errors(instance: Any, schema_name: str) -> list[str]:
    """Schema error details. Raises PublicationContractError if unavailable."""
    validator = _StrictValidator(
        load_schema(schema_name), format_checker=Draft202012Validator.FORMAT_CHECKER
    )
    errors = sorted(validator.iter_errors(instance), key=lambda e: list(e.absolute_path))
    return [
        f"{'/'.join(str(p) for p in err.absolute_path) or '<root>'}: {err.message}"
        for err in errors
    ]


# ── Helpers ─────────────────────────────────────────────────────────────────


def _list_of_dicts(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _str_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str)]


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _nonempty_str(value: Any) -> bool:
    return isinstance(value, str) and value.strip() != ""


def _scalar_key(value: Any) -> Any:
    """``value`` if it is a JSON scalar, else a fresh object that equals nothing.

    Semantic checks run even when schema validation has already failed, so a
    field may hold a list or object. Such a value must never reach a set or
    dict key (``TypeError: unhashable type``) and must never match anything:
    the schema failure is already reported.
    """
    if value is None or isinstance(value, (str, int, float)):
        return value
    return object()


def _source_key(item: dict[str, Any]) -> tuple[Any, Any]:
    """Hashable ``(repository, commit_sha)`` pair; malformed parts match nothing."""
    return (_scalar_key(item.get("repository")), _scalar_key(item.get("commit_sha")))


# ── Profile validation ──────────────────────────────────────────────────────


def _profile_semantic_reasons(profile: dict[str, Any]) -> tuple[set[str], list[str]]:
    reasons: set[str] = set()
    details: list[str] = []

    decisions = _list_of_dicts(profile.get("decisions"))
    components = _list_of_dicts(profile.get("components"))
    relationships = _list_of_dicts(profile.get("relationships"))
    controls = _list_of_dicts(profile.get("controls"))
    evidence = _list_of_dicts(profile.get("evidence"))
    revisions = _list_of_dicts(profile.get("source_revisions"))

    # Unique ids within and across decisions, components and controls.
    seen_ids: set[str] = set()
    for item in decisions + components + controls:
        item_id = item.get("id")
        if not isinstance(item_id, str):
            continue
        if item_id in seen_ids:
            reasons.add("duplicate_id")
            details.append(f"duplicate id {item_id!r}")
        seen_ids.add(item_id)

    evidence_ids: set[str] = set()
    for ev in evidence:
        ev_id = ev.get("id")
        if not isinstance(ev_id, str):
            continue
        if ev_id in evidence_ids:
            reasons.add("duplicate_evidence_id")
            details.append(f"duplicate evidence id {ev_id!r}")
        evidence_ids.add(ev_id)

    # Banned prefixes (benchmark gold, candidates, Decision Research ids).
    id_values: list[str] = []
    for item in decisions + components + controls + evidence:
        if isinstance(item.get("id"), str):
            id_values.append(item["id"])
    for item in decisions + components + relationships + controls:
        id_values.extend(_str_list(item.get("evidence_ids")))
    for rel in relationships:
        id_values.extend(v for v in (rel.get("from"), rel.get("to")) if isinstance(v, str))
    for value in id_values:
        if value.startswith(BANNED_ID_PREFIXES):
            reasons.add("banned_id_prefix")
            details.append(f"banned id prefix in {value!r}")

    # Relationships: endpoints resolve, no self-edge, no duplicate triple.
    component_ids = {c["id"] for c in components if isinstance(c.get("id"), str)}
    triples: set[tuple[Any, Any, Any]] = set()
    for rel in relationships:
        src, dst, kind = rel.get("from"), rel.get("to"), rel.get("kind")
        if src is not None and src == dst:
            reasons.add("self_relationship")
            details.append(f"self relationship on {src!r}")
        for end in (src, dst):
            if _scalar_key(end) not in component_ids:
                reasons.add("unknown_relationship_component")
                details.append(f"relationship endpoint {end!r} is not a component id")
        triple = (_scalar_key(src), _scalar_key(dst), _scalar_key(kind))
        if triple in triples:
            reasons.add("duplicate_relationship")
            details.append(f"duplicate relationship {triple!r}")
        triples.add(triple)

    # Dangling and orphan evidence references.
    referenced: set[str] = set()
    for collection, items in (
        ("decisions", decisions),
        ("components", components),
        ("relationships", relationships),
        ("controls", controls),
    ):
        for item in items:
            for ref in _str_list(item.get("evidence_ids")):
                referenced.add(ref)
                if ref not in evidence_ids:
                    reasons.add("dangling_evidence_ref")
                    details.append(f"{collection}: evidence id {ref!r} has no evidence entry")
    for ev_id in sorted(evidence_ids - referenced):
        reasons.add("orphan_evidence")
        details.append(f"evidence {ev_id!r} is not referenced")

    # Source revisions are unique; evidence is pinned to one of them.
    pinned: set[tuple[Any, Any]] = set()
    for rev in revisions:
        key = _source_key(rev)
        if key in pinned:
            reasons.add("duplicate_source_revision")
            details.append(f"duplicate source revision {key!r}")
        pinned.add(key)

    for ev in evidence:
        start, end = ev.get("start_line"), ev.get("end_line")
        if _is_int(start) and _is_int(end) and end < start:
            reasons.add("invalid_line_span")
            details.append(f"evidence {ev.get('id')!r}: end_line < start_line")
        if _source_key(ev) not in pinned:
            reasons.add("evidence_revision_not_pinned")
            details.append(f"evidence {ev.get('id')!r} is not at a pinned source revision")

    # Maintainer consent coupling.
    for dec in decisions:
        maintainer = _scalar_key(dec.get("review_status")) in MAINTAINER_REVIEW_STATUSES
        has_consent = "maintainer_consent_ref" in dec
        if maintainer != has_consent:
            reasons.add("maintainer_consent_mismatch")
            details.append(f"decision {dec.get('id')!r}: consent ref does not match review status")

    return reasons, details


def profile_reasons(profile: Any) -> tuple[list[str], list[str]]:
    """Return (sorted reason codes, details) for a profile; empty means valid."""
    reasons: set[str] = set()
    try:
        details = _schema_errors(profile, PROFILE_SCHEMA_FILE)
    except PublicationContractError as exc:
        reasons.update(exc.reasons)
        details = list(exc.details)
    else:
        if details:
            reasons.add("profile_schema_invalid")
    if isinstance(profile, dict):
        sem_reasons, sem_details = _profile_semantic_reasons(profile)
        reasons |= sem_reasons
        details.extend(sem_details)
    return sorted(reasons), details


def validate_profile(profile: Any) -> None:
    """Schema plus semantic checks. Raises PublicationContractError."""
    reasons, details = profile_reasons(profile)
    if reasons:
        raise PublicationContractError(reasons, details)


# ── Manifest validation ─────────────────────────────────────────────────────


def manifest_reasons(manifest: Any, profile: Any) -> tuple[list[str], list[str]]:
    """Return (sorted reason codes, details) for a manifest against its profile."""
    reasons: set[str] = set()
    try:
        details = _schema_errors(manifest, MANIFEST_SCHEMA_FILE)
    except PublicationContractError as exc:
        reasons.update(exc.reasons)
        details = list(exc.details)
    else:
        if details:
            reasons.add("manifest_schema_invalid")
    if not isinstance(manifest, dict) or not isinstance(profile, dict):
        if not isinstance(manifest, dict):
            reasons.add("manifest_schema_invalid")
        return sorted(reasons), details

    try:
        recomputed_profile = profile_digest(profile)
    except (TypeError, ValueError):
        recomputed_profile = None
    if manifest.get("profile_sha256") != recomputed_profile:
        reasons.add("profile_digest_mismatch")
        details.append("profile_sha256 does not match the recomputed profile digest")

    approval = manifest.get("approval")
    approved = approval.get("approved_profile_sha256") if isinstance(approval, dict) else None
    if approved is None or approved != manifest.get("profile_sha256"):
        reasons.add("approval_digest_mismatch")
        details.append("approval.approved_profile_sha256 does not equal profile_sha256")

    try:
        recomputed_snapshot = manifest_digest(manifest)
    except (TypeError, ValueError):
        recomputed_snapshot = None
    if manifest.get("snapshot_digest") != recomputed_snapshot:
        reasons.add("snapshot_digest_mismatch")
        details.append("snapshot_digest does not match the recomputed manifest digest")

    slug = manifest.get("profile_slug")
    version = manifest.get("profile_version")
    if slug != profile.get("project_slug"):
        reasons.add("profile_slug_mismatch")
        details.append("manifest profile_slug differs from profile project_slug")
    if manifest.get("snapshot_id") != f"{slug}@v{version}":
        reasons.add("snapshot_id_mismatch")
        details.append("snapshot_id must be '<profile_slug>@v<profile_version>'")

    parent = manifest.get("parent_snapshot_digest")
    if _is_int(version):
        if version == 1 and parent is not None:
            reasons.add("parent_digest_rule_violation")
            details.append("version 1 requires a null parent_snapshot_digest")
        if version > 1 and not (isinstance(parent, str) and _SHA256_RE.fullmatch(parent)):
            reasons.add("parent_digest_rule_violation")
            details.append("version > 1 requires a sha256 parent_snapshot_digest")

    approved_refs = {
        _source_key(ref): ref
        for ref in _list_of_dicts(manifest.get("approved_public_source_refs"))
    }
    for rev in _list_of_dicts(profile.get("source_revisions")):
        key = (rev.get("repository"), rev.get("commit_sha"))
        ref = approved_refs.get(_source_key(rev))
        if ref is None:
            reasons.add("source_revision_not_approved")
            details.append(f"source revision {key!r} is not in approved_public_source_refs")
        elif (ref.get("license"), ref.get("license_ref")) != (
            rev.get("license"),
            rev.get("license_ref"),
        ):
            reasons.add("approved_ref_license_mismatch")
            details.append(f"licence fields for {key!r} differ between profile and manifest")

    return sorted(reasons), details


def validate_manifest(manifest: Any, profile: Any) -> None:
    """Schema, digest, approval, version-chain and source checks."""
    reasons, details = manifest_reasons(manifest, profile)
    if reasons:
        raise PublicationContractError(reasons, details)


def check_successor(prev_manifest: dict[str, Any], new_manifest: dict[str, Any]) -> None:
    """A correction is a new snapshot: same slug, version + 1, parent = previous digest."""
    reasons: set[str] = set()
    if new_manifest.get("profile_slug") != prev_manifest.get("profile_slug"):
        reasons.add("successor_slug_changed")
    prev_version = prev_manifest.get("profile_version")
    new_version = new_manifest.get("profile_version")
    if not (_is_int(prev_version) and _is_int(new_version)):
        reasons.add("successor_version_not_incremented")
    elif new_version == prev_version:
        reasons.add("successor_version_reused")
    elif new_version != prev_version + 1:
        reasons.add("successor_version_not_incremented")
    if new_manifest.get("parent_snapshot_digest") != prev_manifest.get("snapshot_digest"):
        reasons.add("successor_parent_mismatch")
    if reasons:
        raise PublicationContractError(reasons)


# ── Source anchors ──────────────────────────────────────────────────────────


def split_lines(raw: bytes) -> list[bytes]:
    """Split raw blob bytes on LF only. Each line keeps its terminator (and any CR)."""
    lines: list[bytes] = []
    pos = 0
    while pos < len(raw):
        idx = raw.find(b"\n", pos)
        if idx == -1:
            lines.append(raw[pos:])
            break
        lines.append(raw[pos : idx + 1])
        pos = idx + 1
    return lines


def span_sha256(raw: bytes, start: int, end: int) -> str:
    """SHA-256 of the exact concatenated raw bytes of lines start..end (1-indexed, inclusive)."""
    if not isinstance(raw, bytes):
        raise PublicationContractError(["anchor_source_unreadable"], ["blob must be bytes"])
    lines = split_lines(raw)
    if not (_is_int(start) and _is_int(end)) or start < 1 or end < start or end > len(lines):
        raise PublicationContractError(
            ["anchor_span_out_of_range"],
            [f"span {start}..{end} outside 1..{len(lines)}"],
        )
    return sha256_digest(b"".join(lines[start - 1 : end]))


def verify_anchor(evidence: dict[str, Any], raw_file_bytes: bytes) -> None:
    """Raise unless the evidence span of ``raw_file_bytes`` hashes to content_sha256."""
    actual = span_sha256(raw_file_bytes, evidence.get("start_line"), evidence.get("end_line"))
    if actual != evidence.get("content_sha256"):
        raise PublicationContractError(
            ["anchor_hash_mismatch"], [f"evidence {evidence.get('id')!r}: span hash differs"]
        )


def directory_source_reader(root: str | Path) -> SourceReader:
    """Offline reader for ``root/<owner>/<repo>/<commit_sha>/<path>`` (fixtures, local mirrors).

    Refuses any path resolving outside ``root``; a missing or unreadable file
    raises ``anchor_source_unreadable``. Fetching blobs from GitHub is the
    consumer's job; such a reader must return the exact raw blob bytes at the
    pinned commit (no text-mode reads, no newline normalisation).
    """
    root_resolved = Path(root).resolve()

    def read(repository: str, commit_sha: str, path: str) -> bytes:
        if not (
            isinstance(repository, str)
            and _REPOSITORY_RE.fullmatch(repository)
            and isinstance(commit_sha, str)
            and _COMMIT_RE.fullmatch(commit_sha)
            and isinstance(path, str)
            and path
        ):
            raise PublicationContractError(["anchor_source_unreadable"], ["invalid anchor locator"])
        owner, repo = repository.split("/", 1)
        target = (root_resolved / owner / repo / commit_sha / path).resolve()
        if not target.is_relative_to(root_resolved):
            raise PublicationContractError(
                ["anchor_source_outside_root"], [f"{path!r} resolves outside the reader root"]
            )
        try:
            return target.read_bytes()
        except OSError as exc:
            raise PublicationContractError(["anchor_source_unreadable"], [str(exc)]) from None

    return read


def pinned_github_url(evidence: dict[str, Any]) -> str:
    """Derive (never store) the pinned blob link, percent-encoding each path segment as UTF-8."""
    repository = evidence.get("repository")
    commit_sha = evidence.get("commit_sha")
    path = evidence.get("path")
    start, end = evidence.get("start_line"), evidence.get("end_line")
    if not (
        isinstance(repository, str)
        and _REPOSITORY_RE.fullmatch(repository)
        and isinstance(commit_sha, str)
        and _COMMIT_RE.fullmatch(commit_sha)
        and isinstance(path, str)
        and _PATH_RE.fullmatch(path)
        and _is_int(start)
        and _is_int(end)
        and 1 <= start <= end
    ):
        raise PublicationContractError(["invalid_anchor"], ["cannot derive a pinned link"])
    return (
        f"https://github.com/{repository}/blob/{commit_sha}/"
        f"{quote(path, safe='/', encoding='utf-8')}#L{start}-L{end}"
    )


# ── Fail-closed public export gate ──────────────────────────────────────────


def _walk(value: Any) -> Iterable[tuple[str | None, Any]]:
    """Yield (key, value) for every dict entry and every scalar in the tree."""
    if isinstance(value, dict):
        for key, item in value.items():
            yield key, item
            yield from _walk(item)
    elif isinstance(value, list):
        for item in value:
            yield None, item
            yield from _walk(item)


def _denylisted_key(key: str) -> bool:
    normalised = key.lower().replace("-", "_")
    if any(compound in normalised for compound in DENYLIST_KEY_COMPOUNDS):
        return True
    for token in re.split(r"[^a-z0-9]+", normalised):
        if token in DENYLIST_KEY_TOKENS or token.rstrip("s") in DENYLIST_KEY_TOKENS:
            return True
    return False


def _unsafe_string(text: str) -> bool:
    if _UNSAFE_CONTROL_RE.search(text) or _UNSAFE_FORMAT_RE.search(text):
        return True
    if _SCRIPT_RE.search(text):
        return True
    return any(marker in text for marker in UNSAFE_SUBSTRINGS)


def _content_reasons(document: Any) -> set[str]:
    reasons: set[str] = set()
    for key, value in _walk(document):
        if isinstance(key, str):
            if _denylisted_key(key):
                reasons.add("denylisted_key")
            if _unsafe_string(key):
                reasons.add("unsafe_string_content")
        if isinstance(value, str) and _unsafe_string(value):
            reasons.add("unsafe_string_content")
    if isinstance(document, str) and _unsafe_string(document):
        reasons.add("unsafe_string_content")
    return reasons


def _anchor_reasons(profile: dict[str, Any], source_reader: SourceReader | None) -> set[str]:
    if source_reader is None:
        return {"anchor_verification_unavailable"}
    reasons: set[str] = set()
    for ev in _list_of_dicts(profile.get("evidence")):
        locator = (ev.get("repository"), ev.get("commit_sha"), ev.get("path"))
        if not all(isinstance(part, str) for part in locator):
            reasons.add("anchor_source_unreadable")
            continue
        try:
            raw = source_reader(*locator)
        except Exception:  # noqa: BLE001 - fail closed on any reader failure
            reasons.add("anchor_source_unreadable")
            continue
        if not isinstance(raw, bytes):
            reasons.add("anchor_source_unreadable")
            continue
        try:
            verify_anchor(ev, raw)
        except PublicationContractError as exc:
            reasons.update(exc.reasons)
    return reasons


def _approval_reasons(manifest: dict[str, Any]) -> set[str]:
    approval = manifest.get("approval")
    if not isinstance(approval, dict):
        return {"approval_missing"}
    fields = ("approval_ref", "approved_by", "approval_date", "approved_profile_sha256")
    if not all(_nonempty_str(approval.get(field)) for field in fields):
        return {"approval_missing"}
    return set()


def _license_reasons(profile: dict[str, Any], manifest: dict[str, Any]) -> set[str]:
    refs = _list_of_dicts(profile.get("source_revisions")) + _list_of_dicts(
        manifest.get("approved_public_source_refs")
    )
    if not refs:
        return {"license_basis_missing"}
    for ref in refs:
        if not (_nonempty_str(ref.get("license")) and _nonempty_str(ref.get("license_ref"))):
            return {"license_basis_missing"}
    attribution = manifest.get("license_attribution")
    if not (
        isinstance(attribution, dict)
        and _nonempty_str(attribution.get("basis"))
        and _nonempty_str(attribution.get("attribution_text"))
    ):
        return {"license_basis_missing"}
    return set()


def _private_source_reasons(profile: dict[str, Any], manifest: dict[str, Any]) -> set[str]:
    approved = _list_of_dicts(manifest.get("approved_public_source_refs"))
    approved_pairs = {_source_key(r) for r in approved}
    approved_repos = {r.get("repository") for r in approved if isinstance(r.get("repository"), str)}
    reasons: set[str] = set()
    for rev in _list_of_dicts(profile.get("source_revisions")):
        if _source_key(rev) not in approved_pairs:
            reasons.add("private_source")
    upstream = profile.get("upstream_url")
    if not isinstance(upstream, str):
        return reasons | {"private_source"}
    parts = urlsplit(upstream)
    repo_path = parts.path.strip("/")
    if (
        parts.scheme != "https"
        or parts.netloc != "github.com"
        or parts.query
        or parts.fragment
        or repo_path not in approved_repos
    ):
        reasons.add("private_source")
    return reasons


def _bundle_file_reasons(bundle_dir: Path) -> set[str]:
    if not bundle_dir.is_dir():
        return {"bundle_file_set_invalid"}
    entries = list(bundle_dir.iterdir())
    names = {entry.name for entry in entries}
    if names != BUNDLE_FILES:
        return {"bundle_file_set_invalid"}
    if any(entry.is_symlink() or not entry.is_file() for entry in entries):
        return {"bundle_file_set_invalid"}
    return set()


def _load_bundle_file(path: Path, unparseable_code: str) -> tuple[Any, set[str]]:
    if path.is_symlink() or not path.is_file():
        return None, {unparseable_code}
    try:
        return load_json_file(path), set()
    except PublicationContractError as exc:
        return None, {unparseable_code, *exc.reasons}
    except OSError:
        return None, {unparseable_code}


def check_publishable(
    bundle_dir: str | Path,
    *,
    source_reader: SourceReader | None,
    allow_synthetic: bool = False,
) -> list[str]:
    """Return sorted reason codes; an empty list is the only pass.

    ``source_reader`` is required (no default). Passing ``None`` fails with
    ``anchor_verification_unavailable``: a bundle whose anchors cannot be
    verified never passes.
    """
    bundle = Path(bundle_dir)
    reasons: set[str] = set()

    # 1. Exact file set.
    reasons |= _bundle_file_reasons(bundle)

    profile, profile_load = _load_bundle_file(bundle / "profile.json", "profile_unparseable")
    manifest, manifest_load = _load_bundle_file(bundle / "manifest.json", "manifest_unparseable")
    reasons |= profile_load | manifest_load

    # 2. Schema and semantic validation.
    if profile_load == set():
        reasons.update(profile_reasons(profile)[0])
    if manifest_load == set():
        reasons.update(manifest_reasons(manifest, profile if profile_load == set() else None)[0])

    profile_dict = profile if isinstance(profile, dict) else {}
    manifest_dict = manifest if isinstance(manifest, dict) else {}

    # 3. Mandatory anchor verification.
    if isinstance(profile, dict):
        reasons |= _anchor_reasons(profile, source_reader)
    elif source_reader is None:
        reasons.add("anchor_verification_unavailable")

    # 4-6. Approval, licence basis, holdout declaration.
    reasons |= _approval_reasons(manifest_dict)
    reasons |= _license_reasons(profile_dict, manifest_dict)
    if manifest_dict.get("cohort_declaration") != COHORT_DECLARATION:
        reasons.add("active_holdout_risk")

    # 7. Private or non-github sources.
    reasons |= _private_source_reasons(profile_dict, manifest_dict)

    # 8-9. Denylisted keys and unsafe strings anywhere in either document.
    reasons |= _content_reasons(profile)
    reasons |= _content_reasons(manifest)

    # 10. Synthetic bundles never pass the real gate.
    if manifest_dict.get("synthetic") is not False and not allow_synthetic:
        reasons.add("synthetic_bundle")

    return sorted(reasons)


def assert_publishable(
    bundle_dir: str | Path,
    *,
    source_reader: SourceReader | None,
    allow_synthetic: bool = False,
) -> None:
    """Raise PublicationContractError unless check_publishable returns []."""
    reasons = check_publishable(
        bundle_dir, source_reader=source_reader, allow_synthetic=allow_synthetic
    )
    if reasons:
        raise PublicationContractError(reasons)
