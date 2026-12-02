"""Run the frozen Phase 0 matrix against the pinned policy and harness.

The matrix runner never assigns a classification. Every E5/E6/E7/E9/E10 row is
a genuine fault injection into the production validation path:

* E5 injects an undefined or malformed OPA result through the real harness and
  decision-document validator;
* E6 injects missing, inactive or substituted decision/policy bindings through
  the real binding validator;
* E7 injects a stale plan hash or a mismatched subject head through the real
  provenance and subject checks;
* E9 presents a hash-only record to the real execution verifier;
* E10 presents a record with a tampered input, policy, binary or placeholder
  hash to the real execution verifier.

Final mode fails closed unless the binding is approved by an external owner
document naming the exact implementation revision, configuration-lock digest,
policy digest and three decision tuples; the revision record verifies a clean,
read-only snapshot of that exact revision; and a measured
``docker --network none`` isolation record is present. Development mode is not
final evidence.
"""
from __future__ import annotations

import argparse
import copy
import json
import shutil
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from adapter.adapter import (
    aggregate_case_classification,
    aggregate_policy_classification,
    build_evidence,
    build_inventory,
    classify,
    load_exclusions,
    load_json,
    policy_bundle_digest,
    sha256_bytes,
    sha256_file,
    validate_applicability,
    validate_coverage,
    validate_policy_document,
    verified_policy_status,
    verify_execution,
    write_json,
)
from adapter.approval import validate_owner_approval
from adapter.binding import (
    BindingSetResult,
    binding_id_of,
    load_binding_set,
    load_policy_manifest,
    parse_rfc3339,
    resolve_canonical_decision,
    verify_manifest,
)
from adapter.integrity import (
    opa_expected_sha256,
    verify_config,
    verify_fixture_provenance,
    verify_toolchain,
)
from adapter.isolation import (
    MODE_CONTAINER_NONE,
    MODE_NATIVE_UNVERIFIED,
    load_isolation_record,
    probe_network,
    unverified_record,
)
from adapter.revision import snapshot_digest, verify_revision_record
from harness.run_opa import HarnessViolation
from harness.run_opa import run as run_opa

ROOT = Path(__file__).resolve().parent
EXPECTED_DECISIONS = ("INF-001", "INF-002", "INF-003")
EXTRA_FIXTURES = {
    "U3": "fixtures/description-update-public-ssh.plan.json",
    "U5": "fixtures/replace-to-public-ssh.plan.json",
}
FAULT_CASES = {"E5", "E6", "E7", "E9", "E10"}
FAULT_KINDS = {"harness", "adapter", "evidence"}


def platform_key() -> str:
    if sys.platform.startswith("win"):
        return "windows_amd64"
    if sys.platform.startswith("linux"):
        return "linux_amd64"
    return "unknown"


def entrypoint_id(query: str) -> str:
    return query.removeprefix("data.").replace(".", "/")


def load_provenance(path: Path) -> dict[str, dict[str, Any]]:
    data = load_json(path)
    return {entry["fixture"]: entry for entry in data.get("fixtures", [])}


@dataclass
class VariantSpec:
    name: str
    fault: dict[str, Any] | None = None
    plan_path: Path | None = None
    relative_fixture: str | None = None
    provenance_entry: dict[str, Any] | None = None
    policy_dir: Path | None = None
    entrypoints: dict[str, str] | None = None
    entrypoint_sources: dict[str, Path] | None = None
    bindings: BindingSetResult | None = None
    memory: dict[str, Any] | None = None
    expected_revision: str | None = None
    revision_record: dict[str, Any] | None = None
    execution_transform: Callable[[dict[str, Any], Any, Path], dict[str, Any]] | None = None
    expected_policy_digest: str | None = None


@dataclass
class BaseCase:
    case_id: str
    plan_path: Path
    relative_fixture: str
    provenance_entry: dict[str, Any]
    policy_dir: Path
    exclusions_path: Path
    capabilities_path: Path
    entrypoints: dict[str, str]
    entrypoint_sources: dict[str, Path]
    bindings: BindingSetResult
    memory: dict[str, Any]
    expected_revision: str | None
    revision_record: dict[str, Any] | None


@dataclass
class RunConfig:
    integrity: Any
    toolchain_observed: dict[str, Any]
    subject: dict[str, Any]
    owner_approval: dict[str, Any]


def make_subject(
    *,
    repository: str,
    base_sha: str,
    revision_verification: Any,
    plan_hash: str,
    expected_plan_hash: str | None,
    fault: dict[str, Any] | None,
) -> dict[str, Any]:
    return {
        "repository": repository,
        "base_sha": base_sha,
        "expected_revision": revision_verification.expected_revision,
        "observed_revision": revision_verification.observed_revision,
        "revision_status": revision_verification.status,
        "revision_verified": revision_verification.verified,
        "snapshot_sha256": revision_verification.snapshot_sha256,
        "snapshot_clean": revision_verification.clean,
        "snapshot_read_only": revision_verification.read_only,
        "commit_timestamp": revision_verification.commit_timestamp,
        "revision_problems": list(revision_verification.problems),
        "plan_json_sha256": plan_hash,
        "expected_plan_sha256": expected_plan_hash,
        "opa_input_sha256": plan_hash,
        "resource_address": "*",
        "synthetic_subject": bool(fault and fault.get("synthetic_subject")),
    }


