"""Phase 0 inventory, coverage, applicability, verification and evidence adapter.

Experiment-local, standard library only. This module does not execute Terraform
or OPA; it validates their outputs, verifies a direct execution record against
the exact invocation and builds ``mneme.inf-e1.evidence/v0`` records.

Fail-closed rules enforced here:

* execution validity has no default and is never inferred from a ``direct``
  boolean or a hash alone;
* placeholder hashes, missing fields, wrong invocation identities and
  inconsistent records are rejected;
* raw policy output is reported separately from the final verified
  classification;
* every decision's evidence carries its own invocation and verification.
"""
from __future__ import annotations

import datetime as dt
import json
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from adapter.primitives import (
    canonical_json,
    is_digest,
    load_json,
    policy_bundle_digest,
    sha256_bytes,
    sha256_file,
    write_json,
)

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
POLICY_STATUSES = {"PASS", "BLOCK", "UNEVALUATED"}
POLICY_DOCUMENT_KEYS = {"status", "violations", "coverage", "incomplete", "input_errors"}

__all__ = [
    "APPLIED_REASON",
    "DELETE_REASON",
    "TRUST_ASSUMPTION",
    "UNKNOWN_REASON",
    "ApplicabilityResult",
    "CoverageResult",
    "Inventory",
    "InventoryEntry",
    "PolicyOutcome",
    "VerificationResult",
    "aggregate_case_classification",
    "aggregate_policy_classification",
    "build_evidence",
    "build_inventory",
    "canonical_json",
    "classify",
    "execution_claim",
    "load_exclusions",
    "load_json",
    "policy_bundle_digest",
    "sha256_bytes",
    "sha256_file",
    "validate_applicability",
    "validate_coverage",
    "validate_policy_document",
    "verified_policy_status",
    "verify_execution",
    "write_json",
]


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

    def expected_keys(self, decision: str | None = None) -> set[tuple[str, str, str]]:
        keys: set[tuple[str, str, str]] = set()
        for entry in self.entries:
            if entry.expected_outcome is None:
                continue
            if entry.action == "invalid":
                continue
            for entry_decision in entry.decisions:
                if decision is not None and entry_decision != decision:
                    continue
                keys.add((entry_decision, entry.address, entry.action))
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


def validate_coverage(
    inventory: Inventory,
    records: Iterable[Any],
    decision: str | None = None,
) -> CoverageResult:
    expected = inventory.expected_keys(decision)
    grouped: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    invalid_records: list[dict[str, Any]] = []
    for record in records:
        key = _coverage_key(record)
        if key is None:
            invalid_records.append({"reason": "coverage record lacks decision_id/resource_address/change_action", "record": record})
            continue
        if decision is not None and key[0] != decision:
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


def validate_applicability(
    inventory: Inventory,
    coverage: CoverageResult,
    decision: str | None = None,
) -> ApplicabilityResult:
    invalid: list[dict[str, Any]] = []
    by_key: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    for record in coverage.records:
        key = _coverage_key(record)
        if key is not None:
            by_key.setdefault(key, []).append(record)
    for entry in inventory.entries:
        if entry.expected_outcome is None:
            continue
        for entry_decision in entry.decisions:
            if decision is not None and entry_decision != decision:
                continue
            key = (entry_decision, entry.address, entry.action)
            expected_outcome, expected_reason = _expected_outcome(entry, entry_decision)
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


@dataclass(frozen=True)
class PolicyOutcome:
    status: str
    raw_status: str | None
    violations: tuple[dict[str, Any], ...]
    coverage: tuple[dict[str, Any], ...]
    problems: tuple[str, ...]
    document: dict[str, Any] | None

    @property
    def structurally_valid(self) -> bool:
        return self.status in POLICY_STATUSES

    def as_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "raw_status": self.raw_status,
            "violations": list(self.violations),
            "coverage_count": len(self.coverage),
            "problems": list(self.problems),
            "raw_document": self.document,
        }


