"""End-to-end OpenTofu evaluation pipeline (pure, no subprocess)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from producer import opentofu as producer

from adapter_ot import classify as ot_classify
from adapter_ot import inventory as ot_inventory
from adapter_ot import schemas
from adapter_ot.phase0_reuse import phase0_adapter


@dataclass(frozen=True)
class Evaluation:
    recognition: Any
    envelope: Any
    inventory: Any
    coverage: Any
    applicability: Any
    policy_outcome: Any
    verified_policy_status: str
    classification: str
    schema_validation: Any

    def as_dict(self) -> dict[str, Any]:
        return {
            "recognition": self.recognition.as_dict(),
            "envelope": self.envelope.as_dict(),
            "inventory": ot_inventory.inventory_as_dict(self.inventory),
            "coverage": self.coverage.as_dict(),
            "applicability": self.applicability.as_dict(),
            "policy_outcome": self.policy_outcome.as_dict(),
            "verified_policy_status": self.verified_policy_status,
            "classification": self.classification,
            "schema_validation": self.schema_validation.as_dict(),
        }


def evaluate_plan(
    *,
    plan: Any,
    profile: Any,
    toolchain_lock: Any,
    decision_document: Any,
    decision_id: str,
    exclusions: tuple[frozenset[str], frozenset[str]],
    binding_status: str,
    plan_provenance_class: str,
    plan_provenance_valid: bool,
    execution_verified: bool,
    subject_status: str,
    config_integrity: str,
    require_provider: bool = True,
) -> Evaluation:
    recognition = producer.recognize_producer(profile, toolchain_lock)
    envelope = producer.validate_envelope(
        plan, recognition, toolchain_lock, require_provider=require_provider
    )
    inventory = ot_inventory.build_inventory(plan, exclusions)
    schema_validation = schemas.validate_policy_document(decision_document, decision_id)
    policy_outcome = phase0_adapter.validate_policy_document(decision_document, decision_id)
    coverage = phase0_adapter.validate_coverage(
        inventory, policy_outcome.coverage, decision_id
    )
    applicability = phase0_adapter.validate_applicability(
        inventory, coverage, decision_id
    )
    verified_policy = ot_classify.verified_policy_status(
        inventory=inventory,
        coverage=coverage,
        applicability=applicability,
        policy_outcome=policy_outcome,
    )
    classification = ot_classify.classify(
        envelope=envelope,
        inventory=inventory,
        coverage=coverage,
        applicability=applicability,
        violations=policy_outcome.violations,
        schema_valid=schema_validation.valid,
        binding_status=binding_status,
        plan_provenance_class=plan_provenance_class,
        plan_provenance_valid=plan_provenance_valid,
        execution_verified=execution_verified,
        policy_status=policy_outcome.status,
        subject_status=subject_status,
        config_integrity=config_integrity,
    )
    return Evaluation(
        recognition=recognition,
        envelope=envelope,
        inventory=inventory,
        coverage=coverage,
        applicability=applicability,
        policy_outcome=policy_outcome,
        verified_policy_status=verified_policy,
        classification=classification,
        schema_validation=schema_validation,
    )
