"""Owner approval for the exact Phase 0 final-run tuple.

The approval is deliberately external to the implementation snapshot. It names
the reviewed implementation revision, the configuration-lock digest, the policy
digest and the three canonical decision/version/entrypoint bindings. The
committed candidate binding stays ``unbound``; a valid external approval is
transformed into an in-memory/derived binding set for the final run only.

This module validates structure and consistency. It does not authenticate a
human: the reviewer must still confirm that the named owner actually approved
the tuple. That distinction is recorded in the summary and evidence.
"""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from adapter.binding import (
    AGENT_APPROVER_RE,
    BINDING_SCHEMA,
    BINDING_SET_SCHEMA,
    DECISIONS,
    DURABLE_REFERENCE_RE,
    PLACEHOLDER_VALUES,
    binding_id_of,
    parse_rfc3339,
)
from adapter.primitives import is_digest, load_json, sha256_file

APPROVAL_SCHEMA = "mneme.inf-e1.owner-approval/v0"
REVISION_RE = re.compile(r"^[0-9a-f]{40}$")


@dataclass(frozen=True)
class OwnerApprovalValidation:
    valid: bool
    problems: tuple[str, ...]
    approval_sha256: str | None
    approval: dict[str, Any] | None
    binding_document: dict[str, Any] | None

    def as_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "structural_validation": "valid" if self.valid else "invalid",
            "human_approval_source": "external_document",
            "human_approval_authenticated": False,
            "reviewer_confirmation_required": True,
            "problems": list(self.problems),
            "approval_sha256": self.approval_sha256,
            "implementation_revision": (
                self.approval.get("implementation_revision") if self.approval else None
            ),
            "config_lock_sha256": (
                self.approval.get("config_lock_sha256") if self.approval else None
            ),
            "policy_digest": self.approval.get("policy_digest") if self.approval else None,
            "status": "approved" if self.valid else "not_approved",
        }


def _approval_block(approval: dict[str, Any]) -> dict[str, Any]:
    block = approval.get("approval")
    return block if isinstance(block, dict) else {}


def _binding_tuple(binding: dict[str, Any]) -> tuple[str, str, str] | None:
    decision = binding.get("decision_id")
    version = binding.get("decision_version_id")
    entrypoint = binding.get("external_policy_entrypoint")
    if not all(isinstance(value, str) and value for value in (decision, version, entrypoint)):
        return None
    return decision, version, entrypoint


def _candidate_bindings(document: Any) -> tuple[dict[str, dict[str, Any]], list[str]]:
    problems: list[str] = []
    if not isinstance(document, dict):
        return {}, ["candidate binding set is not an object"]
    bindings = document.get("bindings")
    if not isinstance(bindings, list):
        return {}, ["candidate binding set bindings is missing"]
    by_decision: dict[str, dict[str, Any]] = {}
    for binding in bindings:
        if not isinstance(binding, dict):
            problems.append("candidate binding is not an object")
            continue
        decision = binding.get("decision_id")
        if decision not in DECISIONS:
            problems.append(f"candidate binding names unknown decision {decision!r}")
            continue
        if decision in by_decision:
            problems.append(f"candidate binding for {decision} is duplicated")
            continue
        by_decision[decision] = binding
    for decision in DECISIONS:
        if decision not in by_decision:
            problems.append(f"candidate binding for {decision} is missing")
    return by_decision, problems


def apply_owner_approval(
    candidate_document: dict[str, Any],
    approval: dict[str, Any],
) -> dict[str, Any]:
    """Return a derived binding-set document with external approval applied."""
    derived = copy.deepcopy(candidate_document)
    derived["status"] = "valid"
    derived["approval_evidence"] = {
        "schema": APPROVAL_SCHEMA,
        "implementation_revision": approval.get("implementation_revision"),
        "config_lock_sha256": approval.get("config_lock_sha256"),
        "policy_digest": approval.get("policy_digest"),
    }
    approval_block = copy.deepcopy(_approval_block(approval))
    for binding in derived.get("bindings", []):
        if isinstance(binding, dict):
            binding["status"] = "valid"
            binding["approval"] = copy.deepcopy(approval_block)
            binding["approval_source"] = "external_owner_approval"
    return derived