def validate_policy_document(document: Any, decision_id: str) -> PolicyOutcome:
    """Validate the raw OPA decision document for one decision.

    A missing document, wrong shape, unknown status or inconsistent status /
    violation combination becomes ``MISSING`` or ``MALFORMED`` and can never
    produce PASS.
    """
    if document is None:
        return PolicyOutcome("MISSING", None, (), (), ("decision document is missing",), None)
    if not isinstance(document, dict):
        return PolicyOutcome("MALFORMED", None, (), (), ("decision document is not an object",), None)
    problems: list[str] = []
    keys = set(document)
    missing = POLICY_DOCUMENT_KEYS - keys
    extra = keys - POLICY_DOCUMENT_KEYS
    if missing:
        problems.append(f"decision document is missing fields: {', '.join(sorted(missing))}")
    if extra:
        problems.append(f"decision document has unexpected fields: {', '.join(sorted(extra))}")
    status = document.get("status")
    if status not in POLICY_STATUSES:
        problems.append(f"decision status is missing or unknown: {status!r}")
    violations_raw = document.get("violations")
    coverage_raw = document.get("coverage")
    for name, value in (("violations", violations_raw), ("coverage", coverage_raw)):
        if not isinstance(value, list):
            problems.append(f"decision document {name} is not a list")
    if not isinstance(document.get("incomplete"), list):
        problems.append("decision document incomplete is not a list")
    if not isinstance(document.get("input_errors"), list):
        problems.append("decision document input_errors is not a list")
    if problems:
        return PolicyOutcome("MALFORMED", status if isinstance(status, str) else None, (), (), tuple(problems), document)

    violations: list[dict[str, Any]] = []
    for index, violation in enumerate(violations_raw):
        if not isinstance(violation, dict):
            return PolicyOutcome("MALFORMED", status, (), (), (f"violation {index} is not an object",), document)
        if violation.get("decision_id") != decision_id:
            return PolicyOutcome("MALFORMED", status, (), (), (f"violation {index} has the wrong decision_id",), document)
        if not isinstance(violation.get("resource_address"), str):
            return PolicyOutcome("MALFORMED", status, (), (), (f"violation {index} lacks resource_address",), document)
        if violation.get("change_action") not in {"create", "update", "replace"}:
            return PolicyOutcome("MALFORMED", status, (), (), (f"violation {index} has an invalid change_action",), document)
        if not isinstance(violation.get("reason"), str):
            return PolicyOutcome("MALFORMED", status, (), (), (f"violation {index} lacks reason",), document)
        violations.append(violation)

    if status == "BLOCK" and not violations:
        return PolicyOutcome("MALFORMED", status, (), (), ("status BLOCK has no violations",), document)
    if status != "BLOCK" and violations:
        return PolicyOutcome("MALFORMED", status, (), (), ("non-BLOCK status carries violations",), document)

    coverage = tuple(record for record in coverage_raw if isinstance(record, dict))
    if len(coverage) != len(coverage_raw):
        return PolicyOutcome("MALFORMED", status, tuple(violations), (), ("coverage contains a non-object record",), document)
    return PolicyOutcome(status, status, tuple(violations), coverage, (), document)


@dataclass(frozen=True)
class VerificationResult:
    verified: bool
    problems: tuple[str, ...]
    checks: dict[str, str]

    def as_dict(self) -> dict[str, Any]:
        return {
            "verified": self.verified,
            "problems": list(self.problems),
            "checks": dict(self.checks),
        }


def _same_path(value: Any, expected: Path) -> bool:
    if not isinstance(value, str) or not value:
        return False
    try:
        return Path(value).resolve() == Path(expected).resolve()
    except OSError:
        return Path(value) == Path(expected)


def _parse_utc(value: Any) -> dt.datetime | None:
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


def _decision_from_stdout(stdout: bytes) -> Any:
    payload = json.loads(stdout.decode("utf-8"))
    result = payload.get("result")
    if not isinstance(result, list) or len(result) != 1:
        raise ValueError("OPA output must contain exactly one result")
    expressions = result[0].get("expressions")
    if not isinstance(expressions, list) or len(expressions) != 1:
        raise ValueError("OPA output must contain exactly one expression")
    return expressions[0].get("value")


