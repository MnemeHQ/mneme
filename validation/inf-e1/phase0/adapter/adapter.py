"""Phase 0 inventory, coverage, applicability and evidence adapter.

Experiment-local, standard library only. This module does not execute
Terraform or OPA; it validates their outputs and builds
``mneme.inf-e1.evidence/v0`` records.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

SUPPORTED_INGRESS = "aws_vpc_security_group_ingress_rule"
SUPPORTED_EGRESS = "aws_vpc_security_group_egress_rule"
DECISIONS = ("INF-001", "INF-002", "INF-003")
INGRESS_DECISIONS = ("INF-001", "INF-002")
EGRESS_DECISIONS = ("INF-003",)
SUPPORTED_TYPES = (SUPPORTED_INGRESS, SUPPORTED_EGRESS)
KNOWN_ACTIONS = {
    ("create",): "create",
    ("update",): "update",
    ("delete",): "delete",
    ("delete", "create"): "replace",
    ("create", "delete"): "replace",
}
NO_COVERAGE_ACTIONS = {("no-op",), ("read",)}
APPLIED_REASON = "supported_resource_evaluated"
DELETE_REASON = "supported_delete_no_post_state"
UNKNOWN_REASON = "unknown_or_unsupported_resource_type"
TRUST_ASSUMPTION = "harness_local_not_independently_authenticated"


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")


def normalize_action(actions: Any) -> tuple[str | None, str]:
    """Return ``(normalized_action, reason)``.

    ``None`` means no coverage key is expected (no-op/read). ``"invalid"``
    means an explicit input error; it must never disappear or become PASS.
    """
    if not isinstance(actions, list) or not actions:
        return "invalid", "change.actions is missing, empty, or not a list"
    if any(not isinstance(action, str) for action in actions):
        return "invalid", "change.actions contains a non-string value"
    key = tuple(actions)
    if key in NO_COVERAGE_ACTIONS:
        return None, "no-op/read has no post-change resource"
    if key in KNOWN_ACTIONS:
        return KNOWN_ACTIONS[key], "normalized Terraform action"
    return "invalid", f"unrecognized Terraform action list {actions!r}"


@dataclass(frozen=True)
class InventoryEntry:
    address: str
    resource_type: str
    action: str
    classification: str
    decisions: tuple[str, ...]
    expected_outcome: str | None
    reason: str
    reason_code: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "resource_address": self.address,
            "resource_type": self.resource_type,
            "change_action": self.action,
            "inventory_status": self.classification,
            "expected_decisions": list(self.decisions),
            "expected_outcome": self.expected_outcome,
            "reason_code": self.reason_code,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class Inventory:
    entries: tuple[InventoryEntry, ...]
    input_errors: tuple[dict[str, Any], ...]
    excluded_types: frozenset[str]
    unsupported_types: frozenset[str]

    @property
    def supported(self) -> tuple[InventoryEntry, ...]:
        return tuple(e for e in self.entries if e.classification.startswith("supported_"))

    @property
    def explicitly_excluded(self) -> tuple[InventoryEntry, ...]:
        return tuple(e for e in self.entries if e.classification == "explicitly_excluded")

    @property
    def unknown_or_unsupported(self) -> tuple[InventoryEntry, ...]:
        return tuple(e for e in self.entries if e.classification == "unknown_or_unsupported")

    def expected_keys(self) -> set[tuple[str, str, str]]:
        keys: set[tuple[str, str, str]] = set()
        for entry in self.entries:
            if entry.expected_outcome is None:
                continue
            if entry.action == "invalid":
                continue
            for decision in entry.decisions:
                keys.add((decision, entry.address, entry.action))
        return keys

    def as_dict(self) -> dict[str, Any]:
        return {
            "supported": [e.as_dict() for e in self.supported],
            "explicitly_excluded": [e.as_dict() for e in self.explicitly_excluded],
            "unknown_or_unsupported": [e.as_dict() for e in self.unknown_or_unsupported],
            "input_errors": list(self.input_errors),
        }


def load_exclusions(path: Path) -> tuple[frozenset[str], frozenset[str]]:
    data = load_json(path)
    excluded = frozenset(data.get("excluded_resource_types", []))
    unsupported = frozenset(data.get("unsupported_security_group_resource_types", []))
    return excluded, unsupported


def build_inventory(plan: Any, exclusions: tuple[frozenset[str], frozenset[str]]) -> Inventory:
    excluded_types, unsupported_types = exclusions
    entries: list[InventoryEntry] = []
    errors: list[dict[str, Any]] = []
    if not isinstance(plan, dict):
        return Inventory((), ({"reason": "plan is not a JSON object"},), excluded_types, unsupported_types)
    format_version = plan.get("format_version")
    if not isinstance(format_version, str) or not format_version.startswith("1."):
        errors.append({"reason": f"unsupported or missing plan format_version {format_version!r}"})
    if plan.get("errored") is not False:
        errors.append({"reason": "plan errored is not false"})
    if plan.get("complete") is not True:
        errors.append({"reason": "plan complete is not true"})
    if plan.get("applyable") is not True:
        errors.append({"reason": "plan applyable is not true"})
    if plan.get("deferred_changes"):
        errors.append({"reason": "plan contains deferred_changes"})
    changes = plan.get("resource_changes")
    if not isinstance(changes, list):
        errors.append({"reason": "resource_changes is missing or not a list"})
        changes = []
    for index, change in enumerate(changes):
        if not isinstance(change, dict):
            errors.append({"reason": f"resource_changes[{index}] is not an object"})
            continue
        if change.get("mode") != "managed":
            continue
        address = change.get("address")
        resource_type = change.get("type")
        if not isinstance(address, str) or not isinstance(resource_type, str):
            errors.append({"reason": f"resource_changes[{index}] lacks a valid address/type"})
            continue
        raw_change = change.get("change") if isinstance(change.get("change"), dict) else {}
        action, action_reason = normalize_action(raw_change.get("actions"))
        if action == "invalid":
            entry = InventoryEntry(
                address=address,
                resource_type=resource_type,
                action="invalid",
                classification="invalid_action",
                decisions=DECISIONS,
                expected_outcome="UNEVALUATED",
                reason=action_reason,
                reason_code="invalid_action",
            )
            entries.append(entry)
            errors.append(entry.as_dict())
            continue
        if action is None:
            continue
        if resource_type == SUPPORTED_INGRESS:
            classification = "supported_ingress"
            decisions = INGRESS_DECISIONS
        elif resource_type == SUPPORTED_EGRESS:
            classification = "supported_egress"
            decisions = EGRESS_DECISIONS
        elif resource_type in excluded_types:
            classification = "explicitly_excluded"
            decisions = ()
        else:
            classification = "unknown_or_unsupported"
            decisions = DECISIONS
        if classification == "explicitly_excluded":
            entries.append(InventoryEntry(
                address=address,
                resource_type=resource_type,
                action=action,
                classification=classification,
                decisions=(),
                expected_outcome=None,
                reason="resource type is on the reviewed exclusion list",
            ))
            continue
        if classification == "unknown_or_unsupported":
            entry = InventoryEntry(
                address=address,
                resource_type=resource_type,
                action=action,
                classification=classification,
                decisions=DECISIONS,
                expected_outcome="UNEVALUATED",
                reason="resource type is not supported and not explicitly excluded",
                reason_code=UNKNOWN_REASON,
            )
            entries.append(entry)
            continue
        if action == "delete":
            entry = InventoryEntry(
                address=address,
                resource_type=resource_type,
                action=action,
                classification=classification,
                decisions=decisions,
                expected_outcome="EXCLUDED",
                reason="supported deletion has no post-change resource",
                reason_code=DELETE_REASON,
            )
        else:
            entry = InventoryEntry(
                address=address,
                resource_type=resource_type,
                action=action,
                classification=classification,
                decisions=decisions,
                expected_outcome="APPLIED",
                reason="supported change is in decision scope",
                reason_code=APPLIED_REASON,
            )
        entries.append(entry)
    return Inventory(tuple(entries), tuple(errors), excluded_types, unsupported_types)


@dataclass(frozen=True)
class CoverageResult:
    status: str
    expected_keys: tuple[tuple[str, str, str], ...]
    observed_keys: tuple[tuple[str, str, str], ...]
    missing: tuple[tuple[str, str, str], ...]
    duplicates: tuple[tuple[str, str, str], ...]
    contradictions: tuple[tuple[str, str, str], ...]
    unexpected: tuple[tuple[str, str, str], ...]
    invalid_records: tuple[dict[str, Any], ...]
    records: tuple[dict[str, Any], ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "expected_keys": [list(k) for k in self.expected_keys],
            "observed_keys": [list(k) for k in self.observed_keys],
            "missing": [list(k) for k in self.missing],
            "duplicates": [list(k) for k in self.duplicates],
            "contradictions": [list(k) for k in self.contradictions],
            "unexpected": [list(k) for k in self.unexpected],
            "invalid_records": list(self.invalid_records),
        }


def _coverage_key(record: Any) -> tuple[str, str, str] | None:
    if not isinstance(record, dict):
        return None
    decision = record.get("decision_id")
    address = record.get("resource_address")
    action = record.get("change_action")
    if not all(isinstance(v, str) and v for v in (decision, address, action)):
        return None
    return decision, address, action


def validate_coverage(inventory: Inventory, records: Iterable[Any]) -> CoverageResult:
    expected = inventory.expected_keys()
    grouped: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    invalid_records: list[dict[str, Any]] = []
    for record in records:
        key = _coverage_key(record)
        if key is None:
            invalid_records.append({"reason": "coverage record lacks decision_id/resource_address/change_action", "record": record})
            continue
        if record.get("outcome") not in ("APPLIED", "EXCLUDED", "UNEVALUATED"):
            invalid_records.append({"reason": "coverage record has invalid outcome", "key": list(key), "record": record})
            continue
        if not isinstance(record.get("reason_code"), str) or not record.get("reason_code"):
            invalid_records.append({"reason": "coverage record lacks reason_code", "key": list(key), "record": record})
            continue
        if not isinstance(record.get("reason"), str):
            invalid_records.append({"reason": "coverage record lacks reason", "key": list(key), "record": record})
            continue
        grouped.setdefault(key, []).append(record)
    observed = set(grouped)
    missing = tuple(sorted(expected - observed))
    unexpected = tuple(sorted(observed - expected))
    duplicates = tuple(sorted(k for k, v in grouped.items() if len(v) > 1))
    contradictions: list[tuple[str, str, str]] = []
    for key, group in grouped.items():
        signatures = {(r.get("outcome"), r.get("reason_code"), r.get("reason")) for r in group}
        if len(signatures) > 1:
            contradictions.append(key)
    status = "complete"
    if missing or unexpected or duplicates or contradictions or invalid_records:
        status = "incomplete"
    return CoverageResult(
        status=status,
        expected_keys=tuple(sorted(expected)),
        observed_keys=tuple(sorted(observed)),
        missing=missing,
        duplicates=duplicates,
        contradictions=tuple(sorted(contradictions)),
        unexpected=unexpected,
        invalid_records=tuple(invalid_records),
        records=tuple(r for group in grouped.values() for r in group),
    )


@dataclass(frozen=True)
class ApplicabilityResult:
    status: str
    invalid: tuple[dict[str, Any], ...]

    def as_dict(self) -> dict[str, Any]:
        return {"status": self.status, "invalid": list(self.invalid)}


def _expected_outcome(entry: InventoryEntry, decision: str) -> tuple[str | None, str | None]:
    if decision not in entry.decisions:
        return None, None
    if entry.classification == "unknown_or_unsupported":
        return "UNEVALUATED", UNKNOWN_REASON
    if entry.classification.startswith("supported_"):
        if entry.action == "delete":
            return "EXCLUDED", DELETE_REASON
        return "APPLIED", APPLIED_REASON
    return None, None


def validate_applicability(inventory: Inventory, coverage: CoverageResult) -> ApplicabilityResult:
    invalid: list[dict[str, Any]] = []
    by_key: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    for record in coverage.records:
        key = _coverage_key(record)
        if key is not None:
            by_key.setdefault(key, []).append(record)
    for entry in inventory.entries:
        if entry.expected_outcome is None:
            continue
        for decision in entry.decisions:
            key = (decision, entry.address, entry.action)
            expected_outcome, expected_reason = _expected_outcome(entry, decision)
            records = by_key.get(key, [])
            if not records:
                invalid.append({"key": list(key), "reason": "missing coverage; applicability cannot be verified"})
                continue
            if len(records) > 1:
                invalid.append({"key": list(key), "reason": "duplicate coverage; applicability ambiguous"})
                continue
            record = records[0]
            if record.get("outcome") != expected_outcome:
                invalid.append({
                    "key": list(key),
                    "reason": f"expected {expected_outcome}, got {record.get('outcome')!r}",
                })
                continue
            if expected_reason is not None and record.get("reason_code") != expected_reason:
                invalid.append({
                    "key": list(key),
                    "reason": f"expected reason_code {expected_reason!r}, got {record.get('reason_code')!r}",
                })
    return ApplicabilityResult("valid" if not invalid else "invalid", tuple(invalid))


def policy_bundle_digest(policy_dir: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(p for p in policy_dir.rglob("*") if p.is_file() and p.suffix == ".rego"):
        rel = path.relative_to(policy_dir).as_posix()
        digest.update(rel.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def verify_execution(
    execution: Any,
    *,
    input_path: Path,
    policy_dir: Path,
    opa_path: Path,
    decision: Any,
    stdout_path: Path | None = None,
    stderr_path: Path | None = None,
) -> list[str]:
    problems: list[str] = []
    if not isinstance(execution, dict):
        return ["execution record is not an object"]
    if execution.get("capture") != "direct":
        problems.append("capture is not direct")
    required = (
        "harness_sha256", "argv", "cwd", "input_sha256_before",
        "policy_bundle_sha256_before", "opa_sha256", "started_at",
        "finished_at", "stdout_sha256", "stderr_sha256", "decision_sha256",
    )
    missing = [field for field in required if not execution.get(field)]
    if missing:
        problems.append(f"missing fields: {', '.join(missing)}")
    if execution.get("exit_code") != 0:
        problems.append("exit_code is not zero")
    if execution.get("trust_assumption") != TRUST_ASSUMPTION:
        problems.append("trust_assumption is missing or wrong")
    try:
        started = execution.get("started_at")
        finished = execution.get("finished_at")
        if not started or not finished or started > finished:
            problems.append("timestamps are missing or not ordered")
    except TypeError:
        problems.append("timestamps are not comparable")
    if execution.get("input_sha256_before") != sha256_file(input_path):
        problems.append("input hash mismatch")
    if execution.get("policy_bundle_sha256_before") != policy_bundle_digest(policy_dir):
        problems.append("policy bundle hash mismatch")
    if execution.get("opa_sha256") != sha256_file(opa_path):
        problems.append("OPA binary hash mismatch")
    if execution.get("decision_sha256") != sha256_bytes(canonical_json(decision).encode("utf-8")):
        problems.append("decision hash mismatch")
    if stdout_path is not None:
        data = stdout_path.read_bytes()
        if execution.get("stdout_sha256") != sha256_bytes(data):
            problems.append("stdout hash mismatch")
        if execution.get("stdout_bytes") != len(data):
            problems.append("stdout byte length mismatch")
    if stderr_path is not None:
        data = stderr_path.read_bytes()
        if execution.get("stderr_sha256") != sha256_bytes(data):
            problems.append("stderr hash mismatch")
        if execution.get("stderr_bytes") != len(data):
            problems.append("stderr byte length mismatch")
    return problems


def execution_claim(execution: Any) -> str:
    if not isinstance(execution, dict):
        return "no_observation"
    if execution.get("capture") != "direct":
        return "no_observation"
    required = (
        "harness_sha256", "argv", "cwd", "input_sha256_before",
        "policy_bundle_sha256_before", "opa_sha256", "started_at",
        "finished_at", "stdout_sha256", "stderr_sha256",
        "decision_sha256",
    )
    if any(not execution.get(field) for field in required):
        return "no_observation"
    if execution.get("exit_code") != 0:
        return "no_observation"
    return "execution_observed"


def classify(
    *,
    inventory: Inventory,
    coverage: CoverageResult,
    applicability: ApplicabilityResult,
    violations: list[Any],
    binding_status: str,
    plan_provenance_class: str,
    execution: Any,
    policy_statuses: tuple[str, ...] = (),
    subject_status: str = "bound",
    execution_valid: bool = True,
) -> str:
    if subject_status == "mismatch":
        return "REJECT_EVIDENCE"
    if not execution_valid:
        return "UNEVALUATED"
    if violations:
        return "BLOCK"
    if inventory.input_errors:
        return "UNEVALUATED"
    allowed_statuses = {"PASS", "BLOCK", "UNEVALUATED"}
    if policy_statuses:
        if any(status not in allowed_statuses for status in policy_statuses):
            return "UNEVALUATED"
        if "UNEVALUATED" in policy_statuses:
            return "UNEVALUATED"
        if "BLOCK" in policy_statuses:
            return "UNEVALUATED"
    if coverage.status != "complete" or applicability.status != "valid":
        return "UNEVALUATED"
    if binding_status != "valid":
        return "NO_VERIFIED_PASS"
    if plan_provenance_class != "toolchain_generated":
        return "UNEVALUATED"
    if execution_claim(execution) != "execution_observed":
        return "UNEVALUATED"
    if not inventory.expected_keys():
        return "UNEVALUATED"
    return "PASS"


def build_evidence(
    *,
    plan: Any,
    inventory: Inventory,
    coverage: CoverageResult,
    applicability: ApplicabilityResult,
    violations: list[Any],
    execution: Any,
    control: dict[str, Any],
    plan_provenance: dict[str, Any],
    subject: dict[str, Any],
    decision: dict[str, Any],
    rule: dict[str, Any],
    decision_policy_binding: dict[str, Any],
    classification: str,
) -> dict[str, Any]:
    claim = execution_claim(execution)
    return {
        "schema": "mneme.inf-e1.evidence/v0",
        "claim": claim,
        "trust_assumption": TRUST_ASSUMPTION,
        "execution": execution if isinstance(execution, dict) else {"capture": "absent", "reason": "no execution record"},
        "control": control,
        "plan_provenance": plan_provenance,
        "subject": subject,
        "decision": decision,
        "rule": rule,
        "decision_policy_binding": decision_policy_binding,
        "coverage_completeness": {
            "status": coverage.status,
            "applicability_status": applicability.status,
            "expected_keys": [list(k) for k in coverage.expected_keys],
            "observed_keys": [list(k) for k in coverage.observed_keys],
            "missing": [list(k) for k in coverage.missing],
            "duplicates": [list(k) for k in coverage.duplicates],
            "contradictions": [list(k) for k in coverage.contradictions],
            "unexpected": [list(k) for k in coverage.unexpected],
            "invalid_applicability": list(applicability.invalid),
            "invalid_records": list(coverage.invalid_records),
        },
        "inventory": inventory.as_dict(),
        "outcome": {"classification": classification, "violations": violations},
        "binding_dimensions": {
            "control": "partial" if claim == "execution_observed" else "missing",
            "subject": "partial",
            "decision": "bound" if decision.get("decision_version_id") else "missing",
            "rule": "missing",
            "applicability": "bound" if coverage.status == "complete" and applicability.status == "valid" else "missing",
            "outcome": "partial",
            "overall": claim,
        },
    }
