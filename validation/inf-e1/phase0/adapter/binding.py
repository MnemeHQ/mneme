"""Canonical decision and decision/policy binding validation.

The single source of truth for the effective canonical decision is the
experiment-local canonical Decision Index in ``fixture-memory/project_memory.json``.
This module reads that index directly; it does not invent a second decision
authority and it does not resolve decisions from the prose files in
``decisions/``.

The content-digest and version-id formulas mirror ADR-030 Tier-1 decision
identity. They are reproduced here rather than imported so the Phase 0 adapter
stays standard-library-only and can run inside an offline container without the
Core implementation. Every identity is recomputed and compared, never trusted
from the candidate binding.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from adapter.primitives import (
    canonical_json,
    is_digest,
    load_json,
    sha256_file,
    sha256_json,
)

DECISIONS = ("INF-001", "INF-002", "INF-003")
NO_PREDECESSOR = "-"
BINDING_SCHEMA = "mneme.inf-e1.binding/v0"
BINDING_SET_SCHEMA = "mneme.inf-e1.binding-set/v0"
POLICY_MANIFEST_SCHEMA = "mneme.inf-e1.policy-manifest/v0"

STATUS_ORDER = {
    "valid": 0,
    "unbound": 1,
    "inactive": 2,
    "stale": 3,
    "invalid": 4,
    "duplicate": 5,
    "missing": 6,
}

PLACEHOLDER_VALUES = {
    "",
    "todo",
    "tbd",
    "placeholder",
    "none",
    "null",
    "n/a",
    "na",
    "example",
    "test",
    "pending",
    "unapproved",
    "unknown",
}

DURABLE_REFERENCE_RE = re.compile(
    r"^(?:"
    r"https?://\S+"
    r"|#\d+"
    r"|\d{6,}"
    r"|(?:issue|pr|pull|comment|review|approval|owner)[\s:#-]+\S+"
    r"|[\w.-]+/[\w.-]+#\d+"
    r")$",
    re.IGNORECASE,
)

AGENT_APPROVER_RE = re.compile(
    r"bot|agent|automation|chatgpt|codex|claude|openai|assistant|copilot",
    re.IGNORECASE,
)


def parse_rfc3339(value: Any) -> dt.datetime | None:
    if not isinstance(value, str) or not value:
        return None
    text = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        parsed = dt.datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(dt.UTC)


def decision_content_digest(version: dict[str, Any]) -> str | None:
    statement = version.get("statement")
    rationale = version.get("rationale")
    context_scope = version.get("context_scope")
    constraints = version.get("constraints")
    anti_patterns = version.get("anti_patterns")
    if not isinstance(statement, str) or not isinstance(rationale, str):
        return None
    if not all(
        isinstance(items, list) and all(isinstance(item, str) for item in items)
        for items in (context_scope, constraints, anti_patterns)
    ):
        return None
    return sha256_json(
        [statement, rationale, list(context_scope), list(constraints), list(anti_patterns)]
    )


def decision_version_id(version: dict[str, Any]) -> str | None:
    decision_id = version.get("decision_id")
    content_digest = version.get("content_digest")
    occurrence = version.get("occurrence_source_identity")
    if not isinstance(decision_id, str) or not is_digest(content_digest):
        return None
    if not isinstance(occurrence, list) or not occurrence:
        return None
    predecessor = version.get("supersedes_version_id") or NO_PREDECESSOR
    if not isinstance(predecessor, str):
        return None
    digest = sha256_json([decision_id, content_digest, list(occurrence), predecessor])
    return f"dver-{digest[:32]}"


@dataclass(frozen=True)
class CanonicalDecision:
    decision_id: str
    lifecycle_status: str | None
    active_version_id: str | None
    version: dict[str, Any] | None
    content_digest: str | None
    problems: tuple[str, ...]

    @property
    def resolved(self) -> bool:
        return (
            not self.problems
            and self.lifecycle_status == "active"
            and self.version is not None
            and self.content_digest is not None
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "decision_id": self.decision_id,
            "lifecycle_status": self.lifecycle_status,
            "active_version_id": self.active_version_id,
            "content_digest": self.content_digest,
            "resolved": self.resolved,
            "problems": list(self.problems),
        }


def resolve_canonical_decision(memory: Any, decision_id: str) -> CanonicalDecision:
    """Resolve the effective decision strictly from the canonical Decision Index."""
    problems: list[str] = []
    if not isinstance(memory, dict):
        return CanonicalDecision(
            decision_id, None, None, None, None, ("fixture memory is not an object",)
        )
    index = memory.get("decision_index")
    if not isinstance(index, dict):
        return CanonicalDecision(
            decision_id, None, None, None, None, ("decision_index is missing",)
        )
    if index.get("schema") != "mneme.decision-index/v2":
        problems.append("unexpected decision_index schema")

    decision_rows = [
        row
        for row in index.get("decisions", [])
        if isinstance(row, dict) and row.get("decision_id") == decision_id
    ]
    if not decision_rows:
        return CanonicalDecision(
            decision_id, None, None, None, None, ("canonical decision is missing",)
        )
    if len(decision_rows) > 1:
        problems.append("canonical decision appears more than once")
    row = decision_rows[0]
    lifecycle = row.get("lifecycle_status")
    active_version_id = row.get("active_version_id")
    if not isinstance(active_version_id, str) or not active_version_id.startswith("dver-"):
        problems.append("active_version_id is missing or malformed")

    version_rows = [
        version
        for version in index.get("versions", [])
        if isinstance(version, dict) and version.get("version_id") == active_version_id
    ]
    if not version_rows:
        problems.append("active decision version is missing")
        return CanonicalDecision(
            decision_id, lifecycle, active_version_id, None, None, tuple(problems)
        )
    if len(version_rows) > 1:
        problems.append("active decision version appears more than once")
    version = version_rows[0]
    if version.get("decision_id") != decision_id:
        problems.append("active decision version belongs to a different decision")

    stored_digest = version.get("content_digest")
    computed_digest = decision_content_digest(version)
    if not is_digest(stored_digest):
        problems.append("stored content_digest is missing or malformed")
    elif computed_digest is None:
        problems.append("decision version content is malformed")
    elif stored_digest != computed_digest:
        problems.append("decision content_digest mismatch")

    expected_version_id = decision_version_id(version)
    if expected_version_id is None:
        problems.append("decision version identity cannot be recomputed")
    elif active_version_id != expected_version_id:
        problems.append("decision version_id identity mismatch")

    return CanonicalDecision(
        decision_id,
        lifecycle,
        active_version_id,
        version,
        computed_digest,
        tuple(problems),
    )


def binding_id_of(
    decision_id: str,
    decision_version_id_value: str,
    external_policy_entrypoint: str,
    policy_digest: str,
) -> str:
    return sha256_json(
        [
            decision_id,
            decision_version_id_value,
            external_policy_entrypoint,
            policy_digest,
        ]
    )


def _load_manifest(path: Path) -> Any:
    return load_json(path)


def verify_entrypoint_source(policy_dir: Path, spec: Any) -> tuple[str | None, list[str]]:
    """Validate the wrapper package, rule and document reference.

    Returns the source file path (when present) and problems. The wrapper must
    contain exactly the declared package and a ``decision`` rule assigned to the
    declared canonical decision document.
    """
    problems: list[str] = []
    if not isinstance(spec, dict):
        return None, ["policy manifest decision entry is not an object"]
    package = spec.get("package")
    source = spec.get("source")
    document = spec.get("document")
    entrypoint = spec.get("entrypoint")
    if not all(isinstance(v, str) and v for v in (package, source, document, entrypoint)):
        return None, ["policy manifest decision entry lacks package/source/document/entrypoint"]
    expected_entrypoint = package.replace(".", "/") + "/decision"
    if entrypoint != expected_entrypoint:
        problems.append("policy manifest entrypoint does not match its package")
    path = Path(policy_dir) / source
    if not path.is_file():
        return None, problems + [f"entrypoint source {source!r} is missing"]
    text = path.read_text(encoding="utf-8")
    package_re = re.compile(rf"(?m)^\s*package\s+{re.escape(package)}\s*$")
    if not package_re.search(text):
        problems.append(f"entrypoint source {source!r} does not declare package {package!r}")
    decision_re = re.compile(
        rf"(?m)^\s*decision\s*:=\s*{re.escape(document)}\s*$"
    )
    if not decision_re.search(text):
        problems.append(
            f"entrypoint source {source!r} does not bind decision to {document!r}"
        )
    return str(path), problems


@dataclass(frozen=True)
class BindingResolution:
    decision_id: str
    status: str
    reasons: tuple[str, ...]
    binding: dict[str, Any] | None
    binding_id: str | None
    decision_version_id: str | None
    decision_content_digest: str | None
    entrypoint: str | None
    policy_digest: str | None

    @property
    def valid(self) -> bool:
        return self.status == "valid"

    def as_dict(self) -> dict[str, Any]:
        binding = self.binding or {}
        approval = binding.get("approval") if isinstance(binding.get("approval"), dict) else {}
        return {
            "decision_id": self.decision_id,
            "status": self.status,
            "reasons": list(self.reasons),
            "binding_id": self.binding_id,
            "decision_version_id": self.decision_version_id,
            "decision_content_digest": self.decision_content_digest,
            "external_policy_entrypoint": self.entrypoint,
            "policy_digest": self.policy_digest,
            "approval": {
                "approved_by": approval.get("approved_by"),
                "approved_at": approval.get("approved_at"),
                "approval_reference": approval.get("approval_reference"),
            },
        }


@dataclass(frozen=True)
class BindingSetResult:
    set_status: str
    set_problems: tuple[str, ...]
    decisions: dict[str, BindingResolution]
    document: dict[str, Any] | None
    document_sha256: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "status": self.set_status,
            "problems": list(self.set_problems),
            "document_sha256": self.document_sha256,
            "decisions": {
                decision: resolution.as_dict()
                for decision, resolution in self.decisions.items()
            },
        }


def _merge_status(current: str, incoming: str) -> str:
    return incoming if STATUS_ORDER[incoming] > STATUS_ORDER[current] else current


def _validate_approval(
    approval: Any,
    *,
    policy_frozen_at: dt.datetime | None,
) -> tuple[str, list[str]]:
    """Return an approval status and reasons.

    ``valid`` means structurally and temporally valid, not that the named human
    actually approved. Owner approval remains a human fact outside this tool.
    """
    if not isinstance(approval, dict):
        return "unbound", ["approval record is missing"]
    approved_by = approval.get("approved_by")
    approved_at = approval.get("approved_at")
    reference = approval.get("approval_reference")
    problems: list[str] = []
    if approved_by is None and approved_at is None and reference is None:
        return "unbound", ["approval fields are null"]
    if not isinstance(approved_by, str) or approved_by.strip().lower() in PLACEHOLDER_VALUES:
        problems.append("approved_by is missing or a placeholder")
    elif AGENT_APPROVER_RE.search(approved_by):
        problems.append("approved_by names an agent or automation surface")
    parsed = parse_rfc3339(approved_at)
    if parsed is None:
        problems.append("approved_at is not an RFC 3339 UTC timestamp")
    elif policy_frozen_at is not None and parsed < policy_frozen_at:
        problems.append("approval predates the frozen policy")
    if not isinstance(reference, str) or reference.strip().lower() in PLACEHOLDER_VALUES:
        problems.append("approval_reference is missing or a placeholder")
    elif not DURABLE_REFERENCE_RE.fullmatch(reference.strip()):
        problems.append("approval_reference is not a durable reference")
    if problems:
        return "invalid", problems
    return "valid", []


def _validate_binding(
    binding: Any,
    *,
    decision_id: str,
    policy_dir: Path,
    memory: Any,
    manifest: Any,
    policy_digest: str,
    policy_frozen_at: dt.datetime | None,
    claimed_decision_id: str | None = None,
) -> BindingResolution:
    reasons: list[str] = []
    status = "valid"
    if not isinstance(binding, dict):
        return BindingResolution(
            decision_id, "invalid", ("binding is not an object",), None, None, None, None, None, None
        )
    if claimed_decision_id is not None and binding.get("decision_id") != claimed_decision_id:
        reasons.append("binding decision_id does not match its position")
        status = _merge_status(status, "invalid")
    if binding.get("schema") != BINDING_SCHEMA:
        reasons.append("binding schema is missing or wrong")
        status = _merge_status(status, "invalid")

    canonical = resolve_canonical_decision(memory, decision_id)
    reasons.extend(canonical.problems)
    if canonical.problems:
        status = _merge_status(status, "invalid")
    if canonical.version is None:
        status = _merge_status(status, "stale")
    if canonical.lifecycle_status != "active":
        reasons.append(
            f"canonical decision lifecycle_status is {canonical.lifecycle_status!r}"
        )
        status = _merge_status(status, "inactive")

    binding_version_id = binding.get("decision_version_id")
    if not isinstance(binding_version_id, str) or not binding_version_id:
        reasons.append("decision_version_id is missing")
        status = _merge_status(status, "invalid")
    elif canonical.active_version_id and binding_version_id != canonical.active_version_id:
        index = memory.get("decision_index", {}) if isinstance(memory, dict) else {}
        other_versions = {
            row.get("version_id"): row.get("decision_id")
            for row in index.get("versions", [])
            if isinstance(row, dict)
        }
        if binding_version_id in other_versions and other_versions[binding_version_id] != decision_id:
            reasons.append("binding substitutes a decision version from another decision")
            status = _merge_status(status, "invalid")
        else:
            reasons.append("binding decision_version_id is not the active version")
            status = _merge_status(status, "stale")

    manifest_decisions = (
        manifest.get("decisions", {}) if isinstance(manifest, dict) else {}
    )
    spec = manifest_decisions.get(decision_id)
    _source_path, source_problems = verify_entrypoint_source(policy_dir, spec)
    reasons.extend(source_problems)
    if source_problems:
        status = _merge_status(status, "invalid")
    entrypoint = binding.get("external_policy_entrypoint")
    expected_entrypoint = spec.get("entrypoint") if isinstance(spec, dict) else None
    if not isinstance(entrypoint, str) or not entrypoint:
        reasons.append("external_policy_entrypoint is missing")
        status = _merge_status(status, "invalid")
    elif entrypoint != expected_entrypoint:
        reasons.append("binding substitutes a different policy entrypoint")
        status = _merge_status(status, "invalid")

    binding_digest = binding.get("policy_digest")
    if not is_digest(binding_digest):
        reasons.append("binding policy_digest is missing or malformed")
        status = _merge_status(status, "invalid")
    elif binding_digest != policy_digest:
        reasons.append("binding policy_digest is stale")
        status = _merge_status(status, "stale")
    if binding.get("policy_digest_algorithm") != "sha256":
        reasons.append("policy_digest_algorithm is not sha256")
        status = _merge_status(status, "invalid")
    if binding.get("policy_digest_scope") != "bundle":
        reasons.append("policy_digest_scope is not bundle")
        status = _merge_status(status, "invalid")

    expected_binding_id = None
    if (
        isinstance(binding.get("decision_version_id"), str)
        and isinstance(entrypoint, str)
        and isinstance(binding_digest, str)
    ):
        expected_binding_id = binding_id_of(
            decision_id, binding.get("decision_version_id"), entrypoint, binding_digest
        )
    if not is_digest(binding.get("binding_id")):
        reasons.append("binding_id is missing or malformed")
        status = _merge_status(status, "invalid")
    elif expected_binding_id is not None and binding.get("binding_id") != expected_binding_id:
        reasons.append("binding_id does not match the binding tuple")
        status = _merge_status(status, "invalid")

    claimed_status = binding.get("status")
    if claimed_status in {"stale", "revoked", "superseded"}:
        reasons.append(f"binding status is {claimed_status!r}")
        status = _merge_status(status, "stale")
    elif claimed_status == "unbound":
        reasons.append("binding is unbound")
        status = _merge_status(status, "unbound")
    elif claimed_status != "valid":
        reasons.append(f"binding status is {claimed_status!r}")
        status = _merge_status(status, "invalid")

    approval_status, approval_reasons = _validate_approval(
        binding.get("approval"), policy_frozen_at=policy_frozen_at
    )
    reasons.extend(approval_reasons)
    if approval_status == "unbound":
        status = _merge_status(status, "unbound")
    elif approval_status == "invalid":
        status = _merge_status(status, "invalid")

    return BindingResolution(
        decision_id=decision_id,
        status=status,
        reasons=tuple(reasons),
        binding=binding,
        binding_id=binding.get("binding_id") if isinstance(binding.get("binding_id"), str) else None,
        decision_version_id=(
            binding_version_id if isinstance(binding_version_id, str) else None
        ),
        decision_content_digest=canonical.content_digest,
        entrypoint=entrypoint if isinstance(entrypoint, str) else None,
        policy_digest=binding_digest if isinstance(binding_digest, str) else None,
    )


def load_binding_set(
    path: Path,
    *,
    policy_dir: Path,
    memory: Any,
    manifest: Any,
    policy_digest: str,
    policy_frozen_at: dt.datetime | None,
    expected_decisions: tuple[str, ...] = DECISIONS,
) -> BindingSetResult:
    """Load and fail-closed validate a decision/policy binding set."""
    document = load_json(path)
    problems: list[str] = []
    set_status = "valid"
    set_level_status = "valid"
    if not isinstance(document, dict):
        return BindingSetResult(
            "invalid",
            ("binding set is not an object",),
            {
                decision: BindingResolution(
                    decision,
                    "invalid",
                    ("binding set is not an object",),
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                )
                for decision in expected_decisions
            },
            None,
            sha256_file(path),
        )
    if document.get("schema") != BINDING_SET_SCHEMA:
        problems.append("binding-set schema is missing or wrong")
        set_status = _merge_status(set_status, "invalid")
        set_level_status = _merge_status(set_level_status, "invalid")
    if document.get("phase") != 0:
        problems.append("binding-set phase is not 0")
        set_status = _merge_status(set_status, "invalid")
        set_level_status = _merge_status(set_level_status, "invalid")
    if document.get("policy_digest") != policy_digest:
        problems.append("binding-set policy_digest is stale")
        set_status = _merge_status(set_status, "stale")
        set_level_status = _merge_status(set_level_status, "stale")
    if document.get("policy_digest_algorithm") != "sha256":
        problems.append("binding-set policy_digest_algorithm is not sha256")
        set_status = _merge_status(set_status, "invalid")
        set_level_status = _merge_status(set_level_status, "invalid")
    if document.get("policy_digest_scope") != "bundle":
        problems.append("binding-set policy_digest_scope is not bundle")
        set_status = _merge_status(set_status, "invalid")
        set_level_status = _merge_status(set_level_status, "invalid")
    if document.get("status") == "unbound":
        problems.append("binding set is unbound")
        set_status = _merge_status(set_status, "unbound")
        set_level_status = _merge_status(set_level_status, "unbound")
    elif document.get("status") != "valid":
        problems.append(f"binding-set status is {document.get('status')!r}")
        set_status = _merge_status(set_status, "invalid")
        set_level_status = _merge_status(set_level_status, "invalid")

    raw_bindings = document.get("bindings")
    if not isinstance(raw_bindings, list):
        problems.append("bindings is missing or not a list")
        raw_bindings = []
        set_status = _merge_status(set_status, "invalid")
        set_level_status = _merge_status(set_level_status, "invalid")

    by_decision: dict[str, list[tuple[int, Any]]] = {}
    binding_id_owners: dict[str, list[str]] = {}
    for index, binding in enumerate(raw_bindings):
        if not isinstance(binding, dict):
            problems.append(f"bindings[{index}] is not an object")
            set_status = _merge_status(set_status, "invalid")
            set_level_status = _merge_status(set_level_status, "invalid")
            continue
        decision = binding.get("decision_id")
        if decision not in expected_decisions:
            problems.append(f"bindings[{index}] names unknown decision {decision!r}")
            set_status = _merge_status(set_status, "invalid")
            set_level_status = _merge_status(set_level_status, "invalid")
            continue
        by_decision.setdefault(decision, []).append((index, binding))
        binding_id = binding.get("binding_id")
        if isinstance(binding_id, str):
            binding_id_owners.setdefault(binding_id, []).append(decision)

    resolutions: dict[str, BindingResolution] = {}
    for decision in expected_decisions:
        entries = by_decision.get(decision, [])
        if not entries:
            resolutions[decision] = BindingResolution(
                decision,
                "missing",
                ("no binding exists for this decision",),
                None,
                None,
                None,
                None,
                None,
                None,
            )
            set_status = _merge_status(set_status, "missing")
            continue
        if len(entries) > 1:
            resolutions[decision] = BindingResolution(
                decision,
                "duplicate",
                ("more than one binding exists for this decision",),
                None,
                None,
                None,
                None,
                None,
                None,
            )
            set_status = _merge_status(set_status, "duplicate")
            continue
        index, binding = entries[0]
        resolution = _validate_binding(
            binding,
            decision_id=decision,
            policy_dir=policy_dir,
            memory=memory,
            manifest=manifest,
            policy_digest=policy_digest,
            policy_frozen_at=policy_frozen_at,
            claimed_decision_id=decision,
        )
        binding_id = binding.get("binding_id")
        if isinstance(binding_id, str) and len(binding_id_owners.get(binding_id, [])) > 1:
            resolution = BindingResolution(
                decision,
                "duplicate",
                resolution.reasons + ("binding_id is reused by another binding",),
                resolution.binding,
                resolution.binding_id,
                resolution.decision_version_id,
                resolution.decision_content_digest,
                resolution.entrypoint,
                resolution.policy_digest,
            )
        resolutions[decision] = resolution
        set_status = _merge_status(set_status, resolution.status)

    # A substituted binding for an unknown decision invalidates the whole set:
    # the matrix must not silently ignore an extra decision authority. A set-wide
    # stale or unbound status also caps every otherwise-valid decision, so a
    # top-level contradiction can never leave a usable per-decision binding.
    cap_status = None
    if set_level_status in {"invalid", "stale", "unbound"}:
        cap_status = set_level_status
    if cap_status is not None:
        for decision, resolution in list(resolutions.items()):
            if resolution.status == "valid":
                resolutions[decision] = BindingResolution(
                    decision,
                    cap_status,
                    resolution.reasons + (f"binding set is {cap_status}",),
                    resolution.binding,
                    resolution.binding_id,
                    resolution.decision_version_id,
                    resolution.decision_content_digest,
                    resolution.entrypoint,
                    resolution.policy_digest,
                )

    return BindingSetResult(
        set_status=set_status,
        set_problems=tuple(problems),
        decisions=resolutions,
        document=document,
        document_sha256=sha256_file(path),
    )


def verify_manifest(
    policy_dir: Path,
    manifest: Any,
    expected_decisions: tuple[str, ...] = DECISIONS,
) -> list[str]:
    """Validate every declared entrypoint independently of any binding."""
    problems: list[str] = []
    if not isinstance(manifest, dict):
        return ["policy manifest is not an object"]
    decisions = manifest.get("decisions")
    if not isinstance(decisions, dict):
        return ["policy manifest decisions is missing"]
    for decision in expected_decisions:
        spec = decisions.get(decision)
        _, source_problems = verify_entrypoint_source(policy_dir, spec)
        problems.extend(f"{decision}: {problem}" for problem in source_problems)
    return problems


def load_policy_manifest(path: Path) -> Any:
    manifest = _load_manifest(path)
    if not isinstance(manifest, dict):
        raise TypeError("policy manifest is not an object")
    if manifest.get("schema") != POLICY_MANIFEST_SCHEMA:
        raise TypeError("policy manifest schema is wrong")
    if not isinstance(manifest.get("decisions"), dict):
        raise TypeError("policy manifest decisions is missing")
    return manifest


def canonical_json_of(value: Any) -> str:
    """Exposed for tests that need the exact canonical representation."""
    return canonical_json(value)