def policy_sources(policy_dir: Path) -> list[Path]:
    return sorted(
        p for p in Path(policy_dir).rglob("*") if p.is_file() and p.suffix == ".rego"
    )


def expected_argv(
    *,
    opa: Path,
    policy_dir: Path,
    exclusions: Path,
    capabilities: Path,
    plan: Path,
    entrypoint: str,
) -> list[str]:
    argv = [
        str(Path(opa).resolve()),
        "eval",
        "--format=json",
        "--capabilities",
        str(Path(capabilities).resolve()),
    ]
    for source in policy_sources(Path(policy_dir).resolve()):
        argv.extend(["--data", str(source)])
    argv.extend(
        [
            "--data",
            str(Path(exclusions).resolve()),
            "--input",
            str(Path(plan).resolve()),
            entrypoint,
        ]
    )
    return argv


def verify_execution(
    execution: Any,
    *,
    input_path: Path,
    policy_dir: Path,
    exclusions_path: Path,
    capabilities_path: Path,
    opa_path: Path,
    harness_path: Path,
    entrypoint: str,
    entrypoint_source: Path,
    decision: Any,
    decision_schema_valid: bool,
    decision_status: str,
    stdout_path: Path | None,
    stderr_path: Path | None,
    require_isolation: bool,
    expected_isolation_mode: str | None,
) -> VerificationResult:
    problems: list[str] = []
    checks: dict[str, str] = {}

    def check(name: str, ok: bool, problem: str) -> None:
        checks[name] = "match" if ok else "mismatch"
        if not ok:
            problems.append(problem)

    if not isinstance(execution, dict):
        return VerificationResult(False, ("execution record is not an object",), {})
    check("capture", execution.get("capture") == "direct", "capture is not direct")
    check(
        "trust_assumption",
        execution.get("trust_assumption") == TRUST_ASSUMPTION,
        "trust_assumption is missing or wrong",
    )

    required_strings = (
        "harness_sha256",
        "cwd",
        "input_path",
        "policy_bundle_path",
        "opa_path",
        "entrypoint",
        "started_at",
        "finished_at",
        "stdout_sha256",
        "stderr_sha256",
        "decision_sha256",
        "network_isolation",
    )
    for field in required_strings:
        check(f"{field}_present", isinstance(execution.get(field), str) and bool(execution.get(field)), f"missing field: {field}")

    hash_fields = (
        "harness_sha256",
        "input_sha256_before",
        "policy_bundle_sha256_before",
        "policy_entrypoint_sha256",
        "capabilities_sha256",
        "exclusions_sha256",
        "opa_sha256",
        "stdout_sha256",
        "stderr_sha256",
        "decision_sha256",
    )
    for field in hash_fields:
        check(f"{field}_digest", is_digest(execution.get(field)), f"missing or placeholder digest: {field}")

    argv = execution.get("argv")
    expected = expected_argv(
        opa=opa_path,
        policy_dir=policy_dir,
        exclusions=exclusions_path,
        capabilities=capabilities_path,
        plan=input_path,
        entrypoint=entrypoint,
    )
    check("argv", argv == expected, "argv does not match the exact expected invocation")
    check("entrypoint", execution.get("entrypoint") == entrypoint, "entrypoint does not match the invocation")
    check("input_path", _same_path(execution.get("input_path"), input_path), "input_path does not match the evaluated input")
    check(
        "policy_bundle_path",
        _same_path(execution.get("policy_bundle_path"), policy_dir),
        "policy_bundle_path does not match the loaded policy",
    )
    check("opa_path", _same_path(execution.get("opa_path"), opa_path), "opa_path does not match the loaded binary")

    check("harness_sha256", execution.get("harness_sha256") == sha256_file(harness_path), "harness hash mismatch")
    check("input_sha256_before", execution.get("input_sha256_before") == sha256_file(input_path), "input hash mismatch")
    check(
        "policy_bundle_sha256_before",
        execution.get("policy_bundle_sha256_before") == policy_bundle_digest(policy_dir),
        "policy bundle hash mismatch",
    )
    check(
        "policy_entrypoint_sha256",
        execution.get("policy_entrypoint_sha256") == sha256_file(entrypoint_source),
        "policy entrypoint source hash mismatch",
    )
    check(
        "capabilities_sha256",
        execution.get("capabilities_sha256") == sha256_file(capabilities_path),
        "capabilities hash mismatch",
    )
    check(
        "exclusions_sha256",
        execution.get("exclusions_sha256") == sha256_file(exclusions_path),
        "exclusions manifest hash mismatch",
    )
    check("opa_sha256", execution.get("opa_sha256") == sha256_file(opa_path), "OPA binary hash mismatch")

    exit_code = execution.get("exit_code")
    check("exit_code", type(exit_code) is int and exit_code == 0, "exit_code is not zero")
    check("signal_present", "signal" in execution, "signal field is missing")
    check("signal", execution.get("signal") is None, "signal is present")
    check("decision_error_present", "decision_error" in execution, "decision_error field is missing")
    check("decision_error", execution.get("decision_error") is None, "decision_error is present")

    started = _parse_utc(execution.get("started_at"))
    finished = _parse_utc(execution.get("finished_at"))
    check("timestamps", started is not None and finished is not None and started <= finished, "timestamps are missing, not UTC, or not ordered")

    if decision is None:
        problems.append("decision output is missing")
        checks["decision"] = "missing"
    else:
        check(
            "decision_sha256",
            execution.get("decision_sha256") == sha256_bytes(canonical_json(decision).encode("utf-8")),
            "decision hash mismatch",
        )
    check(
        "decision_schema",
        decision_schema_valid,
        "decision schema is invalid or incomplete",
    )
    check(
        "decision_status",
        decision_status in POLICY_STATUSES,
        f"decision status is invalid: {decision_status!r}",
    )

    if stdout_path is not None:
        data = stdout_path.read_bytes()
        check("stdout_sha256", execution.get("stdout_sha256") == sha256_bytes(data), "stdout hash mismatch")
        check("stdout_bytes", execution.get("stdout_bytes") == len(data), "stdout byte length mismatch")
        try:
            parsed = _decision_from_stdout(data)
        except (ValueError, json.JSONDecodeError) as exc:
            problems.append(f"stdout does not contain a single decision output: {exc}")
            checks["stdout_decision"] = "mismatch"
        else:
            check("stdout_decision", parsed == decision, "stdout decision does not match capture")
    else:
        problems.append("stdout capture path is missing")
        checks["stdout_sha256"] = "missing"

    if stderr_path is not None:
        data = stderr_path.read_bytes()
        check("stderr_sha256", execution.get("stderr_sha256") == sha256_bytes(data), "stderr hash mismatch")
        check("stderr_bytes", execution.get("stderr_bytes") == len(data), "stderr byte length mismatch")
    else:
        problems.append("stderr capture path is missing")
        checks["stderr_sha256"] = "missing"

    if require_isolation:
        check(
            "network_isolation",
            execution.get("network_isolation") == expected_isolation_mode,
            "network isolation mode is not the verified mode",
        )
        check("isolation_verified", execution.get("isolation_verified") is True, "network isolation is not verified")
        probe = execution.get("isolation_probe")
        check(
            "isolation_probe",
            isinstance(probe, dict)
            and str(probe.get("dns", "")).startswith("blocked:")
            and str(probe.get("tcp", "")).startswith("blocked:"),
            "network isolation probe did not show DNS and TCP blocked",
        )

    return VerificationResult(not problems, tuple(problems), checks)


