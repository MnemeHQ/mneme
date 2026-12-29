from __future__ import annotations

from adapter_ot import integrity_ot, verify
from conftest import generation, ingress_plan


def test_cli_config_filesystem_mirror_only(tmp_path):
    config = tmp_path / "tofu.tfrc"
    config.write_text(
        'provider_installation {\n  filesystem_mirror {\n    path = "/mirror"\n  }\n}\n',
        encoding="utf-8",
    )
    result = integrity_ot.verify_cli_config(config, {})
    assert result.valid is True


def test_cli_config_rejects_dev_overrides(tmp_path):
    config = tmp_path / "tofu.tfrc"
    config.write_text('provider_installation {\n  dev_overrides {\n    "x" = "/y"\n  }\n}\n', encoding="utf-8")
    assert integrity_ot.verify_cli_config(config, {}).valid is False


def test_cli_config_rejects_plugin_cache(tmp_path):
    config = tmp_path / "tofu.tfrc"
    config.write_text('plugin_cache_dir = "/cache"\n', encoding="utf-8")
    assert integrity_ot.verify_cli_config(config, {}).valid is False


def test_cli_config_rejects_direct(tmp_path):
    config = tmp_path / "tofu.tfrc"
    config.write_text('provider_installation {\n  direct {\n  }\n}\n', encoding="utf-8")
    assert integrity_ot.verify_cli_config(config, {}).valid is False


def test_cli_config_rejects_external_env_config(tmp_path):
    config = tmp_path / "tofu.tfrc"
    config.write_text("", encoding="utf-8")
    assert integrity_ot.verify_cli_config(config, {"TF_CLI_CONFIG_FILE": "C:/other.tfrc"}).valid is False


def test_provider_presence_requires_binary(tmp_path):
    root = tmp_path / "registry.terraform.io" / "hashicorp" / "aws" / "6.74.0" / "linux_amd64"
    root.mkdir(parents=True)
    result = integrity_ot.verify_provider_presence(
        tmp_path, source="registry.terraform.io/hashicorp/aws", version="6.74.0"
    )
    assert result.valid is False
    (root / "terraform-provider-aws_v6.74.0_x5").write_bytes(b"x")
    result = integrity_ot.verify_provider_presence(
        tmp_path, source="registry.terraform.io/hashicorp/aws", version="6.74.0"
    )
    assert result.valid is True


def test_lock_equality_matches_approved():
    approved = "a1" * 32
    result = integrity_ot.verify_lock_equality(approved, approved, approved)
    assert result.valid is True
    assert result.observed["immutability_claimed"] is False


def test_lock_equality_rejects_mutation():
    result = integrity_ot.verify_lock_equality("a1" * 32, "b2" * 32, "a1" * 32)
    assert result.valid is False


def test_plan_file_digest_mismatch_is_rejected(tmp_path):
    plan = tmp_path / "plan.tfplan"
    plan.write_bytes(b"plan")
    assert verify.verify_plan_file(plan, "a1" * 32) is False


def test_plan_timestamp_inside_window(tmp_path):
    assert verify.verify_plan_timestamp(ingress_plan(), generation()) is True


def test_plan_timestamp_outside_window(tmp_path):
    plan = ingress_plan(timestamp="2026-12-02T19:00:00Z")
    assert verify.verify_plan_timestamp(plan, generation()) is False


def test_plan_timestamp_missing_is_rejected():
    plan = ingress_plan()
    plan.pop("timestamp")
    assert verify.verify_plan_timestamp(plan, generation()) is False
