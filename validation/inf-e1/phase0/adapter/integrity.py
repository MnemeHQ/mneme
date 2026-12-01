"""Configuration, toolchain and fixture-provenance integrity enforcement.

This module does not merely record observed hashes. It compares every
evaluation-affecting input against the approved lock files and fails closed on
any mismatch, placeholder digest or missing field.
"""
from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from adapter.binding import parse_rfc3339
from adapter.primitives import (
    is_digest,
    load_json,
    policy_bundle_digest,
    sha256_file,
    sha256_json,
)

TOOLCHAIN_LOCK_SCHEMA = "mneme.inf-e1.toolchain-lock/v0"
CONFIG_LOCK_SCHEMA = "mneme.inf-e1.config-lock/v0"
PROVENANCE_SCHEMA = "mneme.inf-e1.plan-provenance/v0"

TOOLCHAIN_GENERATED = "toolchain_generated"
SYNTHETIC_FAULT = "synthetic_fault_injection"
SYNTHETIC_SKELETON = "synthetic_skeleton"
PROVENANCE_CLASSES = {TOOLCHAIN_GENERATED, SYNTHETIC_FAULT, SYNTHETIC_SKELETON}
DENIED_BUILTINS = {"http.send", "net.lookup_ip_addr", "opa.runtime"}


def verify_capabilities(path: Path) -> tuple[bool, tuple[str, ...]]:
    """Require the approved capability file to exclude network/env built-ins."""
    problems: list[str] = []
    try:
        document = load_json(path)
    except (OSError, ValueError) as exc:
        return False, (f"capabilities file unreadable: {exc}",)
    builtins = document.get("builtins")
    if not isinstance(builtins, list):
        return False, ("capabilities builtins is missing or not a list",)
    names = {
        entry.get("name")
        for entry in builtins
        if isinstance(entry, dict) and isinstance(entry.get("name"), str)
    }
    for denied in sorted(DENIED_BUILTINS):
        if denied in names:
            problems.append(f"capabilities still expose denied built-in {denied!r}")
    features = document.get("features")
    if not isinstance(features, list) or "rego_v1" not in features:
        problems.append("capabilities do not enable the rego_v1 feature required by the policy")
    return not problems, tuple(problems)


@dataclass(frozen=True)
class ToolchainVerification:
    valid: bool
    problems: tuple[str, ...]
    observed: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "problems": list(self.problems),
            "observed": self.observed,
        }


@dataclass(frozen=True)
class ConfigIntegrity:
    valid: bool
    problems: tuple[str, ...]
    computed: dict[str, Any]
    expected: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "problems": list(self.problems),
            "computed": self.computed,
            "expected": self.expected,
        }


@dataclass(frozen=True)
class ProvenanceVerification:
    valid: bool
    problems: tuple[str, ...]
    entry: dict[str, Any] | None

    def as_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "problems": list(self.problems),
            "entry": self.entry,
        }


def opa_expected_sha256(lock: Any, platform: str) -> str | None:
    if not isinstance(lock, dict):
        return None
    opa = lock.get("opa")
    if not isinstance(opa, dict):
        return None
    if platform == "windows_amd64":
        value = opa.get("sha256")
    elif platform == "linux_amd64":
        linux = opa.get("linux_amd64")
        value = linux.get("sha256") if isinstance(linux, dict) else None
    else:
        return None
    return value if is_digest(value) else None