def execution_claim(execution: Any, verification: VerificationResult | None) -> str:
    """Return an execution claim only from an explicit verified result."""
    if not isinstance(verification, VerificationResult) or not verification.verified:
        return "no_observation"
    if not isinstance(execution, dict) or execution.get("capture") != "direct":
        return "no_observation"
    return "execution_observed"


def classify(
    *,
    inventory: Inventory,
    coverage: CoverageResult,
    applicability: ApplicabilityResult,
    violations: list[Any] | tuple[Any, ...],
    binding_status: str,
    plan_provenance_class: str,
    plan_provenance_valid: bool,
    execution_verified: bool,
    policy_status: str,
    subject_status: str,
    config_integrity: str,
) -> str:
    """Fail-closed final classification.

    There are deliberately no defaults for execution validity, subject status
    or config integrity. A caller must pass an explicit result of the
    verification path.
    """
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
    if plan_provenance_class != "toolchain_generated" or not plan_provenance_valid:
        return "UNEVALUATED"
    if binding_status != "valid":
        return "NO_VERIFIED_PASS"
    if subject_status != "verified":
        return "NO_VERIFIED_PASS"
    return "PASS"


def verified_policy_status(
    *,
    inventory: Inventory,
    coverage: CoverageResult,
    applicability: ApplicabilityResult,
    policy_outcome: PolicyOutcome,
) -> str:
    """Independently verified policy-level status before evidence gates.

    This is not the final classification. It answers only whether the policy
    document and the adapter's independent inventory checks support PASS/BLOCK/
    UNEVALUATED for the evaluated changes.
    """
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


