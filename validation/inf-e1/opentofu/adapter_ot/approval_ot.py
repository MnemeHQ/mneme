"""OpenTofu-specific external owner-approval validation.

The Phase 0 approval document is intentionally rejected: its schema and phase
are producer-specific. Binding identity still uses the frozen Phase 0 algorithm.
"""
from __future__ import annotations

import copy
import datetime as dt
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from adapter_ot.phase0_reuse import phase0_binding, phase0_primitives

APPROVAL_SCHEMA = "mneme.inf-e1.opentofu.owner-approval/v0"
APPROVAL_PHASE = "opentofu"
DECISIONS = ("INF-001", "INF-002", "INF-003")
REVISION_RE = re.compile(r"^[0-9a-f]{40}$")
ENTRYPOINT_RE = re.compile(r"^[a-z0-9_]+(/[a-z0-9_]+)+$")
QUERY_RE = re.compile(r"^data(\.[a-z0-9_]+)+$")


@dataclass(frozen=True)
class ApprovalValidation:
    valid: bool
    problems: tuple[str, ...]
    approval_sha256: str | None
    binding_document: dict[str, Any] | None
    approval_block: dict[str, Any] | None

    def as_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "problems": list(self.problems),
            "approval_sha256": self.approval_sha256,
            "has_derived_binding_document": self.binding_document is not None,
            "human_approval_source": "external_document",
            "human_approval_authenticated": False,
            "reviewer_confirmation_required": True,
        }


def _parse_rfc3339(value: Any) -> dt.datetime | None:
    parsed = phase0_binding.parse_rfc3339(value)
    return parsed


def _query_for(entrypoint: str) -> str:
    return "data." + entrypoint.replace("/", ".")


