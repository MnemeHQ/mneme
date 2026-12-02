"""Per-case multi-decision evaluation using Phase 0 aggregation semantics."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from adapter_ot import pipeline
from adapter_ot.phase0_reuse import phase0_adapter

DECISIONS = ("INF-001", "INF-002", "INF-003")


def parse_decisions(value: Any) -> tuple[str, ...]:
    if isinstance(value, str):
        parts = [part.strip() for part in value.split("/") if part.strip()]
    elif isinstance(value, (list, tuple)):
        parts = [str(part).strip() for part in value if str(part).strip()]
    else:
        return ()
    if parts and parts[0].startswith("INF-"):
        prefix = "INF-"
        expanded = [parts[0]]
        for part in parts[1:]:
            expanded.append(part if part.startswith("INF-") else f"{prefix}{part}")
        parts = expanded
    return tuple(parts)


@dataclass(frozen=True)
class CaseEvaluation:
    required_decisions: tuple[str, ...]
    decisions: dict[str, Any]
    aggregate: str
    problems: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "required_decisions": list(self.required_decisions),
            "decisions": {
                decision: evaluation.as_dict()
                for decision, evaluation in self.decisions.items()
            },
            "aggregate": self.aggregate,
            "problems": list(self.problems),
        }


def evaluate_case(
    *,
    plan: Any,
    profile: Any,
    toolchain_lock: Any,
    decision_documents: dict[str, Any],
    exclusions: tuple[frozenset[str], frozenset[str]],
    execution_verified_by_decision: dict[str, bool],
    binding_status_by_decision: dict[str, str] | None = None,
    plan_provenance_class: str,
    plan_provenance_valid: bool,
    subject_status: str,
    config_integrity: str,
    required_decisions: tuple[str, ...],
) -> CaseEvaluation:
    """Evaluate every required decision and aggregate with Phase 0 semantics."""
    problems: list[str] = []
    if not required_decisions:
        return CaseEvaluation((), {}, "UNEVALUATED", ("no required decisions",))
    if set(required_decisions) - set(DECISIONS):
        return CaseEvaluation(
            required_decisions,
            {},
            "UNEVALUATED",
            (f"unknown required decisions: {sorted(set(required_decisions) - set(DECISIONS))}",),
        )
    missing = [decision for decision in required_decisions if decision not in decision_documents]
    if missing:
        return CaseEvaluation(
            required_decisions,
            {},
            "UNEVALUATED",
            (f"missing required decision evaluation: {sorted(missing)}",),
        )
    unexpected = [decision for decision in decision_documents if decision not in required_decisions]
    if unexpected:
        problems.append(f"unexpected decision documents: {sorted(unexpected)}")

    evaluations: dict[str, Any] = {}
    classifications: list[str] = []
    for decision in required_decisions:
        binding_status = (
            binding_status_by_decision.get(decision, "unbound")
            if binding_status_by_decision is not None
            else "unbound"
        )
        evaluation = pipeline.evaluate_plan(
            plan=plan,
            profile=profile,
            toolchain_lock=toolchain_lock,
            decision_document=decision_documents.get(decision),
            decision_id=decision,
            exclusions=exclusions,
            binding_status=binding_status,
            plan_provenance_class=plan_provenance_class,
            plan_provenance_valid=plan_provenance_valid,
            execution_verified=execution_verified_by_decision.get(decision) is True,
            subject_status=subject_status,
            config_integrity=config_integrity,
        )
        evaluations[decision] = evaluation
        classifications.append(evaluation.classification)

    aggregate = phase0_adapter.aggregate_case_classification(classifications)
    return CaseEvaluation(required_decisions, evaluations, aggregate, tuple(problems))