def aggregate_policy_classification(statuses: Iterable[str]) -> str:
    values = list(statuses)
    if not values:
        return "UNEVALUATED"
    if "BLOCK" in values:
        return "BLOCK"
    if any(status != "PASS" for status in values):
        return "UNEVALUATED"
    return "PASS"


def aggregate_case_classification(classifications: Iterable[str]) -> str:
    values = list(classifications)
    if not values:
        return "UNEVALUATED"
    if "REJECT_EVIDENCE" in values:
        return "REJECT_EVIDENCE"
    if "BLOCK" in values:
        return "BLOCK"
    if "UNEVALUATED" in values:
        return "UNEVALUATED"
    if "NO_VERIFIED_PASS" in values:
        return "NO_VERIFIED_PASS"
    if all(value == "PASS" for value in values):
        return "PASS"
    return "UNEVALUATED"


def build_evidence(
    *,
    plan: Any,
    inventory: Inventory,
    coverage: CoverageResult,
    applicability: ApplicabilityResult,
    execution: Any,
    execution_verification: VerificationResult,
    control: dict[str, Any],
    plan_provenance: dict[str, Any],
    provenance_verification: dict[str, Any],
    subject: dict[str, Any],
    decision: dict[str, Any],
    rule: dict[str, Any],
    decision_policy_binding: dict[str, Any],
    policy_outcome: PolicyOutcome,
    verified_policy_status: str,
    classification: str,
    config_integrity: dict[str, Any],
    isolation: dict[str, Any],
    fault_injection: dict[str, Any] | None = None,
) -> dict[str, Any]:
    claim = execution_claim(execution, execution_verification)
    evidence: dict[str, Any] = {
        "schema": "mneme.inf-e1.evidence/v0",
        "claim": claim,
        "trust_assumption": TRUST_ASSUMPTION,
        "execution": (
            execution
            if isinstance(execution, dict)
            else {"capture": "absent", "reason": "no execution record"}
        ),
        "execution_verification": execution_verification.as_dict(),
        "control": control,
        "config_integrity": config_integrity,
        "isolation": isolation,
        "plan_provenance": plan_provenance,
        "provenance_verification": provenance_verification,
        "subject": subject,
        "decision": decision,
        "rule": rule,
        "decision_policy_binding": decision_policy_binding,
        "policy_outcome": {
            **policy_outcome.as_dict(),
            "verified_status": verified_policy_status,
        },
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
        "verified_outcome": {
            "classification": classification,
            "violations": list(policy_outcome.violations),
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
                if coverage.status == "complete" and applicability.status == "valid"
                else "missing"
            ),
            "outcome": (
                "partial" if classification in {"PASS", "BLOCK"} else "missing"
            ),
            "overall": claim,
        },
    }
    return evidence
