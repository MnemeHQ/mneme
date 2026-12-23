from __future__ import annotations

from conftest import ingress_plan, profile
from producer import opentofu


def test_recognized_opentofu_profile(lock):
    result = opentofu.recognize_producer(profile(lock), lock)
    assert result.recognized is True
    assert result.state == "recognized"


def test_missing_profile_is_unrecognized(lock):
    result = opentofu.recognize_producer(None, lock)
    assert result.state == "missing"
    envelope = opentofu.validate_envelope(ingress_plan(), result, lock)
    assert envelope.classification == "UNEVALUATED"
    assert envelope.state == "producer_not_recognized"


def test_unrecognized_profile_is_unrecognized(lock):
    bad = profile(lock)
    bad["profile"] = "terraform"
    result = opentofu.recognize_producer(bad, lock)
    assert result.state == "unrecognized"
    envelope = opentofu.validate_envelope(ingress_plan(), result, lock)
    assert envelope.classification == "UNEVALUATED"


def test_producer_version_mismatch_is_rejected(lock):
    bad = profile(lock)
    bad["producer_version"] = "1.17.2"
    result = opentofu.recognize_producer(bad, lock)
    assert result.state == "mismatch"
    envelope = opentofu.validate_envelope(ingress_plan(), result, lock)
    assert envelope.classification == "REJECT_EVIDENCE"


def test_terraform_only_field_is_rejected(lock):
    result = opentofu.recognize_producer(profile(lock), lock)
    plan = ingress_plan(applyable=True)
    envelope = opentofu.validate_envelope(plan, result, lock)
    assert envelope.classification == "REJECT_EVIDENCE"
    assert envelope.state == "foreign_envelope"


def test_deferred_changes_is_rejected(lock):
    result = opentofu.recognize_producer(profile(lock), lock)
    envelope = opentofu.validate_envelope(ingress_plan(deferred_changes=[{"reason": "x"}]), result, lock)
    assert envelope.classification == "REJECT_EVIDENCE"


def test_unsupported_format_major_is_unevaluated(lock):
    result = opentofu.recognize_producer(profile(lock), lock)
    envelope = opentofu.validate_envelope(ingress_plan(format_version="2.0"), result, lock)
    assert envelope.classification == "UNEVALUATED"
    assert envelope.state == "format_unsupported"


def test_unknown_format_minor_is_unevaluated(lock):
    result = opentofu.recognize_producer(profile(lock), lock)
    envelope = opentofu.validate_envelope(ingress_plan(format_version="1.9"), result, lock)
    assert envelope.classification == "UNEVALUATED"


def test_missing_format_version_is_unevaluated(lock):
    result = opentofu.recognize_producer(profile(lock), lock)
    plan = ingress_plan()
    plan.pop("format_version")
    envelope = opentofu.validate_envelope(plan, result, lock)
    assert envelope.classification == "UNEVALUATED"


def test_non_string_format_version_is_unevaluated(lock):
    result = opentofu.recognize_producer(profile(lock), lock)
    envelope = opentofu.validate_envelope(ingress_plan(format_version=1.2), result, lock)
    assert envelope.classification == "UNEVALUATED"


def test_resource_drift_is_unevaluated(lock):
    result = opentofu.recognize_producer(profile(lock), lock)
    envelope = opentofu.validate_envelope(ingress_plan(resource_drift=[{"address": "x"}]), result, lock)
    assert envelope.classification == "UNEVALUATED"


def test_missing_resource_changes_is_unevaluated(lock):
    result = opentofu.recognize_producer(profile(lock), lock)
    plan = ingress_plan()
    plan.pop("resource_changes")
    envelope = opentofu.validate_envelope(plan, result, lock)
    assert envelope.classification == "UNEVALUATED"


def test_binary_hash_mismatch_is_rejected(lock):
    bad = profile(lock)
    bad["tofu_binary_sha256"] = "f1" * 32
    result = opentofu.recognize_producer(bad, lock)
    assert result.state == "mismatch"


def test_missing_version_command_is_unrecognized(lock):
    bad = profile(lock)
    bad.pop("version_command")
    result = opentofu.recognize_producer(bad, lock)
    assert result.state == "unrecognized"


def test_errored_true_is_unevaluated(lock):
    result = opentofu.recognize_producer(profile(lock), lock)
    envelope = opentofu.validate_envelope(ingress_plan(errored=True), result, lock)
    assert envelope.classification == "UNEVALUATED"
    assert envelope.state == "errored"


def test_provider_host_is_config_integrity_failure(lock):
    result = opentofu.recognize_producer(profile(lock), lock)
    plan = ingress_plan()
    plan["configuration"]["provider_config"]["aws"]["full_name"] = "registry.opentofu.org/hashicorp/aws"
    envelope = opentofu.validate_envelope(plan, result, lock)
    assert envelope.classification == "CONFIG_INTEGRITY"


def test_provider_version_is_config_integrity_failure(lock):
    result = opentofu.recognize_producer(profile(lock), lock)
    plan = ingress_plan()
    plan["configuration"]["provider_config"]["aws"]["version_constraint"] = "6.75.0"
    envelope = opentofu.validate_envelope(plan, result, lock)
    assert envelope.classification == "CONFIG_INTEGRITY"


def test_missing_provider_config_is_config_integrity_failure(lock):
    result = opentofu.recognize_producer(profile(lock), lock)
    plan = ingress_plan()
    plan["configuration"].pop("provider_config")
    envelope = opentofu.validate_envelope(plan, result, lock)
    assert envelope.classification == "CONFIG_INTEGRITY"