def validate_owner_approval_ot(
    *,
    approval_path: Path,
    candidate_document: Any,
    policy_digest: str,
    config_lock_sha256: str,
    implementation_revision: str | None,
    commit_timestamp: str | None,
    policy_frozen_at: Any,
) -> ApprovalValidation:
    problems: list[str] = []
    approval_path = Path(approval_path)
    approval_sha256 = (
        phase0_primitives.sha256_file(approval_path) if approval_path.is_file() else None
    )
    if approval_sha256 is None:
        return ApprovalValidation(False, ("owner approval document is missing",), None, None, None)
    try:
        approval = phase0_primitives.load_json(approval_path)
    except (OSError, ValueError) as exc:
        return ApprovalValidation(
            False, (f"owner approval document is unreadable: {exc}",), approval_sha256, None, None
        )
    if not isinstance(approval, dict):
        return ApprovalValidation(
            False, ("owner approval document is not an object",), approval_sha256, None, None
        )

    if approval.get("schema") != APPROVAL_SCHEMA:
        problems.append("owner approval schema is missing or wrong")
    if approval.get("phase") != APPROVAL_PHASE:
        problems.append("owner approval phase is not opentofu")
    if approval.get("status") != "approved":
        problems.append("owner approval status is not 'approved'")
    if approval.get("experiment_id") != "OT2":
        problems.append("owner approval experiment_id is not OT2")

    reviewed_revision = approval.get("implementation_revision")
    if not isinstance(reviewed_revision, str) or not REVISION_RE.fullmatch(reviewed_revision):
        problems.append("implementation_revision is missing or malformed")
    elif reviewed_revision != implementation_revision:
        problems.append("approval implementation_revision does not match the verified revision")

    approved_lock = approval.get("config_lock_sha256")
    if not isinstance(approved_lock, str) or len(approved_lock) != 64:
        problems.append("config_lock_sha256 is missing or malformed")
    elif approved_lock != config_lock_sha256:
        problems.append("approval config_lock_sha256 does not match the current configuration lock")

    approved_policy = approval.get("policy_digest")
    if approved_policy != policy_digest:
        problems.append("approval policy_digest does not match the loaded policy")

    approval_block = approval.get("approval")
    if not isinstance(approval_block, dict):
        problems.append("owner approval block is missing")
        approval_block = {}
    approved_by = approval_block.get("approved_by")
    approved_at_raw = approval_block.get("approved_at")
    reference = approval_block.get("approval_reference")
    if not isinstance(approved_by, str) or approved_by.strip().lower() in phase0_binding.PLACEHOLDER_VALUES:
        problems.append("approved_by is missing or a placeholder")
    elif phase0_binding.AGENT_APPROVER_RE.search(approved_by):
        problems.append("approved_by names an agent or automation surface")
    approved_at = _parse_rfc3339(approved_at_raw)
    if approved_at is None:
        problems.append("approved_at is not an RFC 3339 UTC timestamp")
    else:
        frozen = _parse_rfc3339(policy_frozen_at)
        if frozen is not None and approved_at < frozen:
            problems.append("approval predates the frozen policy")
        committed = _parse_rfc3339(commit_timestamp)
        if committed is not None and approved_at < committed:
            problems.append("approval predates the reviewed implementation revision")
    if not isinstance(reference, str) or reference.strip().lower() in phase0_binding.PLACEHOLDER_VALUES:
        problems.append("approval_reference is missing or a placeholder")
    elif not phase0_binding.DURABLE_REFERENCE_RE.fullmatch(reference.strip()):
        problems.append("approval_reference is not a durable reference")

    candidate_bindings = (
        candidate_document.get("bindings") if isinstance(candidate_document, dict) else None
    )
    if not isinstance(candidate_bindings, list):
        problems.append("candidate binding document has no bindings list")
        candidate_bindings = []
    candidate_by_decision = {
        binding.get("decision_id"): binding
        for binding in candidate_bindings
        if isinstance(binding, dict)
    }
    approved_bindings = approval.get("bindings")
    if not isinstance(approved_bindings, list):
        problems.append("approval bindings is missing or not a list")
        approved_bindings = []
    seen: set[str] = set()
    for index, binding in enumerate(approved_bindings):
        label = f"approval.bindings[{index}]"
        if not isinstance(binding, dict):
            problems.append(f"{label} is not an object")
            continue
        decision_id = binding.get("decision_id")
        if decision_id not in DECISIONS:
            problems.append(f"{label} has an unknown decision_id")
            continue
        if decision_id in seen:
            problems.append(f"{label} duplicates {decision_id}")
            continue
        seen.add(decision_id)
        candidate = candidate_by_decision.get(decision_id)
        if not isinstance(candidate, dict):
            problems.append(f"{label} has no candidate binding")
            continue
        if binding.get("decision_version_id") != candidate.get("decision_version_id"):
            problems.append(f"{label} substitutes the decision version")
        entrypoint = binding.get("canonical_binding_entrypoint")
        if entrypoint != candidate.get("external_policy_entrypoint"):
            problems.append(f"{label} substitutes the canonical binding entrypoint")
        if not isinstance(entrypoint, str) or not ENTRYPOINT_RE.fullmatch(entrypoint):
            problems.append(f"{label} canonical_binding_entrypoint is malformed")
        query = binding.get("executable_opa_query")
        if not isinstance(query, str) or not QUERY_RE.fullmatch(query):
            problems.append(f"{label} executable_opa_query is malformed")
        elif isinstance(entrypoint, str) and query != _query_for(entrypoint):
            problems.append(f"{label} executable_opa_query does not match the entrypoint")
        expected_binding_id = phase0_binding.binding_id_of(
            decision_id,
            binding.get("decision_version_id") or "",
            entrypoint or "",
            policy_digest,
        )
        if binding.get("binding_id") != expected_binding_id:
            problems.append(f"{label} binding_id does not recompute")
    missing = set(DECISIONS) - seen
    if missing:
        problems.append(f"approval is missing decisions: {sorted(missing)}")

    if problems:
        return ApprovalValidation(
            False, tuple(problems), approval_sha256, None, approval_block or None
        )

    derived = copy.deepcopy(candidate_document)
    derived["status"] = "valid"
    derived["approval_evidence"] = {
        "schema": APPROVAL_SCHEMA,
        "implementation_revision": reviewed_revision,
        "config_lock_sha256": approved_lock,
        "policy_digest": approved_policy,
        "experiment_id": "OT2",
    }
    approved_by_decision = {b["decision_id"]: b for b in approved_bindings}
    for binding in derived.get("bindings", []):
        if not isinstance(binding, dict):
            continue
        approved = approved_by_decision.get(binding.get("decision_id"))
        if not isinstance(approved, dict):
            continue
        binding["status"] = "valid"
        binding["approval"] = copy.deepcopy(approval_block)
        binding["approval_source"] = "external_owner_approval"
        binding["canonical_binding_entrypoint"] = approved.get("canonical_binding_entrypoint")
        binding["executable_opa_query"] = approved.get("executable_opa_query")
    return ApprovalValidation(True, (), approval_sha256, derived, approval_block)
