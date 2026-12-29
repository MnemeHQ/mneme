"""Fail-closed OpenTofu classification."""
from __future__ import annotations

from typing import Any

from adapter_ot.phase0_reuse import phase0_adapter

PROVENANCE_CLASS = "toolchain_generated_opentofu"
POLICY_STATUSES = frozenset({"PASS", "BLOCK", "UNEVALUATED"})


def classify(
    *,
    envelope: Any,
    inventory: Any,
    coverage: Any,
    applicability: Any,
    violations: list[Any] | tuple[Any, ...],
    schema_valid: bool,
    binding_status: str,
    plan_provenance_class: str,
    plan_provenance_valid: bool,
    execution_verified: bool,
    policy_status: str,
    subject_status: str,
    config_integrity: str,
) -> str:
    """Return a final classification with no permissive defaults."""
    early = getattr(envelope, "classification", None)
    if early is not None:
        return early
    if schema_valid is not True:
        return "UNEVALUATED"
    if subject_status == "mismatch":
        return "REJECT_EVIDENCE"
    if config_integrity != "valid":
        return "UNEVALUATED"
    if subject_status not in {"verified", "unverified"}:
        return "UNEVALUATED"
    if not execution_verified:
        return "UNEVALUATED"
    if policy_status not in POLICY_STATUSES:
        return "UNEVALUATED"
    if policy_status == "BLOCK":
        return "BLOCK" if violations else "UNEVALUATED"
    if violations:
        return "UNEVALUATED"
    if policy_status == "UNEVALUATED":
        return "UNEVALUATED"
    if inventory.input_errors:
        return "UNEVALUATED"
    if coverage.status != "complete" or applicability.status != "valid":
        return "UNEVALUATED"
    if not inventory.expected_keys():
        return "UNEVALUATED"
    if plan_provenance_class != PROVENANCE_CLASS or not plan_provenance_valid:
        return "UNEVALUATED"
    if binding_status != "valid":
        return "NO_VERIFIED_PASS"
    if subject_status != "verified":
        return "NO_VERIFIED_PASS"
    return "PASS"


def verified_policy_status(
    *,
    inventory: Any,
    coverage: Any,
    applicability: Any,
    policy_outcome: Any,
) -> str:
    """Policy-level status before evidence gates (same semantics as Phase 0)."""
    if policy_outcome.status == "BLOCK":
        return "BLOCK" if policy_outcome.violations else "UNEVALUATED"
    if policy_outcome.status != "PASS" or policy_outcome.violations:
        return "UNEVALUATED"
    if inventory.input_errors:
        return "UNEVALUATED"
    if coverage.status != "complete" or applicability.status != "valid":
        return "UNEVALUATED"
    if not inventory.expected_keys():
        return "UNEVALUATED"
    return "PASS"


__all__ = ["PROVENANCE_CLASS", "classify", "phase0_adapter", "verified_policy_status"]
