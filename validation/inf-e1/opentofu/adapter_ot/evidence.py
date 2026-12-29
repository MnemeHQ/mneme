"""Experimental OpenTofu evidence record."""
from __future__ import annotations

from typing import Any

EVIDENCE_SCHEMA = "mneme.inf-e1.opentofu.evidence/v0"
TRUST_ASSUMPTION = "harness_local_not_independently_authenticated"


def execution_claim(execution: Any, verification: Any) -> str:
    verified = getattr(verification, "verified", None)
    if verified is None and isinstance(verification, dict):
        verified = verification.get("verified")
    if verified is not True:
        return "no_observation"
    if not isinstance(execution, dict) or execution.get("capture") != "direct":
        return "no_observation"
    return "execution_observed"


def build_evidence_ot(
    *,
    envelope: dict[str, Any],
    inventory: dict[str, Any],
    coverage: dict[str, Any],
    applicability: dict[str, Any],
    execution: Any,
    execution_verification: Any,
    generation: dict[str, Any],
    plan_provenance: dict[str, Any],
    provenance_verification: dict[str, Any],
    subject: dict[str, Any],
    decision: dict[str, Any],
    binding: dict[str, Any],
    policy_outcome: dict[str, Any],
    verified_policy_status: str,
    classification: str,
    config_integrity: dict[str, Any],
    isolation: dict[str, Any],
    fault_injection: dict[str, Any] | None = None,
) -> dict[str, Any]:
    verification_dict = (
        execution_verification.as_dict()
        if hasattr(execution_verification, "as_dict")
        else execution_verification
    )
    claim = execution_claim(execution, execution_verification)
    return {
        "schema": EVIDENCE_SCHEMA,
        "claim": claim,
        "trust_assumption": TRUST_ASSUMPTION,
        "producer": "opentofu",
        "envelope": envelope,
        "generation": generation,
        "execution": execution
        if isinstance(execution, dict)
        else {"capture": "absent", "reason": "no execution record"},
        "execution_verification": verification_dict,
        "config_integrity": config_integrity,
        "isolation": isolation,
        "plan_provenance": plan_provenance,
        "provenance_verification": provenance_verification,
        "subject": subject,
        "decision": decision,
        "binding": binding,
        "policy_outcome": {**policy_outcome, "verified_status": verified_policy_status},
        "coverage_completeness": {
            "status": coverage.get("status"),
            "applicability_status": applicability.get("status"),
            **coverage,
            "invalid_applicability": applicability.get("invalid", []),
        },
        "inventory": inventory,
        "verified_outcome": {
            "classification": classification,
            "violations": policy_outcome.get("violations", []),
        },
        "fault_injection": fault_injection,
        "binding_dimensions": {
            "control": "partial" if claim == "execution_observed" else "missing",
            "subject": (
                "bound"
                if subject.get("status") == "verified"
                else ("mismatch" if subject.get("status") == "mismatch" else "partial")
            ),
            "decision": "bound" if decision.get("decision_version_id") else "missing",
            "rule": "missing",
            "applicability": (
                "bound"
                if coverage.get("status") == "complete"
                and applicability.get("status") == "valid"
                else "missing"
            ),
            "outcome": "partial" if classification in {"PASS", "BLOCK"} else "missing",
            "overall": claim,
        },
    }
