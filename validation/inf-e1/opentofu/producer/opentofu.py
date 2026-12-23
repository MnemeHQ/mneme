"""OpenTofu producer recognition and plan-envelope validation.

Plan JSON alone is not producer proof. Recognition combines a declared producer
profile, the recorded OpenTofu version command and binary hash, the accepted
plan envelope, and the provider identity.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

PROFILE_SCHEMA = "mneme.inf-e1.opentofu.producer-profile/v0"
PROFILE_NAME = "opentofu"
PROFILE_VERSION = "1"
ALLOWED_FORMAT_MAJOR = "1"
REVIEWED_FORMAT_MINORS = frozenset({"2"})
TERRAFORM_ONLY_FIELDS = ("applyable", "complete", "deferred_changes")
REQUIRED_PLAN_FIELDS = (
    "format_version",
    "terraform_version",
    "errored",
    "resource_changes",
    "planned_values",
)


@dataclass(frozen=True)
class Recognition:
    state: str
    profile_state: str
    producer_version: str | None
    binary_sha256: str | None
    problems: tuple[str, ...]
    checks: dict[str, bool]

    @property
    def recognized(self) -> bool:
        return self.state == "recognized"

    def as_dict(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "profile_state": self.profile_state,
            "producer_version": self.producer_version,
            "binary_sha256": self.binary_sha256,
            "recognized": self.recognized,
            "problems": list(self.problems),
            "checks": dict(self.checks),
        }


@dataclass(frozen=True)
class Envelope:
    state: str
    classification: str | None
    format_version: str | None
    format_major: str | None
    format_minor: str | None
    problems: tuple[str, ...]
    checks: dict[str, bool]

    @property
    def accepted(self) -> bool:
        return self.classification is None

    def as_dict(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "classification": self.classification,
            "format_version": self.format_version,
            "format_major": self.format_major,
            "format_minor": self.format_minor,
            "accepted": self.accepted,
            "problems": list(self.problems),
            "checks": dict(self.checks),
        }


def _digest(value: Any) -> bool:
    if not isinstance(value, str) or len(value) != 64:
        return False
    return all(ch in "0123456789abcdef" for ch in value) and len(set(value)) > 1


def _toolchain_tofu(lock: Any) -> dict[str, Any]:
    if not isinstance(lock, dict):
        return {}
    tofu = lock.get("tofu")
    return tofu if isinstance(tofu, dict) else {}


def _toolchain_provider(lock: Any) -> dict[str, Any]:
    if not isinstance(lock, dict):
        return {}
    provider = lock.get("aws_provider")
    return provider if isinstance(provider, dict) else {}


def recognize_producer(profile: Any, toolchain_lock: Any) -> Recognition:
    """Validate the declared producer profile against the pinned toolchain."""
    problems: list[str] = []
    checks: dict[str, bool] = {}
    if not isinstance(profile, dict):
        return Recognition(
            "missing", "missing", None, None, ("producer profile is missing",), {}
        )

    def check(name: str, condition: bool, problem: str) -> None:
        checks[name] = bool(condition)
        if not condition:
            problems.append(problem)

    check("schema", profile.get("schema") == PROFILE_SCHEMA, "producer profile schema is wrong")
    check("profile", profile.get("profile") == PROFILE_NAME, "producer profile is not opentofu")
    check(
        "profile_version",
        profile.get("profile_version") == PROFILE_VERSION,
        "producer profile version is not supported",
    )

    tofu = _toolchain_tofu(toolchain_lock)
    provider = _toolchain_provider(toolchain_lock)
    approved_version = tofu.get("version")
    platform = profile.get("platform")
    expected_binary = (
        tofu.get(platform, {}).get("binary_sha256")
        if isinstance(platform, str)
        else None
    )
    version_command = profile.get("version_command")
    declared_provider = profile.get("provider")

    producer_version_present = isinstance(profile.get("producer_version"), str)
    platform_present = platform in {"linux_amd64", "windows_amd64"}
    binary_present = _digest(profile.get("tofu_binary_sha256"))
    version_command_present = isinstance(version_command, dict)
    provider_present = isinstance(declared_provider, dict)

    check(
        "producer_version",
        producer_version_present and profile.get("producer_version") == approved_version,
        "producer version is missing or not the approved OpenTofu version",
    )
    check(
        "platform",
        platform_present,
        "producer platform is missing or unsupported",
    )
    check(
        "binary_sha256",
        binary_present and profile.get("tofu_binary_sha256") == expected_binary,
        "producer binary digest is missing or not the approved binary",
    )
    check(
        "version_command",
        version_command_present
        and version_command.get("terraform_version") == profile.get("producer_version")
        and version_command.get("platform") == platform,
        "producer version command is missing or inconsistent",
    )
    check(
        "plan_format_version",
        profile.get("plan_format_version") == toolchain_lock.get("plan_format_version"),
        "producer plan_format_version is not the approved format",
    )
    check(
        "provider_source",
        provider_present and declared_provider.get("source") == provider.get("source"),
        "producer provider source is not the approved source",
    )
    check(
        "provider_version",
        provider_present and declared_provider.get("version") == provider.get("version"),
        "producer provider version is not the approved version",
    )

    identity_present = all(
        (
            checks.get("schema"),
            checks.get("profile"),
            checks.get("profile_version"),
            producer_version_present,
            platform_present,
            binary_present,
            version_command_present,
            provider_present,
        )
    )
    if not identity_present:
        return Recognition(
            "unrecognized",
            "unrecognized",
            profile.get("producer_version"),
            profile.get("tofu_binary_sha256"),
            tuple(problems),
            checks,
        )
    if not all(
        checks.get(name)
        for name in (
            "producer_version",
            "platform",
            "binary_sha256",
            "version_command",
            "plan_format_version",
            "provider_source",
            "provider_version",
        )
    ):
        return Recognition(
            "mismatch",
            "recognized",
            profile.get("producer_version"),
            profile.get("tofu_binary_sha256"),
            tuple(problems),
            checks,
        )
    return Recognition(
        "recognized",
        "recognized",
        profile.get("producer_version"),
        profile.get("tofu_binary_sha256"),
        (),
        checks,
    )


def _split_format(value: Any) -> tuple[str | None, str | None]:
    if not isinstance(value, str) or "." not in value:
        return None, None
    major, _, minor = value.partition(".")
    if not major.isdigit() or not minor.isdigit():
        return None, None
    return major, minor


def verify_provider_identity(plan: Any, toolchain_lock: Any) -> tuple[bool, tuple[str, ...]]:
    """Check every declared provider_config against the approved provider."""
    provider = _toolchain_provider(toolchain_lock)
    approved_source = provider.get("source")
    approved_version = provider.get("version")
    configuration = plan.get("configuration") if isinstance(plan, dict) else None
    provider_config = configuration.get("provider_config") if isinstance(configuration, dict) else None
    if not isinstance(provider_config, dict) or not provider_config:
        return False, ("plan configuration.provider_config is missing",)
    problems: list[str] = []
    for name, block in sorted(provider_config.items()):
        if not isinstance(block, dict):
            problems.append(f"provider_config.{name} is not an object")
            continue
        if block.get("full_name") != approved_source:
            problems.append(f"provider_config.{name} full_name is not the approved provider")
        if block.get("version_constraint") != approved_version:
            problems.append(f"provider_config.{name} version_constraint is not the approved version")
    return not problems, tuple(problems)


def validate_envelope(
    plan: Any,
    recognition: Recognition,
    toolchain_lock: Any,
    *,
    require_provider: bool = True,
) -> Envelope:
    """Validate the OpenTofu plan envelope and return an early classification."""
    problems: list[str] = []
    checks: dict[str, bool] = {}

    def check(name: str, condition: bool, problem: str) -> None:
        checks[name] = bool(condition)
        if not condition:
            problems.append(problem)

    if not isinstance(plan, dict):
        return Envelope(
            "invalid_document",
            "UNEVALUATED",
            None,
            None,
            None,
            ("plan is not a JSON object",),
            {},
        )

    format_version = plan.get("format_version")
    major, minor = _split_format(format_version)
    check(
        "format_version",
        isinstance(format_version, str),
        "plan format_version is missing or not a string",
    )
    check("format_major", major == ALLOWED_FORMAT_MAJOR, "plan format_version major is unsupported")
    check(
        "format_minor",
        minor in REVIEWED_FORMAT_MINORS,
        "plan format_version minor is not reviewed",
    )
    check(
        "producer_version",
        isinstance(plan.get("terraform_version"), str)
        and recognition.producer_version is not None
        and plan.get("terraform_version") == recognition.producer_version,
        "plan producer version does not match the recognized producer",
    )
    check("errored", isinstance(plan.get("errored"), bool), "plan errored is missing or not a boolean")
    check("errored_false", plan.get("errored") is False, "plan errored is true")
    check(
        "resource_changes",
        isinstance(plan.get("resource_changes"), list),
        "plan resource_changes is missing or not a list",
    )
    planned_values = plan.get("planned_values")
    check(
        "planned_values",
        isinstance(planned_values, dict) and isinstance(planned_values.get("root_module"), dict),
        "plan planned_values.root_module is missing",
    )
    forbidden = [name for name in TERRAFORM_ONLY_FIELDS if name in plan]
    check("no_terraform_only_fields", not forbidden, "plan contains Terraform-only fields")
    check("resource_drift_empty", not plan.get("resource_drift"), "plan resource_drift is non-empty")

    state = "accepted"
    classification: str | None = None

    if recognition.state == "mismatch":
        state = "producer_mismatch"
        classification = "REJECT_EVIDENCE"
    elif not recognition.recognized:
        state = "producer_not_recognized"
        classification = "UNEVALUATED"
    elif forbidden:
        state = "foreign_envelope"
        classification = "REJECT_EVIDENCE"
    elif not all(checks.get(name) for name in ("format_version", "format_major", "format_minor")):
        state = "format_unsupported"
        classification = "UNEVALUATED"
    elif not checks.get("resource_changes") or not checks.get("planned_values"):
        state = "incomplete_envelope"
        classification = "UNEVALUATED"
    elif not checks.get("producer_version"):
        state = "producer_mismatch"
        classification = "REJECT_EVIDENCE"
    elif not checks.get("errored"):
        state = "malformed_errored"
        classification = "UNEVALUATED"
    elif not checks.get("errored_false"):
        state = "errored"
        classification = "UNEVALUATED"
    elif not checks.get("resource_drift_empty"):
        state = "resource_drift"
        classification = "UNEVALUATED"
    elif require_provider:
        provider_ok, provider_problems = verify_provider_identity(plan, toolchain_lock)
        checks["provider_identity"] = provider_ok
        if not provider_ok:
            problems.extend(provider_problems)
            state = "provider_invalid"
            classification = "CONFIG_INTEGRITY"

    return Envelope(state, classification, format_version if isinstance(format_version, str) else None,
                    major, minor, tuple(problems), checks)
