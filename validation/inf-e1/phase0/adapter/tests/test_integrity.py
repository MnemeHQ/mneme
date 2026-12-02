from __future__ import annotations

import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from adapter.integrity import (
    fixture_set_digest,
    opa_expected_sha256,
    verify_capabilities,
    verify_config,
    verify_fixture_provenance,
    verify_toolchain,
)
from adapter.primitives import load_json, sha256_file, write_json

ROOT = Path(__file__).resolve().parents[2]
CONFIG_LOCK = ROOT / "experiment.lock.json"
TOOLCHAIN_LOCK = ROOT / "toolchain.lock.json"
PROVENANCE = ROOT / "fixtures" / "PROVENANCE.json"
PROVENANCE_DOC = load_json(PROVENANCE)
CONFIG = load_json(CONFIG_LOCK)
TOOLCHAIN = load_json(TOOLCHAIN_LOCK)


def config_result(**overrides):
    arguments = {
        "config_lock_path": CONFIG_LOCK,
        "policy_dir": ROOT / "policy",
        "manifest_path": ROOT / "policy" / "policy-manifest.json",
        "capabilities_path": ROOT / "policy" / "capabilities.json",
        "exclusions_path": ROOT / "fixtures" / "EXCLUSIONS.json",
        "provenance_path": PROVENANCE,
        "toolchain_lock_path": TOOLCHAIN_LOCK,
        "memory_path": ROOT / "fixture-memory" / "project_memory.json",
        "expectations_path": ROOT / "EXPECTATIONS.json",
        "provenance_document": PROVENANCE_DOC,
    }
    arguments.update(overrides)
    return verify_config(**arguments)


def provenance_for(name: str) -> dict:
    return next(entry for entry in PROVENANCE_DOC["fixtures"] if entry["fixture"] == name)


def test_config_lock_matches_every_pinned_input():
    result = config_result()
    assert result.valid, result.problems
    assert result.computed["policy_bundle_sha256"] == "6e4f7616186bc7506fe66c0df1ac03d73e96867bd48dbe3a1359b118541016ce"


def test_expectations_are_byte_identical_to_the_frozen_hash():
    assert sha256_file(ROOT / "EXPECTATIONS.json") == CONFIG["expectations_sha256"]


def test_config_lock_detects_a_changed_exclusions_manifest(tmp_path):
    changed = tmp_path / "EXCLUSIONS.json"
    document = load_json(ROOT / "fixtures" / "EXCLUSIONS.json")
    document["excluded_resource_types"].append("aws_evil_type")
    write_json(changed, document)
    result = config_result(exclusions_path=changed)
    assert not result.valid
    assert any("exclusions_sha256" in problem for problem in result.problems)


def test_config_lock_detects_a_changed_policy(tmp_path):
    policy_dir = tmp_path / "policy"
    policy_dir.mkdir()
    for source in (ROOT / "policy").glob("*.rego"):
        (policy_dir / source.name).write_text(
            source.read_text(encoding="utf-8") + "\n# tampered\n",
            encoding="utf-8",
            newline="\n",
        )
    result = config_result(policy_dir=policy_dir)
    assert not result.valid
    assert any("policy_bundle_sha256" in problem for problem in result.problems)


def test_toolchain_enforces_the_opa_hash(tmp_path):
    fake = tmp_path / "opa"
    fake.write_bytes(b"not-the-approved-opa")
    lock = copy.deepcopy(TOOLCHAIN)
    lock["opa"]["sha256"] = sha256_file(fake)
    lock_path = tmp_path / "toolchain.json"
    write_json(lock_path, lock)
    result = verify_toolchain(
        opa_path=fake,
        lock_path=lock_path,
        platform="windows_amd64",
        provider_lock_path=ROOT / "terraform" / ".terraform.lock.hcl",
        check_version=False,
    )
    assert result.valid, result.problems
    lock["opa"]["sha256"] = "0" * 64
    write_json(lock_path, lock)
    result = verify_toolchain(
        opa_path=fake,
        lock_path=lock_path,
        platform="windows_amd64",
        provider_lock_path=ROOT / "terraform" / ".terraform.lock.hcl",
        check_version=False,
    )
    assert not result.valid