def verify_toolchain(
    *,
    opa_path: Path,
    lock_path: Path,
    platform: str,
    terraform_path: Path | None = None,
    provider_zip: Path | None = None,
    provider_lock_path: Path | None = None,
    check_version: bool = True,
) -> ToolchainVerification:
    problems: list[str] = []
    observed: dict[str, Any] = {}
    try:
        lock = load_json(lock_path)
    except (OSError, ValueError) as exc:
        return ToolchainVerification(False, (f"toolchain lock unreadable: {exc}",), {})
    if lock.get("schema") != TOOLCHAIN_LOCK_SCHEMA:
        problems.append("toolchain lock schema is wrong")
    if lock.get("phase") != 0:
        problems.append("toolchain lock phase is not 0")

    expected_opa = opa_expected_sha256(lock, platform)
    if expected_opa is None:
        problems.append(f"approved OPA hash is missing for platform {platform!r}")
    actual_opa = sha256_file(opa_path) if Path(opa_path).is_file() else None
    observed["opa_sha256"] = actual_opa
    if actual_opa is None:
        problems.append("OPA binary is missing")
    elif expected_opa is not None and actual_opa != expected_opa:
        problems.append("OPA binary hash does not match the approved toolchain lock")

    if check_version and actual_opa is not None:
        try:
            proc = subprocess.run(
                [str(opa_path), "version"],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            problems.append(f"OPA version check failed: {exc}")
        else:
            first_line = proc.stdout.splitlines()[0] if proc.stdout.splitlines() else ""
            observed["opa_version"] = first_line.strip()
            expected_version = lock.get("opa", {}).get("version")
            if proc.returncode != 0 or first_line.strip() != f"Version: {expected_version}":
                problems.append("OPA version does not match the approved toolchain lock")

    if terraform_path is not None:
        terraform = lock.get("terraform", {})
        expected = (
            terraform.get("binary_sha256")
            if Path(terraform_path).suffix.lower() == ".exe"
            else terraform.get("sha256")
        )
        actual = sha256_file(terraform_path)
        observed["terraform_sha256"] = actual
        if not is_digest(expected):
            problems.append("approved Terraform hash is missing or malformed")
        elif actual != expected:
            problems.append("Terraform binary hash does not match the approved toolchain lock")

    if provider_zip is not None:
        expected_provider = lock.get("aws_provider", {}).get("sha256")
        actual_provider = sha256_file(provider_zip)
        observed["aws_provider_sha256"] = actual_provider
        if not is_digest(expected_provider):
            problems.append("approved AWS provider hash is missing or malformed")
        elif actual_provider != expected_provider:
            problems.append(
                "AWS provider archive hash does not match the approved toolchain lock"
            )

    if provider_lock_path is not None:
        expected_lock = lock.get("aws_provider", {}).get("lock_file_sha256")
        actual_lock = sha256_file(provider_lock_path)
        observed["provider_lock_sha256"] = actual_lock
        if not is_digest(expected_lock):
            problems.append("approved provider lock-file hash is missing or malformed")
        elif actual_lock != expected_lock:
            problems.append(
                "provider lock file hash does not match the approved toolchain lock"
            )

    return ToolchainVerification(not problems, tuple(problems), observed)


def fixture_set_digest(provenance: Any) -> tuple[str | None, list[str]]:
    if not isinstance(provenance, dict):
        return None, ["provenance document is not an object"]
    if provenance.get("schema") != PROVENANCE_SCHEMA:
        return None, ["provenance schema is wrong"]
    entries = provenance.get("fixtures")
    if not isinstance(entries, list):
        return None, ["provenance fixtures is missing or not a list"]
    mapping: dict[str, str] = {}
    problems: list[str] = []
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            problems.append(f"provenance fixtures[{index}] is not an object")
            continue
        name = entry.get("fixture")
        digest = entry.get("fixture_sha256")
        if not isinstance(name, str) or not name:
            problems.append(f"provenance fixtures[{index}] lacks a fixture name")
            continue
        if name in mapping:
            problems.append(f"provenance fixture {name!r} is listed more than once")
            continue
        if not is_digest(digest):
            problems.append(f"provenance fixture {name!r} has a malformed hash")
            continue
        mapping[name] = digest
    return sha256_json(mapping), problems


def verify_config(
    *,
    config_lock_path: Path,
    policy_dir: Path,
    manifest_path: Path,
    capabilities_path: Path,
    exclusions_path: Path,
    provenance_path: Path,
    toolchain_lock_path: Path,
    memory_path: Path,
    expectations_path: Path,
    provenance_document: Any | None = None,
) -> ConfigIntegrity:
    problems: list[str] = []
    try:
        lock = load_json(config_lock_path)
    except (OSError, ValueError) as exc:
        return ConfigIntegrity(False, (f"config lock unreadable: {exc}",), {}, {})
    if lock.get("schema") != CONFIG_LOCK_SCHEMA:
        problems.append("config lock schema is wrong")
    if lock.get("phase") != 0:
        problems.append("config lock phase is not 0")

    provenance = (
        provenance_document
        if provenance_document is not None
        else load_json(provenance_path)
    )
    fixture_set, fixture_problems = fixture_set_digest(provenance)
    problems.extend(fixture_problems)

    computed = {
        "policy_bundle_sha256": policy_bundle_digest(policy_dir),
        "policy_manifest_sha256": sha256_file(manifest_path),
        "capabilities_sha256": sha256_file(capabilities_path),
        "exclusions_sha256": sha256_file(exclusions_path),
        "provenance_sha256": sha256_file(provenance_path),
        "toolchain_lock_sha256": sha256_file(toolchain_lock_path),
        "decision_memory_sha256": sha256_file(memory_path),
        "expectations_sha256": sha256_file(expectations_path),
        "fixture_set_sha256": fixture_set,
    }
    expected: dict[str, Any] = {}
    for key, actual in computed.items():
        expected[key] = lock.get(key)
        if not is_digest(lock.get(key)):
            problems.append(f"config lock {key} is missing or malformed")
        elif actual is not None and lock.get(key) != actual:
            problems.append(f"config lock {key} does not match the loaded input")

    _, capabilities_problems = verify_capabilities(capabilities_path)
    problems.extend(capabilities_problems)

    frozen_at = lock.get("policy_frozen_at")
    if not isinstance(frozen_at, str) or not frozen_at:
        problems.append("config lock policy_frozen_at is missing")
    elif parse_rfc3339(frozen_at) is None:
        problems.append("config lock policy_frozen_at is not an RFC 3339 UTC timestamp")

    subject = lock.get("subject")
    if not isinstance(subject, dict):
        problems.append("config lock subject block is missing")
        subject = {}
    else:
        for key in ("repository", "base_sha"):
            if not isinstance(subject.get(key), str) or not subject.get(key):
                problems.append(f"config lock subject.{key} is missing")

    isolation = lock.get("isolation")
    if not isinstance(isolation, dict):
        problems.append("config lock isolation block is missing")
        isolation = {}
    else:
        for key in ("container_image", "network_mode", "opa_linux_amd64_sha256"):
            if not isinstance(isolation.get(key), str) or not isolation.get(key):
                problems.append(f"config lock isolation.{key} is missing")

    return ConfigIntegrity(
        valid=not problems,
        problems=tuple(problems),
        computed=computed,
        expected={
            **expected,
            "policy_frozen_at": frozen_at,
            "subject": subject,
            "isolation": isolation,
        },
    )


def verify_fixture_provenance(
    *,
    plan_path: Path,
    relative_fixture: str,
    provenance: Any,
    toolchain_lock: Any,
    phase0_root: Path,
) -> ProvenanceVerification:
    problems: list[str] = []
    if not isinstance(provenance, dict):
        return ProvenanceVerification(False, ("provenance entry is not an object",), None)
    if provenance.get("fixture") != relative_fixture:
        problems.append("provenance fixture name does not match the evaluated path")
    expected_hash = provenance.get("fixture_sha256")
    actual_hash = sha256_file(plan_path) if Path(plan_path).is_file() else None
    if not is_digest(expected_hash):
        problems.append("provenance fixture_sha256 is missing or malformed")
    if actual_hash is None:
        problems.append("plan fixture is missing")
    elif expected_hash != actual_hash:
        problems.append("fixture bytes do not match the approved provenance hash")

    provenance_class = provenance.get("class")
    if provenance_class not in PROVENANCE_CLASSES:
        problems.append("provenance class is missing or unknown")

    generation = provenance.get("generation")
    genuine = provenance.get("genuine_terraform_output")
    base_hash = provenance.get("base_plan_sha256")
    generated_hash = provenance.get("generated_plan_sha256")

    if provenance_class == TOOLCHAIN_GENERATED:
        if genuine is not True:
            problems.append("toolchain_generated fixture is not marked genuine")
        if not is_digest(generated_hash):
            problems.append("generated_plan_sha256 is missing or malformed")
        elif actual_hash is not None and generated_hash != actual_hash:
            problems.append("generated_plan_sha256 does not match the fixture bytes")
        if base_hash is not None:
            problems.append("toolchain_generated fixture must not have a base plan hash")
        if not isinstance(generation, dict):
            problems.append("toolchain_generated fixture lacks generation metadata")
        else:
            terraform = toolchain_lock.get("terraform", {}) if isinstance(toolchain_lock, dict) else {}
            provider = toolchain_lock.get("aws_provider", {}) if isinstance(toolchain_lock, dict) else {}
            if generation.get("terraform_version") != terraform.get("version"):
                problems.append("generation terraform_version is not the approved version")
            if generation.get("aws_provider_version") != provider.get("version"):
                problems.append("generation aws_provider_version is not the approved version")
            if generation.get("provider_lock_sha256") != provider.get("lock_file_sha256"):
                problems.append("generation provider_lock_sha256 is not the approved lock")
            if generation.get("plan_format_version") != toolchain_lock.get("plan_format_version"):
                problems.append("generation plan_format_version is not the approved format")
            generator = generation.get("generator")
            if not isinstance(generator, str) or not generator:
                problems.append("generation generator is missing")
            elif not (Path(phase0_root) / generator).is_file():
                problems.append("generation generator file is missing")
            state_fixture = generation.get("state_fixture")
            if state_fixture is not None and (
                not isinstance(state_fixture, str)
                or not (Path(phase0_root) / state_fixture).is_file()
            ):
                problems.append("generation state fixture is missing")
    elif provenance_class == SYNTHETIC_SKELETON:
        if genuine is not False:
            problems.append("synthetic_skeleton fixture must not claim genuine output")
        if generated_hash is not None:
            problems.append("synthetic_skeleton fixture must not have a generated hash")
        if base_hash is not None:
            problems.append("synthetic_skeleton fixture must not have a base plan hash")
        if generation is not None:
            problems.append("synthetic_skeleton fixture must not have generation metadata")
    elif provenance_class == SYNTHETIC_FAULT:
        if genuine is not False:
            problems.append("synthetic_fault_injection fixture must not claim genuine output")
        if not is_digest(base_hash):
            problems.append("synthetic_fault_injection fixture lacks a base plan hash")
        if not isinstance(provenance.get("mutation"), dict) or not provenance.get("mutation"):
            problems.append("synthetic_fault_injection fixture lacks mutation provenance")

    if actual_hash is not None and provenance_class == TOOLCHAIN_GENERATED:
        try:
            plan = load_json(plan_path)
        except (OSError, ValueError) as exc:
            problems.append(f"plan fixture is not valid JSON: {exc}")
        else:
            if isinstance(plan, dict):
                if plan.get("format_version") != toolchain_lock.get("plan_format_version"):
                    problems.append("plan format_version is not the approved format")
                terraform_version = toolchain_lock.get("terraform", {}).get("version")
                if plan.get("terraform_version") not in (None, terraform_version):
                    problems.append("plan terraform_version is not the approved version")

    return ProvenanceVerification(not problems, tuple(problems), provenance)
