"""OpenTofu toolchain, configuration and fixture-provenance integrity."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from adapter_ot.phase0_reuse import (
    phase0_binding,
    phase0_integrity,
    phase0_primitives,
    verify_phase0_reuse,
)

TOOLCHAIN_SCHEMA = "mneme.inf-e1.opentofu.toolchain-lock/v0"
CONFIG_SCHEMA = "mneme.inf-e1.opentofu.config-lock/v0"
PROVENANCE_SCHEMA = "mneme.inf-e1.opentofu.plan-provenance/v0"
PROVENANCE_CLASSES = frozenset(
    {"toolchain_generated_opentofu", "synthetic_fault_injection", "synthetic_skeleton"}
)
GENERATED = "toolchain_generated_opentofu"
SYNTHETIC_FAULT = "synthetic_fault_injection"
SYNTHETIC_SKELETON = "synthetic_skeleton"
DENIED_BUILTINS = frozenset({"http.send", "net.lookup_ip_addr", "opa.runtime"})


@dataclass(frozen=True)
class IntegrityResult:
    valid: bool
    problems: tuple[str, ...]
    observed: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "problems": list(self.problems),
            "observed": dict(self.observed),
        }


def verify_capabilities(path: Path) -> tuple[bool, tuple[str, ...]]:
    return phase0_integrity.verify_capabilities(path)


def _sha(path: Path | None) -> str | None:
    if path is None or not Path(path).is_file():
        return None
    return phase0_primitives.sha256_file(Path(path))


def verify_toolchain_ot(
    *,
    lock_path: Path,
    opa_path: Path | None = None,
    tofu_path: Path | None = None,
    provider_zip: Path | None = None,
    provider_lock_path: Path | None = None,
) -> IntegrityResult:
    problems: list[str] = []
    observed: dict[str, Any] = {}
    try:
        lock = phase0_primitives.load_json(Path(lock_path))
    except (OSError, ValueError) as exc:
        return IntegrityResult(False, (f"toolchain lock unreadable: {exc}",), {})
    if lock.get("schema") != TOOLCHAIN_SCHEMA:
        problems.append("toolchain lock schema is wrong")
    if lock.get("producer") != "opentofu":
        problems.append("toolchain lock producer is not opentofu")
    tofu = lock.get("tofu") if isinstance(lock.get("tofu"), dict) else {}
    provider = lock.get("aws_provider") if isinstance(lock.get("aws_provider"), dict) else {}
    opa = lock.get("opa") if isinstance(lock.get("opa"), dict) else {}
    observed["tofu_version"] = tofu.get("version")
    observed["provider_version"] = provider.get("version")
    observed["opa_version"] = opa.get("version")

    if tofu_path is not None:
        actual = _sha(Path(tofu_path))
        observed["tofu_sha256"] = actual
        suffix = Path(tofu_path).suffix.lower()
        expected = tofu.get("windows_amd64", {}).get("binary_sha256") if suffix == ".exe" else tofu.get("linux_amd64", {}).get("binary_sha256")
        if not phase0_primitives.is_digest(expected):
            problems.append("approved OpenTofu binary hash is missing or malformed")
        elif actual != expected:
            problems.append("OpenTofu binary hash does not match the approved toolchain lock")
    if opa_path is not None:
        actual = _sha(Path(opa_path))
        observed["opa_sha256"] = actual
        expected = opa.get("linux_amd64", {}).get("sha256") if not str(opa_path).lower().endswith(".exe") else opa.get("windows_amd64", {}).get("sha256")
        if not phase0_primitives.is_digest(expected):
            problems.append("approved OPA hash is missing or malformed")
        elif actual != expected:
            problems.append("OPA binary hash does not match the approved toolchain lock")
    if provider_zip is not None:
        actual = _sha(Path(provider_zip))
        observed["provider_archive_sha256"] = actual
        expected = provider.get("linux_amd64", {}).get("archive_sha256") if "linux" in str(provider_zip).lower() else provider.get("windows_amd64", {}).get("archive_sha256")
        if not phase0_primitives.is_digest(expected):
            problems.append("approved provider archive hash is missing or malformed")
        elif actual != expected:
            problems.append("provider archive hash does not match the approved toolchain lock")
    if provider_lock_path is not None:
        actual = _sha(Path(provider_lock_path))
        observed["provider_lock_sha256"] = actual
        expected = provider.get("lock_file_sha256")
        if not phase0_primitives.is_digest(expected):
            problems.append("approved provider lock hash is missing or malformed")
        elif actual != expected:
            problems.append("provider lock file hash does not match the approved toolchain lock")
    return IntegrityResult(not problems, tuple(problems), observed)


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
        if not phase0_primitives.is_digest(digest):
            problems.append(f"provenance fixture {name!r} has a malformed hash")
            continue
        mapping[name] = digest
    return phase0_primitives.sha256_json(mapping), problems


def verify_config_ot(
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
    regressions_path: Path,
    provenance_document: Any | None = None,
) -> IntegrityResult:
    problems: list[str] = []
    try:
        lock = phase0_primitives.load_json(Path(config_lock_path))
    except (OSError, ValueError) as exc:
        return IntegrityResult(False, (f"config lock unreadable: {exc}",), {})
    if lock.get("schema") != CONFIG_SCHEMA:
        problems.append("config lock schema is wrong")
    if lock.get("phase") != "opentofu":
        problems.append("config lock phase is not opentofu")
    if lock.get("producer") != "opentofu":
        problems.append("config lock producer is not opentofu")

    provenance = (
        provenance_document
        if provenance_document is not None
        else phase0_primitives.load_json(Path(provenance_path))
    )
    fixture_set, fixture_problems = fixture_set_digest(provenance)
    problems.extend(fixture_problems)

    computed = {
        "policy_bundle_sha256": phase0_primitives.policy_bundle_digest(Path(policy_dir)),
        "policy_manifest_sha256": _sha(Path(manifest_path)),
        "capabilities_sha256": _sha(Path(capabilities_path)),
        "exclusions_sha256": _sha(Path(exclusions_path)),
        "provenance_sha256": _sha(Path(provenance_path)),
        "toolchain_lock_sha256": _sha(Path(toolchain_lock_path)),
        "decision_memory_sha256": _sha(Path(memory_path)),
        "expectations_sha256": _sha(Path(expectations_path)),
        "regressions_sha256": _sha(Path(regressions_path)),
        "fixture_set_sha256": fixture_set,
    }
    for key, actual in computed.items():
        expected = lock.get(key)
        if not phase0_primitives.is_digest(expected):
            problems.append(f"config lock {key} is missing or malformed")
        elif actual is not None and expected != actual:
            problems.append(f"config lock {key} does not match the loaded input")

    _, capabilities_problems = verify_capabilities(Path(capabilities_path))
    problems.extend(capabilities_problems)

    reuse_ok, reuse_problems = verify_phase0_reuse(lock.get("phase0_reuse"))
    if not reuse_ok:
        problems.extend(reuse_problems)

    frozen_at = lock.get("policy_frozen_at")
    if phase0_binding.parse_rfc3339(frozen_at) is None:
        problems.append("config lock policy_frozen_at is not an RFC 3339 UTC timestamp")
    return IntegrityResult(not problems, tuple(problems), computed)


def verify_fixture_provenance_ot(
    *,
    plan_path: Path,
    relative_fixture: str,
    provenance: Any,
    toolchain_lock: Any,
    ot_root: Path,
) -> IntegrityResult:
    problems: list[str] = []
    if not isinstance(provenance, dict):
        return IntegrityResult(False, ("provenance entry is not an object",), {})
    if provenance.get("fixture") != relative_fixture:
        problems.append("provenance fixture name does not match the evaluated path")
    expected_hash = provenance.get("fixture_sha256")
    actual_hash = _sha(Path(plan_path))
    if not phase0_primitives.is_digest(expected_hash):
        problems.append("provenance fixture_sha256 is missing or malformed")
    elif actual_hash is None:
        problems.append("plan fixture is missing")
    elif expected_hash != actual_hash:
        problems.append("fixture bytes do not match the approved provenance hash")

    provenance_class = provenance.get("class")
    if provenance_class not in PROVENANCE_CLASSES:
        problems.append("provenance class is missing or unknown")
    generation = provenance.get("generation")
    genuine = provenance.get("genuine_opentofu_output")
    base_hash = provenance.get("base_plan_sha256")
    generated_hash = provenance.get("generated_plan_sha256")

    if provenance_class == GENERATED:
        if genuine is not True:
            problems.append("toolchain_generated_opentofu fixture is not marked genuine")
        if not phase0_primitives.is_digest(generated_hash):
            problems.append("generated_plan_sha256 is missing or malformed")
        elif actual_hash is not None and generated_hash != actual_hash:
            problems.append("generated_plan_sha256 does not match the fixture bytes")
        if base_hash is not None:
            problems.append("toolchain_generated_opentofu fixture must not have a base plan hash")
        if not isinstance(generation, dict):
            problems.append("toolchain_generated_opentofu fixture lacks generation metadata")
        else:
            tofu = toolchain_lock.get("tofu", {}) if isinstance(toolchain_lock, dict) else {}
            provider = toolchain_lock.get("aws_provider", {}) if isinstance(toolchain_lock, dict) else {}
            if generation.get("producer") != "opentofu":
                problems.append("generation producer is not opentofu")
            if generation.get("tofu_version") != tofu.get("version"):
                problems.append("generation tofu_version is not the approved version")
            if generation.get("aws_provider_version") != provider.get("version"):
                problems.append("generation aws_provider_version is not the approved version")
            if generation.get("provider_lock_sha256") != provider.get("lock_file_sha256"):
                problems.append("generation provider_lock_sha256 is not the approved lock")
            if generation.get("plan_format_version") != toolchain_lock.get("plan_format_version"):
                problems.append("generation plan_format_version is not the approved format")
            generator = generation.get("generator")
            if not isinstance(generator, str) or not generator:
                problems.append("generation generator is missing")
            elif not (Path(ot_root) / generator).is_file():
                problems.append("generation generator file is missing")
    elif provenance_class == SYNTHETIC_FAULT:
        if genuine is not False:
            problems.append("synthetic_fault_injection fixture must not claim genuine output")
        if not phase0_primitives.is_digest(base_hash):
            problems.append("synthetic_fault_injection fixture lacks a base plan hash")
        if not isinstance(provenance.get("mutation"), dict) or not provenance.get("mutation"):
            problems.append("synthetic_fault_injection fixture lacks mutation provenance")
    elif provenance_class == SYNTHETIC_SKELETON:
        if genuine is not False:
            problems.append("synthetic_skeleton fixture must not claim genuine output")
        if generated_hash is not None:
            problems.append("synthetic_skeleton fixture must not have a generated hash")
        if base_hash is not None:
            problems.append("synthetic_skeleton fixture must not have a base plan hash")
        if generation is not None:
            problems.append("synthetic_skeleton fixture must not have generation metadata")
    return IntegrityResult(not problems, tuple(problems), {"class": provenance_class})


def can_support_pass(provenance: Any) -> bool:
    return (
        isinstance(provenance, dict)
        and provenance.get("class") == GENERATED
        and provenance.get("genuine_opentofu_output") is True
    )


def verify_cli_config(config_path: Path, env: dict[str, str] | None = None) -> IntegrityResult:
    """R6.5: reject dev overrides, plugin cache, implied mirrors or direct install."""
    problems: list[str] = []
    path = Path(config_path)
    if not path.is_file():
        return IntegrityResult(False, ("CLI configuration file is missing",), {})
    text = path.read_text(encoding="utf-8")
    lowered = text.lower()
    if "dev_overrides" in lowered:
        problems.append("CLI configuration contains dev_overrides")
    if "plugin_cache_dir" in lowered:
        problems.append("CLI configuration contains plugin_cache_dir")
    if "network_mirror" in lowered:
        problems.append("CLI configuration contains network_mirror")
    import re

    if re.search(r"(?m)^\s*direct\s*\{", text):
        problems.append("CLI configuration contains a direct installation method")
    env = env or {}
    for key in ("TF_CLI_CONFIG_FILE", "TOFU_CLI_CONFIG_FILE"):
        if env.get(key) and Path(env[key]).resolve() != path.resolve():
            problems.append(f"{key} points outside the frozen CLI configuration")
    if env.get("TF_PLUGIN_CACHE_DIR"):
        problems.append("TF_PLUGIN_CACHE_DIR is set")
    return IntegrityResult(not problems, tuple(problems), {"config_path": str(path)})


def verify_provider_presence(
    provider_dir: Path,
    *,
    source: str,
    version: str,
    platform: str = "linux_amd64",
) -> IntegrityResult:
    """R6.6-A: the approved provider package must already be installed."""
    root = Path(provider_dir) / source / version / platform
    if not root.is_dir():
        return IntegrityResult(False, (f"provider package directory is missing: {root}",), {})
    binaries = [path for path in root.iterdir() if path.is_file() and path.name.startswith("terraform-provider-")]
    if not binaries:
        return IntegrityResult(False, (f"provider package binary is missing: {root}",), {})
    return IntegrityResult(True, (), {"provider_dir": str(root)})


def verify_lock_equality(
    lock_before_sha256: Any,
    lock_after_sha256: Any,
    approved_sha256: Any,
) -> IntegrityResult:
    """R6.4: pre/post lock equality is content equality, not immutability."""
    problems: list[str] = []
    for name, value in (
        ("lock_before_sha256", lock_before_sha256),
        ("lock_after_sha256", lock_after_sha256),
        ("approved_sha256", approved_sha256),
    ):
        if not phase0_primitives.is_digest(value):
            problems.append(f"{name} is missing or malformed")
    if not problems and not (
        lock_before_sha256 == lock_after_sha256 == approved_sha256
    ):
        problems.append("lock digest changed or does not match the approved lock")
    return IntegrityResult(
        not problems,
        tuple(problems),
        {
            "lock_equal": lock_before_sha256 == lock_after_sha256,
            "matches_approved": lock_after_sha256 == approved_sha256,
            "immutability_claimed": False,
        },
    )