def test_toolchain_rejects_a_mismatched_opa_and_provider_lock(tmp_path):
    lock_path = tmp_path / "toolchain.json"
    write_json(lock_path, TOOLCHAIN)
    fake = tmp_path / "opa"
    fake.write_bytes(b"wrong-binary")
    result = verify_toolchain(
        opa_path=fake,
        lock_path=lock_path,
        platform="windows_amd64",
        provider_lock_path=ROOT / "terraform" / ".terraform.lock.hcl",
        check_version=False,
    )
    assert not result.valid
    wrong_lock = tmp_path / "provider.lock.hcl"
    wrong_lock.write_text("wrong\n", encoding="utf-8", newline="\n")
    result = verify_toolchain(
        opa_path=fake,
        lock_path=lock_path,
        platform="windows_amd64",
        provider_lock_path=wrong_lock,
        check_version=False,
    )
    assert not result.valid


def test_fixture_set_digest_matches_the_lock():
    digest, problems = fixture_set_digest(PROVENANCE_DOC)
    assert not problems
    assert digest == CONFIG["fixture_set_sha256"]


def test_provenance_verification_enforces_fixture_bytes(tmp_path):
    name = "fixtures/compliant.plan.json"
    entry = provenance_for(name)
    valid = verify_fixture_provenance(
        plan_path=ROOT / name,
        relative_fixture=name,
        provenance=entry,
        toolchain_lock=TOOLCHAIN,
        phase0_root=ROOT,
    )
    assert valid.valid, valid.problems

    stale = tmp_path / "compliant.plan.json"
    plan = load_json(ROOT / name)
    plan["stale_marker"] = "bytes differ"
    write_json(stale, plan)
    invalid = verify_fixture_provenance(
        plan_path=stale,
        relative_fixture=name,
        provenance=entry,
        toolchain_lock=TOOLCHAIN,
        phase0_root=ROOT,
    )
    assert not invalid.valid
    assert any("provenance hash" in problem for problem in invalid.problems)


def test_synthetic_skeleton_is_valid_provenance_but_cannot_support_pass():
    name = "fixtures/inline-sg-update.plan.json"
    result = verify_fixture_provenance(
        plan_path=ROOT / name,
        relative_fixture=name,
        provenance=provenance_for(name),
        toolchain_lock=TOOLCHAIN,
        phase0_root=ROOT,
    )
    assert result.valid, result.problems
    assert result.entry["class"] == "synthetic_skeleton"
    assert result.entry["genuine_terraform_output"] is False


def test_toolchain_generated_fixture_requires_generation_metadata(tmp_path):
    name = "fixtures/public-ssh.plan.json"
    entry = copy.deepcopy(provenance_for(name))
    entry["generation"] = None
    result = verify_fixture_provenance(
        plan_path=ROOT / name,
        relative_fixture=name,
        provenance=entry,
        toolchain_lock=TOOLCHAIN,
        phase0_root=ROOT,
    )
    assert not result.valid
    assert any("generation metadata" in problem for problem in result.problems)


def test_linux_opa_hash_is_pinned():
    assert opa_expected_sha256(TOOLCHAIN, "linux_amd64") == CONFIG["isolation"]["opa_linux_amd64_sha256"]
    assert opa_expected_sha256(TOOLCHAIN, "windows_amd64") == "ceac79fc9f9ee73a27429e8f291f8841d6638768db2e93be2bab277f5fdfaf1c"


def test_capabilities_exclude_network_and_runtime_builtins(tmp_path):
    valid, problems = verify_capabilities(ROOT / "policy" / "capabilities.json")
    assert valid, problems
    document = load_json(ROOT / "policy" / "capabilities.json")
    document["builtins"].append({"name": "http.send", "decl": {"args": []}})
    changed = tmp_path / "capabilities.json"
    write_json(changed, document)
    valid, problems = verify_capabilities(changed)
    assert not valid
    assert any("http.send" in problem for problem in problems)