def build_control(
    *,
    toolchain_lock: dict[str, Any],
    config: Any,
    opa: Path,
    policy_digest: str,
    invoked_policy_digest: str,
) -> dict[str, Any]:
    return {
        "kind": "external_opa",
        "opa_sha256": sha256_file(opa),
        "opa_version": config.toolchain_observed.get("opa_version"),
        "policy_bundle_sha256": policy_digest,
        "invoked_policy_bundle_sha256": invoked_policy_digest,
        "policy_manifest_sha256": config.integrity.computed["policy_manifest_sha256"],
        "capabilities_sha256": config.integrity.computed["capabilities_sha256"],
        "exclusions_sha256": config.integrity.computed["exclusions_sha256"],
        "terraform_version": toolchain_lock["terraform"]["version"],
        "provider_lock_sha256": toolchain_lock["aws_provider"]["lock_file_sha256"],
        "adapter_sha256": sha256_file(ROOT / "adapter" / "adapter.py"),
        "binding_sha256": sha256_file(ROOT / "adapter" / "binding.py"),
        "integrity_sha256": sha256_file(ROOT / "adapter" / "integrity.py"),
        "harness_sha256": sha256_file(ROOT / "harness" / "run_opa.py"),
    }


def run_variant(
    *,
    base: BaseCase,
    spec: VariantSpec,
    output: Path,
    opa: Path,
    toolchain_lock: dict[str, Any],
    config: Any,
    isolation: dict[str, Any],
    expected_policy_digest: str,
    require_isolation: bool,
) -> dict[str, Any]:
    plan_path = spec.plan_path or base.plan_path
    relative_fixture = spec.relative_fixture or base.relative_fixture
    provenance_entry = spec.provenance_entry or base.provenance_entry
    policy_dir = spec.policy_dir or base.policy_dir
    bindings = spec.bindings or base.bindings
    memory = spec.memory or base.memory
    entrypoints = spec.entrypoints or base.entrypoints
    entrypoint_sources = spec.entrypoint_sources or base.entrypoint_sources
    expected_revision = (
        spec.expected_revision
        if spec.expected_revision is not None
        else base.expected_revision
    )
    revision_record = (
        spec.revision_record
        if spec.revision_record is not None
        else base.revision_record
    )
    revision_verification = verify_revision_record(
        revision_record,
        expected_revision=expected_revision,
        snapshot_root=ROOT,
        require_read_only=require_isolation,
    )
    subject_status = (
        "verified"
        if revision_verification.verified
        else (
            "mismatch"
            if revision_verification.status
            in {"mismatch", "dirty", "snapshot_mismatch", "invalid"}
            else "unverified"
        )
    )

    plan = load_json(plan_path)
    inventory = build_inventory(plan, load_exclusions(base.exclusions_path))
    provenance_verification = verify_fixture_provenance(
        plan_path=plan_path,
        relative_fixture=relative_fixture,
        provenance=provenance_entry,
        toolchain_lock=toolchain_lock,
        phase0_root=ROOT,
    )
    if not provenance_verification.valid:
        subject_status = "mismatch"

    plan_hash = sha256_file(plan_path)
    subject = make_subject(
        repository=config.subject["repository"],
        base_sha=config.subject["base_sha"],
        revision_verification=revision_verification,
        plan_hash=plan_hash,
        expected_plan_hash=provenance_entry.get("fixture_sha256"),
        fault=spec.fault,
    )
    subject["status"] = subject_status
    if policy_dir == base.policy_dir:
        expected_invoked_digest = expected_policy_digest
    else:
        expected_invoked_digest = (
            spec.expected_policy_digest or policy_bundle_digest(policy_dir)
        )
    control = build_control(
        toolchain_lock=toolchain_lock,
        config=config,
        opa=opa,
        policy_digest=expected_policy_digest,
        invoked_policy_digest=expected_invoked_digest,
    )

    decision_results: dict[str, Any] = {}
    for decision in EXPECTED_DECISIONS:
        run_dir = output / "runs" / base.case_id / spec.name / decision
        if run_dir.exists():
            shutil.rmtree(run_dir)
        query = entrypoints[decision]
        execution = run_opa(
            opa=opa,
            policy_dir=policy_dir,
            exclusions=base.exclusions_path,
            capabilities=base.capabilities_path,
            plan=plan_path,
            entrypoint=query,
            entrypoint_source=entrypoint_sources[decision],
            output_dir=run_dir,
            expected_opa_sha256=opa_expected_sha256(toolchain_lock, platform_key()),
            expected_policy_digest=expected_invoked_digest,
            expected_capabilities_sha256=config.integrity.computed["capabilities_sha256"],
            expected_exclusions_sha256=config.integrity.computed["exclusions_sha256"],
            isolation=isolation,
        )
        decision_path = run_dir / "decision.json"
        decision_doc = load_json(decision_path) if decision_path.is_file() else None
        policy_outcome = validate_policy_document(decision_doc, decision)
        presented_execution = execution
        if spec.execution_transform is not None:
            presented_execution = spec.execution_transform(execution, decision_doc, run_dir)
            (run_dir / "presented_execution.json").write_text(
                json.dumps(presented_execution, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
                newline="\n",
            )
        verification = verify_execution(
            presented_execution,
            input_path=plan_path,
            policy_dir=policy_dir,
            exclusions_path=base.exclusions_path,
            capabilities_path=base.capabilities_path,
            opa_path=opa,
            harness_path=ROOT / "harness" / "run_opa.py",
            entrypoint=query,
            entrypoint_source=entrypoint_sources[decision],
            decision=decision_doc,
            decision_schema_valid=policy_outcome.structurally_valid,
            decision_status=policy_outcome.status,
            stdout_path=run_dir / "stdout.txt",
            stderr_path=run_dir / "stderr.txt",
            require_isolation=require_isolation,
            expected_isolation_mode=isolation.get("mode") if require_isolation else None,
        )
        decision_coverage = validate_coverage(inventory, policy_outcome.coverage, decision=decision)
        decision_applicability = validate_applicability(
            inventory, decision_coverage, decision=decision
        )
        binding_resolution = bindings.decisions[decision]
        binding_payload = binding_resolution.as_dict()
        binding_payload["set_status"] = bindings.set_status
        binding_payload["set_document_sha256"] = bindings.document_sha256
        binding_payload["approval_evidence"] = config.owner_approval
        canonical = resolve_canonical_decision(memory, decision)
        policy_verified = verified_policy_status(
            inventory=inventory,
            coverage=decision_coverage,
            applicability=decision_applicability,
            policy_outcome=policy_outcome,
        )
        final = classify(
            inventory=inventory,
            coverage=decision_coverage,
            applicability=decision_applicability,
            violations=policy_outcome.violations,
            binding_status=binding_resolution.status,
            plan_provenance_class=provenance_entry.get("class", "unknown"),
            plan_provenance_valid=provenance_verification.valid,
            execution_verified=verification.verified,
            policy_status=policy_outcome.status,
            subject_status=subject_status,
            config_integrity="valid" if config.integrity.valid else "invalid",
        )
        evidence = build_evidence(
            plan=plan,
            inventory=inventory,
            coverage=decision_coverage,
            applicability=decision_applicability,
            execution=presented_execution,
            execution_verification=verification,
            control=control,
            plan_provenance=provenance_entry,
            provenance_verification=provenance_verification.as_dict(),
            subject=subject,
            decision={
                "decision_id": decision,
                "decision_version_id": canonical.active_version_id,
                "content_digest": canonical.content_digest,
                "resolved": canonical.resolved,
                "problems": list(canonical.problems),
            },
            rule={
                "kind": "external_opa",
                "external_rule_id": entrypoint_id(query),
                "canonical_rule_id": None,
            },
            decision_policy_binding=binding_payload,
            policy_outcome=policy_outcome,
            verified_policy_status=policy_verified,
            classification=final,
            config_integrity=config.integrity.as_dict(),
            isolation=isolation,
            fault_injection=spec.fault,
        )
        write_json(run_dir / "evidence.json", evidence)
        decision_results[decision] = {
            "decision_id": decision,
            "entrypoint": query,
            "policy_status": policy_outcome.status,
            "raw_policy_status": policy_outcome.raw_status,
            "verified_policy_status": policy_verified,
            "policy_problems": list(policy_outcome.problems),
            "coverage_status": decision_coverage.status,
            "applicability_status": decision_applicability.status,
            "execution_verified": verification.verified,
            "verification_problems": list(verification.problems),
            "binding_status": binding_resolution.status,
            "binding_reasons": list(binding_resolution.reasons),
            "final_classification": final,
            "violations": len(policy_outcome.violations),
        }

    statuses = [decision_results[d]["verified_policy_status"] for d in EXPECTED_DECISIONS]
    finals = [decision_results[d]["final_classification"] for d in EXPECTED_DECISIONS]
    return {
        "name": spec.name,
        "fault": spec.fault,
        "fixture": relative_fixture,
        "policy_classification": aggregate_policy_classification(statuses),
        "final_classification": aggregate_case_classification(finals),
        "binding_status": bindings.set_status,
        "subject": subject,
        "provenance_verification": provenance_verification.as_dict(),
        "decisions": decision_results,
    }


def make_base(
    *,
    case_id: str,
    fixture_name: str,
    provenance: dict[str, dict[str, Any]],
    manifest: dict[str, Any],
    bindings: BindingSetResult,
    memory: dict[str, Any],
    policy_dir: Path,
    exclusions_path: Path,
    capabilities_path: Path,
    expected_revision: str | None,
    revision_record: dict[str, Any] | None,
) -> BaseCase:
    plan_path = ROOT / fixture_name
    entrypoints = {
        decision: "data." + spec["entrypoint"].replace("/", ".")
        for decision, spec in manifest["decisions"].items()
    }
    entrypoint_sources = {
        decision: policy_dir / spec["source"]
        for decision, spec in manifest["decisions"].items()
    }
    return BaseCase(
        case_id=case_id,
        plan_path=plan_path,
        relative_fixture=fixture_name,
        provenance_entry=provenance[fixture_name],
        policy_dir=policy_dir,
        exclusions_path=exclusions_path,
        capabilities_path=capabilities_path,
        entrypoints=entrypoints,
        entrypoint_sources=entrypoint_sources,
        bindings=bindings,
        memory=memory,
        expected_revision=expected_revision,
        revision_record=revision_record,
    )


def load_bindings_for(
    *,
    path: Path,
    policy_dir: Path,
    memory: dict[str, Any],
    manifest: dict[str, Any],
    policy_digest: str,
    policy_frozen_at: Any,
) -> BindingSetResult:
    return load_binding_set(
        path,
        policy_dir=policy_dir,
        memory=memory,
        manifest=manifest,
        policy_digest=policy_digest,
        policy_frozen_at=policy_frozen_at,
    )


def create_malformed_policy(output: Path, source_policy_dir: Path) -> Path:
    fault_dir = output / "faults" / "e5-malformed" / "policy"
    if fault_dir.exists():
        shutil.rmtree(fault_dir)
    fault_dir.mkdir(parents=True)
    for source in sorted(source_policy_dir.glob("*.rego")):
        shutil.copyfile(source, fault_dir / source.name)
    (fault_dir / "malformed.rego").write_text(
        "package inf_e1.malformed\n"
        "\n"
        "import rego.v1\n"
        "\n"
        "decision := {\n"
        '\t"status": "MAYBE",\n'
        '\t"violations": [],\n'
        '\t"coverage": [],\n'
        '\t"incomplete": [],\n'
        '\t"input_errors": [],\n'
        "}\n",
        encoding="utf-8",
        newline="\n",
    )
    return fault_dir


def hash_only_execution(
    execution: dict[str, Any], decision: Any, run_dir: Path
) -> dict[str, Any]:
    return {
        "capture": "hash_only",
        "trust_assumption": execution.get("trust_assumption"),
        "harness_sha256": execution.get("harness_sha256"),
        "input_path": execution.get("input_path"),
        "input_sha256_before": execution.get("input_sha256_before"),
        "policy_bundle_path": execution.get("policy_bundle_path"),
        "policy_bundle_sha256_before": execution.get("policy_bundle_sha256_before"),
        "policy_entrypoint_sha256": execution.get("policy_entrypoint_sha256"),
        "capabilities_sha256": execution.get("capabilities_sha256"),
        "opa_path": execution.get("opa_path"),
        "opa_sha256": execution.get("opa_sha256"),
        "entrypoint": execution.get("entrypoint"),
        "stdout_sha256": execution.get("stdout_sha256"),
        "stdout_bytes": execution.get("stdout_bytes"),
        "stderr_sha256": execution.get("stderr_sha256"),
        "stderr_bytes": execution.get("stderr_bytes"),
        "decision_sha256": execution.get("decision_sha256"),
        "exit_code": 0,
        "network_isolation": execution.get("network_isolation"),
        "isolation_verified": execution.get("isolation_verified"),
        "isolation_probe": execution.get("isolation_probe"),
    }


def tamper(field: str, value: str) -> Callable[[dict[str, Any], Any, Path], dict[str, Any]]:
    def transform(execution: dict[str, Any], decision: Any, run_dir: Path) -> dict[str, Any]:
        record = copy.deepcopy(execution)
        record[field] = value
        return record

    return transform


def fault_specs(
    *,
    case_id: str,
    base: BaseCase,
    output: Path,
    manifest: dict[str, Any],
    memory: dict[str, Any],
    policy_digest: str,
    policy_frozen_at: Any,
    baseline_bindings_path: Path,
) -> list[VariantSpec]:
    if case_id == "E5":
        first = VariantSpec(
            name="undefined",
            fault={
                "kind": "undefined_policy_result",
                "target": "all",
                "production_path": "harness.run_opa.run -> adapter.adapter.validate_policy_document",
                "detail": "evaluated an undefined OPA entrypoint; OPA returned no decision",
            },
            entrypoints={
                decision: f"data.inf_e1.{manifest['decisions'][decision]['package'].split('.')[-1]}.missing"
                for decision in EXPECTED_DECISIONS
            },
            entrypoint_sources=base.entrypoint_sources,
        )
        fault_dir = create_malformed_policy(output, base.policy_dir)
        second = VariantSpec(
            name="malformed",
            fault={
                "kind": "malformed_policy_document",
                "target": "all",
                "production_path": "harness.run_opa.run -> adapter.adapter.validate_policy_document",
                "detail": "evaluated a deliberately malformed wrapper that returns status MAYBE",
            },
            policy_dir=fault_dir,
            expected_policy_digest=policy_bundle_digest(fault_dir),
            entrypoints={
                decision: "data.inf_e1.malformed.decision" for decision in EXPECTED_DECISIONS
            },
            entrypoint_sources={
                decision: fault_dir / "malformed.rego" for decision in EXPECTED_DECISIONS
            },
        )
        return [first, second]

    if case_id == "E6":
        candidate = load_json(baseline_bindings_path)
        missing = copy.deepcopy(candidate)
        missing["bindings"] = [
            binding
            for binding in missing.get("bindings", [])
            if binding.get("decision_id") != "INF-002"
        ]
        missing_path = output / "faults" / "e6-missing" / "bindings.json"
        write_json(missing_path, missing)

        inactive_memory = copy.deepcopy(memory)
        for row in inactive_memory.get("decision_index", {}).get("decisions", []):
            if row.get("decision_id") == "INF-002":
                row["lifecycle_status"] = "inactive"
        inactive_memory_path = output / "faults" / "e6-inactive" / "memory.json"
        write_json(inactive_memory_path, inactive_memory)

        substituted = copy.deepcopy(candidate)
        inf001_version = resolve_canonical_decision(memory, "INF-001").active_version_id
        for binding in substituted.get("bindings", []):
            if binding.get("decision_id") == "INF-002":
                binding["decision_version_id"] = inf001_version
                binding["binding_id"] = binding_id_of(
                    "INF-002",
                    str(inf001_version),
                    binding["external_policy_entrypoint"],
                    binding["policy_digest"],
                )
        substituted_path = output / "faults" / "e6-substituted" / "bindings.json"
        write_json(substituted_path, substituted)

        return [
            VariantSpec(
                name="missing",
                fault={
                    "kind": "missing_binding",
                    "target": "INF-002",
                    "production_path": "adapter.binding.load_binding_set",
                    "detail": "removed the INF-002 binding from the binding set",
                },
                bindings=load_bindings_for(
                    path=missing_path,
                    policy_dir=base.policy_dir,
                    memory=memory,
                    manifest=manifest,
                    policy_digest=policy_digest,
                    policy_frozen_at=policy_frozen_at,
                ),
            ),
            VariantSpec(
                name="inactive",
                fault={
                    "kind": "inactive_decision",
                    "target": "INF-002",
                    "production_path": "adapter.binding.resolve_canonical_decision",
                    "detail": "fixture memory marks INF-002 lifecycle_status inactive",
                },
                bindings=load_bindings_for(
                    path=baseline_bindings_path,
                    policy_dir=base.policy_dir,
                    memory=inactive_memory,
                    manifest=manifest,
                    policy_digest=policy_digest,
                    policy_frozen_at=policy_frozen_at,
                ),
                memory=inactive_memory,
            ),
            VariantSpec(
                name="substituted_version",
                fault={
                    "kind": "decision_version_substitution",
                    "target": "INF-002",
                    "production_path": "adapter.binding.load_binding_set",
                    "detail": "INF-002 binding points at the active INF-001 version with a recomputed binding_id",
                },
                bindings=load_bindings_for(
                    path=substituted_path,
                    policy_dir=base.policy_dir,
                    memory=memory,
                    manifest=manifest,
                    policy_digest=policy_digest,
                    policy_frozen_at=policy_frozen_at,
                ),
            ),
        ]

    if case_id == "E7":
        stale_dir = output / "faults" / "e7-stale"
        stale_dir.mkdir(parents=True, exist_ok=True)
        stale_plan = json.loads(base.plan_path.read_text(encoding="utf-8"))
        stale_plan["stale_marker"] = "plan bytes differ from the approved provenance hash"
        stale_path = stale_dir / base.plan_path.name
        stale_path.write_text(
            json.dumps(stale_plan, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        return [
            VariantSpec(
                name="revision_mismatch",
                fault={
                    "kind": "revision_mismatch",
                    "target": "all",
                    "production_path": "adapter.revision.verify_revision_record",
                    "detail": "revision record names a different revision from the expected one",
                    "synthetic_subject": True,
                },
                expected_revision="1" * 40,
                revision_record={
                    "schema": "mneme.inf-e1.revision-record/v0",
                    "phase": 0,
                    "revision": "f" * 40,
                    "clean": True,
                    "snapshot_sha256": snapshot_digest(ROOT),
                    "file_count": 1,
                    "commit_timestamp": "2026-12-01T00:00:00Z",
                    "read_only": True,
                    "source": "synthetic_fault_injection",
                },
            ),
            VariantSpec(
                name="stale_plan",
                fault={
                    "kind": "stale_plan_bytes",
                    "target": "all",
                    "production_path": "adapter.integrity.verify_fixture_provenance",
                    "detail": "evaluated plan bytes do not match the approved provenance hash",
                },
                plan_path=stale_path,
                relative_fixture=base.relative_fixture,
                provenance_entry=base.provenance_entry,
            ),
        ]

    if case_id == "E9":
        return [
            VariantSpec(
                name="hash_only",
                fault={
                    "kind": "hash_only_execution_record",
                    "target": "all",
                    "production_path": "adapter.adapter.verify_execution",
                    "detail": "presented correct hashes with capture=hash_only and no direct invocation fields",
                },
                execution_transform=hash_only_execution,
            )
        ]

    if case_id == "E10":
        return [
            VariantSpec(
                name="input_hash",
                fault={
                    "kind": "execution_input_hash_mismatch",
                    "target": "all",
                    "production_path": "adapter.adapter.verify_execution",
                    "detail": "execution input hash was replaced with a different valid digest",
                },
                execution_transform=tamper("input_sha256_before", sha256_bytes(b"different-input")),
            ),
            VariantSpec(
                name="policy_hash",
                fault={
                    "kind": "execution_policy_hash_mismatch",
                    "target": "all",
                    "production_path": "adapter.adapter.verify_execution",
                    "detail": "execution policy bundle hash was replaced with a different valid digest",
                },
                execution_transform=tamper(
                    "policy_bundle_sha256_before", sha256_bytes(b"different-policy")
                ),
            ),
            VariantSpec(
                name="opa_hash",
                fault={
                    "kind": "execution_opa_hash_mismatch",
                    "target": "all",
                    "production_path": "adapter.adapter.verify_execution",
                    "detail": "execution OPA binary hash was replaced with a different valid digest",
                },
                execution_transform=tamper("opa_sha256", sha256_bytes(b"different-binary")),
            ),
            VariantSpec(
                name="placeholder_hash",
                fault={
                    "kind": "execution_placeholder_hash",
                    "target": "all",
                    "production_path": "adapter.adapter.verify_execution",
                    "detail": "execution OPA hash was replaced with a 64-zero placeholder",
                },
                execution_transform=tamper("opa_sha256", "0" * 64),
            ),
        ]

    return [VariantSpec(name="base")]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--development", action="store_true")
    mode.add_argument("--final", action="store_true")
    ap.add_argument("--opa", type=Path, required=True)
    ap.add_argument("--policy", type=Path, default=ROOT / "policy")
    ap.add_argument("--fixtures", type=Path, default=ROOT / "fixtures")
    ap.add_argument("--expectations", type=Path, default=ROOT / "EXPECTATIONS.json")
    ap.add_argument("--provenance", type=Path, default=ROOT / "fixtures" / "PROVENANCE.json")
    ap.add_argument("--bindings", type=Path, default=ROOT / "policy" / "bindings" / "candidate.json")
    ap.add_argument("--memory", type=Path, default=ROOT / "fixture-memory" / "project_memory.json")
    ap.add_argument("--manifest", type=Path, default=ROOT / "policy" / "policy-manifest.json")
    ap.add_argument("--capabilities", type=Path, default=ROOT / "policy" / "capabilities.json")
    ap.add_argument("--config-lock", type=Path, default=ROOT / "experiment.lock.json")
    ap.add_argument("--toolchain-lock", type=Path, default=ROOT / "toolchain.lock.json")
    ap.add_argument("--exclusions", type=Path, default=ROOT / "fixtures" / "EXCLUSIONS.json")
    ap.add_argument("--terraform", type=Path)
    ap.add_argument("--provider-zip", type=Path)
    ap.add_argument("--expected-revision")
    ap.add_argument("--revision-record", type=Path)
    ap.add_argument("--owner-approval", type=Path)
    ap.add_argument("--isolation-record", type=Path)
    ap.add_argument("--require-isolation", action="store_true")
    ap.add_argument("--output", type=Path, default=ROOT / "evidence" / "phase0-run")
    args = ap.parse_args(argv)

    expectations = load_json(args.expectations)
    provenance_doc = load_json(args.provenance)
    provenance = load_provenance(args.provenance)
    manifest = load_policy_manifest(args.manifest)
    toolchain_lock = load_json(args.toolchain_lock)
    memory = load_json(args.memory)

    config_integrity = verify_config(
        config_lock_path=args.config_lock,
        policy_dir=args.policy,
        manifest_path=args.manifest,
        capabilities_path=args.capabilities,
        exclusions_path=args.exclusions,
        provenance_path=args.provenance,
        toolchain_lock_path=args.toolchain_lock,
        memory_path=args.memory,
        expectations_path=args.expectations,
        provenance_document=provenance_doc,
    )
    if not config_integrity.valid:
        print(json.dumps({
            "blocked": True,
            "reason": "configuration integrity check failed",
            "problems": list(config_integrity.problems),
        }, indent=2))
        return 2

    toolchain = verify_toolchain(
        opa_path=args.opa,
        lock_path=args.toolchain_lock,
        platform=platform_key(),
        terraform_path=args.terraform,
        provider_zip=args.provider_zip,
        provider_lock_path=ROOT / "terraform" / ".terraform.lock.hcl",
    )
    if not toolchain.valid:
        print(json.dumps({
            "blocked": True,
            "reason": "toolchain hash check failed",
            "problems": list(toolchain.problems),
        }, indent=2))
        return 2

    manifest_problems = verify_manifest(args.policy, manifest)
    if manifest_problems:
        print(json.dumps({
            "blocked": True,
            "reason": "policy entrypoint manifest check failed",
            "problems": manifest_problems,
        }, indent=2))
        return 2

    fixture_problems: list[str] = []
    for entry in provenance_doc.get("fixtures", []):
        fixture_path = ROOT / entry["fixture"]
        if not fixture_path.is_file():
            fixture_problems.append(f"fixture is missing: {entry['fixture']}")
        elif sha256_file(fixture_path) != entry.get("fixture_sha256"):
            fixture_problems.append(
                f"fixture hash does not match provenance: {entry['fixture']}"
            )
    if fixture_problems:
        print(json.dumps({
            "blocked": True,
            "reason": "fixture provenance hash check failed",
            "problems": fixture_problems,
        }, indent=2))
        return 2

    policy_digest = config_integrity.computed["policy_bundle_sha256"]
    policy_frozen_at = parse_rfc3339(config_integrity.expected.get("policy_frozen_at"))
    revision_record = (
        load_json(args.revision_record) if args.revision_record is not None else None
    )
    revision_verification = verify_revision_record(
        revision_record,
        expected_revision=args.expected_revision,
        snapshot_root=ROOT,
        require_read_only=args.final,
    )

    candidate_document = load_json(args.bindings)
    config_lock_sha256 = sha256_file(args.config_lock)
    approval_validation = None
    approval_inside_snapshot = False
    if args.owner_approval is not None:
        try:
            approval_inside_snapshot = Path(args.owner_approval).resolve().is_relative_to(
                ROOT.resolve()
            )
        except OSError:
            approval_inside_snapshot = False
        approval_validation = validate_owner_approval(
            approval_path=args.owner_approval,
            candidate_document=candidate_document,
            policy_digest=policy_digest,
            config_lock_sha256=config_lock_sha256,
            implementation_revision=revision_verification.observed_revision,
            commit_timestamp=revision_verification.commit_timestamp,
            policy_frozen_at=config_integrity.expected.get("policy_frozen_at"),
        )

    derived_binding_path = None
    binding_source = "candidate_unbound"
    if (
        approval_validation is not None
        and approval_validation.valid
        and approval_validation.binding_document is not None
        and not approval_inside_snapshot
    ):
        args.output.mkdir(parents=True, exist_ok=True)
        derived_binding_path = args.output / "bindings" / "approved-binding-set.json"
        write_json(derived_binding_path, approval_validation.binding_document)
        binding_source = "external_owner_approval"
    bindings = load_binding_set(
        derived_binding_path or args.bindings,
        policy_dir=args.policy,
        memory=memory,
        manifest=manifest,
        policy_digest=policy_digest,
        policy_frozen_at=policy_frozen_at,
    )

    subject = {
        "repository": config_integrity.expected.get("subject", {}).get("repository"),
        "base_sha": config_integrity.expected.get("subject", {}).get("base_sha"),
    }
    owner_approval_summary = (
        approval_validation.as_dict()
        if approval_validation is not None
        else {
            "valid": False,
            "structural_validation": "not_supplied",
            "human_approval_source": "none",
            "human_approval_authenticated": False,
            "reviewer_confirmation_required": True,
            "status": "not_supplied",
        }
    )
    run_config = RunConfig(
        integrity=config_integrity,
        toolchain_observed=toolchain.observed,
        subject=subject,
        owner_approval=owner_approval_summary,
    )

    isolation_lock = config_integrity.expected.get("isolation", {})
    if args.isolation_record is not None:
        isolation_verification = load_isolation_record(
            args.isolation_record,
            expected_image=isolation_lock.get("container_image"),
            expected_opa_sha256=isolation_lock.get("opa_linux_amd64_sha256"),
            require=args.final,
        )
        isolation_record = isolation_verification.record
        isolation_mode = isolation_verification.mode
        record_verified = isolation_verification.verified
        isolation_problems = isolation_verification.problems
    else:
        isolation_record = unverified_record("no isolation record supplied")
        isolation_mode = MODE_NATIVE_UNVERIFIED
        record_verified = False
        isolation_problems = (
            ("no isolation record supplied for a final run",) if args.final else ()
        )

    live_probe = probe_network()
    isolation_verified = bool(
        record_verified
        and isolation_mode == MODE_CONTAINER_NONE
        and live_probe.get("blocked") is True
    )
    isolation = {
        "mode": isolation_mode,
        "verified": isolation_verified,
        "probe": live_probe,
        "record_probe": isolation_record.get("probe") if isinstance(isolation_record, dict) else None,
        "container_image": isolation_record.get("container_image") if isinstance(isolation_record, dict) else None,
        "execution_snapshot": isolation_record.get("execution_snapshot") if isinstance(isolation_record, dict) else None,
        "execution_snapshot_sha256": isolation_record.get("execution_snapshot_sha256") if isinstance(isolation_record, dict) else None,
        "implementation_revision": isolation_record.get("implementation_revision") if isinstance(isolation_record, dict) else None,
        "problems": list(isolation_problems),
    }
    require_isolation = bool(args.final or args.require_isolation)
    if require_isolation and not isolation_verified:
        isolation["problems"] = list(isolation["problems"]) + [
            "network isolation is not verified; final evidence is blocked"
        ]

    blockers: list[str] = []
    if not args.final:
        if bindings.set_status != "valid":
            blockers.append(f"development run: binding set status is {bindings.set_status!r}")
        if not isolation_verified:
            blockers.append("development run: OS-level network isolation is not verified")
        if approval_validation is not None and not approval_validation.valid:
            blockers.extend(
                f"development run owner approval: {problem}"
                for problem in approval_validation.problems
            )
    if args.final:
        if not args.expected_revision:
            blockers.append("a final run requires --expected-revision")
        if not revision_verification.verified:
            blockers.extend(
                f"revision verification: {problem}"
                for problem in revision_verification.problems
            )
        if args.owner_approval is None:
            blockers.append("a final run requires an external owner approval document")
        elif approval_validation is None or not approval_validation.valid:
            blockers.extend(
                f"owner approval: {problem}"
                for problem in (approval_validation.problems if approval_validation else ("not supplied",))
            )
        if approval_inside_snapshot:
            blockers.append(
                "owner approval evidence must be outside the implementation snapshot"
            )
        if args.terraform is None:
            blockers.append("a final run requires the approved Terraform binary for hash verification")
        if args.provider_zip is None:
            blockers.append("a final run requires the approved AWS provider archive for hash verification")
        if bindings.set_status != "valid":
            blockers.append(f"binding set status is {bindings.set_status!r}")
        if not isolation_verified:
            blockers.append("network isolation is not verified")
        if isolation.get("implementation_revision") != revision_verification.observed_revision:
            blockers.append("isolation record is not bound to the verified implementation revision")
        if isolation.get("execution_snapshot_sha256") != revision_verification.snapshot_sha256:
            blockers.append("isolation record is not bound to the verified execution snapshot")
        if blockers:
            print(json.dumps({
                "blocked": True,
                "phase0_pass": False,
                "reason": "final run preconditions are not satisfied",
                "blockers": blockers,
                "binding": bindings.as_dict(),
                "revision": revision_verification.as_dict(),
                "owner_approval": (
                    approval_validation.as_dict()
                    if approval_validation is not None
                    else {"status": "not_supplied"}
                ),
                "isolation": isolation,
            }, indent=2))
            return 2

    args.output.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, Any]] = []
    for case in expectations["cases"]:
        case_id = case["id"]
        expected = case["expected_classification"]
        test_kind = case.get("test_kind")
        fixture_name = case.get("fixture")
        if case_id in EXTRA_FIXTURES:
            fixture_name = EXTRA_FIXTURES[case_id]
        if fixture_name is None:
            fixture_name = "fixtures/compliant.plan.json"
        if fixture_name not in provenance:
            raise SystemExit(f"missing provenance for {fixture_name}")
        base = make_base(
            case_id=case_id,
            fixture_name=fixture_name,
            provenance=provenance,
            manifest=manifest,
            bindings=bindings,
            memory=memory,
            policy_dir=args.policy,
            exclusions_path=args.exclusions,
            capabilities_path=args.capabilities,
            expected_revision=args.expected_revision,
            revision_record=revision_record,
        )
        if case_id in FAULT_CASES:
            specs = fault_specs(
                case_id=case_id,
                base=base,
                output=args.output,
                manifest=manifest,
                memory=memory,
                policy_digest=policy_digest,
                policy_frozen_at=policy_frozen_at,
                baseline_bindings_path=derived_binding_path or args.bindings,
            )
        else:
            specs = [VariantSpec(name="base")]
        variant_results = []
        for spec in specs:
            try:
                variant_results.append(
                    run_variant(
                        base=base,
                        spec=spec,
                        output=args.output,
                        opa=args.opa,
                        toolchain_lock=toolchain_lock,
                        config=run_config,
                        isolation=isolation,
                        expected_policy_digest=policy_digest,
                        require_isolation=require_isolation,
                    )
                )
            except HarnessViolation as exc:
                print(json.dumps({
                    "blocked": True,
                    "reason": "approved input changed or did not match before execution",
                    "detail": str(exc),
                    "case_id": case_id,
                    "variant": spec.name,
                }, indent=2))
                return 2
        finals = [variant["final_classification"] for variant in variant_results]
        policy_values = [variant["policy_classification"] for variant in variant_results]
        case_final = aggregate_case_classification(finals)
        if test_kind in FAULT_KINDS:
            policy_match = None
        else:
            policy_match = all(value == expected for value in policy_values)
        if expected == "PASS" and args.development:
            final_match = all(
                variant["policy_classification"] == "PASS"
                and variant["final_classification"] in {"PASS", "NO_VERIFIED_PASS"}
                for variant in variant_results
            )
        else:
            final_match = all(
                variant["final_classification"] == expected for variant in variant_results
            )
        results.append({
            "case_id": case_id,
            "expected": expected,
            "test_kind": test_kind,
            "policy_match": policy_match,
            "final_match": final_match,
            "final_classification": case_final,
            "variants": variant_results,
        })

    passed = all(case["final_match"] for case in results)
    approval_valid = bool(approval_validation and approval_validation.valid)
    final_eligible = bool(
        args.final
        and bindings.set_status == "valid"
        and isolation_verified
        and revision_verification.verified
        and approval_valid
        and not approval_inside_snapshot
        and config_integrity.valid
        and toolchain.valid
    )
    binding_summary = bindings.as_dict()
    binding_summary["source"] = binding_source
    binding_summary["approval_document_sha256"] = (
        approval_validation.approval_sha256 if approval_validation else None
    )
    binding_summary["derived_document_sha256"] = (
        sha256_file(derived_binding_path) if derived_binding_path is not None else None
    )
    summary = {
        "schema": "mneme.inf-e1.phase0-run/v0",
        "phase": 0,
        "mode": "final" if args.final else "development",
        "development": bool(args.development),
        "phase0_pass": bool(args.final and passed and final_eligible),
        "final_eligible": final_eligible,
        "blockers": blockers,
        "policy_digest": policy_digest,
        "config_lock_sha256": config_lock_sha256,
        "config_integrity": config_integrity.as_dict(),
        "toolchain": {
            **toolchain.as_dict(),
            "platform": platform_key(),
            "terraform_lock_binary_sha256": toolchain_lock.get("terraform", {}).get("binary_sha256"),
        },
        "subject": {
            "repository": subject["repository"],
            "base_sha": subject["base_sha"],
            "expected_revision": revision_verification.expected_revision,
            "observed_revision": revision_verification.observed_revision,
            "revision_status": revision_verification.status,
            "revision_verified": revision_verification.verified,
            "snapshot_sha256": revision_verification.snapshot_sha256,
            "snapshot_clean": revision_verification.clean,
            "snapshot_read_only": revision_verification.read_only,
            "commit_timestamp": revision_verification.commit_timestamp,
            "revision_problems": list(revision_verification.problems),
        },
        "revision": revision_verification.as_dict(),
        "owner_approval": owner_approval_summary,
        "binding": binding_summary,
        "isolation": isolation,
        "results": results,
        "passed": passed,
    }
    write_json(args.output / "summary.json", summary)
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