def validate_owner_approval(
    *,
    approval_path: Path,
    candidate_document: Any,
    policy_digest: str,
    config_lock_sha256: str,
    implementation_revision: str | None,
    commit_timestamp: str | None,
    policy_frozen_at: Any,
) -> OwnerApprovalValidation:
    problems: list[str] = []
    approval_sha256 = sha256_file(approval_path) if Path(approval_path).is_file() else None
    if approval_sha256 is None:
        return OwnerApprovalValidation(
            False, ("owner approval document is missing",), None, None, None
        )
    try:
        approval = load_json(approval_path)
    except (OSError, ValueError) as exc:
        return OwnerApprovalValidation(
            False, (f"owner approval document is unreadable: {exc}",), approval_sha256, None, None
        )
    if not isinstance(approval, dict):
        return OwnerApprovalValidation(
            False, ("owner approval document is not an object",), approval_sha256, None, None
        )
    if approval.get("schema") != APPROVAL_SCHEMA:
        problems.append("owner approval schema is missing or wrong")
    if approval.get("phase") != 0:
        problems.append("owner approval phase is not 0")
    if approval.get("status") != "approved":
        problems.append("owner approval status is not 'approved'")

    block = _approval_block(approval)
    approved_by = block.get("approved_by")
    approved_at_raw = block.get("approved_at")
    reference = block.get("approval_reference")
    if not isinstance(approved_by, str) or approved_by.strip().lower() in PLACEHOLDER_VALUES:
        problems.append("approved_by is missing or a placeholder")
    elif AGENT_APPROVER_RE.search(approved_by):
        problems.append("approved_by names an agent or automation surface")
    approved_at = parse_rfc3339(approved_at_raw)
    if approved_at is None:
        problems.append("approved_at is not an RFC 3339 UTC timestamp")
    else:
        if isinstance(policy_frozen_at, str):
            frozen = parse_rfc3339(policy_frozen_at)
            if frozen is not None and approved_at < frozen:
                problems.append("approval predates the frozen policy")
        committed = parse_rfc3339(commit_timestamp)
        if committed is not None and approved_at < committed:
            problems.append("approval predates the reviewed implementation revision")
    if not isinstance(reference, str) or reference.strip().lower() in PLACEHOLDER_VALUES:
        problems.append("approval_reference is missing or a placeholder")
    elif not DURABLE_REFERENCE_RE.fullmatch(reference.strip()):
        problems.append("approval_reference is not a durable reference")

    reviewed_revision = approval.get("implementation_revision")
    if not isinstance(reviewed_revision, str) or not REVISION_RE.fullmatch(reviewed_revision):
        problems.append("implementation_revision is missing or malformed")
    elif reviewed_revision != implementation_revision:
        problems.append("approval implementation_revision does not match the verified revision")

    approved_lock = approval.get("config_lock_sha256")
    if not is_digest(approved_lock):
        problems.append("config_lock_sha256 is missing or malformed")
    elif approved_lock != config_lock_sha256:
        problems.append("approval config_lock_sha256 does not match the current configuration lock")

    approved_policy = approval.get("policy_digest")
    if not is_digest(approved_policy):
        problems.append("policy_digest is missing or malformed")
    elif approved_policy != policy_digest:
        problems.append("approval policy_digest does not match the loaded policy")

    candidate_by_decision, candidate_problems = _candidate_bindings(candidate_document)
    problems.extend(candidate_problems)
    approved_bindings = approval.get("bindings")
    if not isinstance(approved_bindings, list):
        problems.append("approval bindings is missing or not a list")
        approved_bindings = []
    approved_by_decision: dict[str, dict[str, Any]] = {}
    for binding in approved_bindings:
        if not isinstance(binding, dict):
            problems.append("approval binding is not an object")
            continue
        decision = binding.get("decision_id")
        if decision not in DECISIONS:
            problems.append(f"approval binding names unknown decision {decision!r}")
            continue
        if decision in approved_by_decision:
            problems.append(f"approval binding for {decision} is duplicated")
            continue
        approved_by_decision[decision] = binding
    for decision in DECISIONS:
        if decision not in approved_by_decision:
            problems.append(f"approval binding for {decision} is missing")
    for decision in DECISIONS:
        approved_binding = approved_by_decision.get(decision)
        candidate_binding = candidate_by_decision.get(decision)
        if approved_binding is None or candidate_binding is None:
            continue
        approved_tuple = _binding_tuple(approved_binding)
        candidate_tuple = _binding_tuple(candidate_binding)
        if approved_tuple is None:
            problems.append(f"approval binding for {decision} lacks decision/version/entrypoint")
            continue
        if candidate_tuple is None:
            problems.append(f"candidate binding for {decision} lacks decision/version/entrypoint")
            continue
        if approved_tuple != candidate_tuple:
            problems.append(
                f"approval binding for {decision} does not match the candidate tuple"
            )
        expected_binding_id = binding_id_of(*approved_tuple, policy_digest)
        if "binding_id" in approved_binding and approved_binding.get("binding_id") != expected_binding_id:
            problems.append(f"approval binding_id for {decision} does not match the tuple")

    if problems or not isinstance(candidate_document, dict):
        return OwnerApprovalValidation(
            False,
            tuple(problems),
            approval_sha256,
            approval,
            None,
        )
    derived = apply_owner_approval(candidate_document, approval)
    # The derived document must still satisfy the structural binding schema.
    if derived.get("schema") != BINDING_SET_SCHEMA:
        problems.append("derived binding set schema is wrong")
    for binding in derived.get("bindings", []):
        if isinstance(binding, dict) and binding.get("schema") != BINDING_SCHEMA:
            problems.append("derived binding schema is wrong")
    if problems:
        return OwnerApprovalValidation(
            False, tuple(problems), approval_sha256, approval, None
        )
    return OwnerApprovalValidation(
        True, (), approval_sha256, approval, derived
    )
