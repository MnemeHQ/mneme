from __future__ import annotations

import json
from pathlib import Path

from adapter_ot import integrity_ot
from adapter_ot.phase0_reuse import verify_phase0_reuse
from conftest import OT_ROOT


def _entry(plan_path: Path, *, class_="toolchain_generated_opentofu", generation_block=None, **overrides):
    entry = {
        "case_id": "P1",
        "fixture": "fixtures/compliant.plan.json",
        "class": class_,
        "genuine_opentofu_output": class_ == "toolchain_generated_opentofu",
        "fixture_sha256": __import__("hashlib").sha256(plan_path.read_bytes()).hexdigest(),
        "generated_plan_sha256": __import__("hashlib").sha256(plan_path.read_bytes()).hexdigest(),
        "base_plan_sha256": None,
        "mutation": None,
        "generation": generation_block,
    }
    entry.update(overrides)
    return entry


def _generation(lock):
    return {
        "producer": "opentofu",
        "tofu_version": lock["tofu"]["version"],
        "aws_provider_version": lock["aws_provider"]["version"],
        "provider_lock_sha256": lock["aws_provider"]["lock_file_sha256"],
        "plan_format_version": lock["plan_format_version"],
        "generator": "fixtures/generate_fixtures_ot.py",
    }


def test_toolchain_lock_schema_is_valid(tmp_path, lock):
    result = integrity_ot.verify_toolchain_ot(lock_path=OT_ROOT / "toolchain.lock.json")
    assert result.valid is True


def test_generated_provenance_is_valid(tmp_path, lock):
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"format_version": "1.2"}), encoding="utf-8")
    entry = _entry(plan, generation_block=_generation(lock))
    result = integrity_ot.verify_fixture_provenance_ot(
        plan_path=plan,
        relative_fixture="fixtures/compliant.plan.json",
        provenance=entry,
        toolchain_lock=lock,
        ot_root=OT_ROOT,
    )
    assert result.valid is True


def test_generated_provenance_rejects_wrong_version(tmp_path, lock):
    plan = tmp_path / "plan.json"
    plan.write_text("{}", encoding="utf-8")
    entry = _entry(plan, generation_block={**_generation(lock), "tofu_version": "1.17.2"})
    result = integrity_ot.verify_fixture_provenance_ot(
        plan_path=plan,
        relative_fixture="fixtures/compliant.plan.json",
        provenance=entry,
        toolchain_lock=lock,
        ot_root=OT_ROOT,
    )
    assert result.valid is False


def test_generated_provenance_rejects_base_hash(tmp_path, lock):
    plan = tmp_path / "plan.json"
    plan.write_text("{}", encoding="utf-8")
    entry = _entry(plan, generation_block=_generation(lock), base_plan_sha256="a" * 64)
    result = integrity_ot.verify_fixture_provenance_ot(
        plan_path=plan,
        relative_fixture="fixtures/compliant.plan.json",
        provenance=entry,
        toolchain_lock=lock,
        ot_root=OT_ROOT,
    )
    assert result.valid is False


def test_synthetic_fault_requires_base_and_mutation(tmp_path, lock):
    plan = tmp_path / "plan.json"
    plan.write_text("{}", encoding="utf-8")
    entry = _entry(
        plan,
        class_="synthetic_fault_injection",
        generation_block=None,
        genuine_opentofu_output=False,
        generated_plan_sha256=None,
        base_plan_sha256="a1" * 32,
        mutation={"path": "errored", "before": False, "after": True},
    )
    result = integrity_ot.verify_fixture_provenance_ot(
        plan_path=plan,
        relative_fixture="fixtures/compliant.plan.json",
        provenance=entry,
        toolchain_lock=lock,
        ot_root=OT_ROOT,
    )
    assert result.valid is True


def test_synthetic_fault_without_mutation_is_rejected(tmp_path, lock):
    plan = tmp_path / "plan.json"
    plan.write_text("{}", encoding="utf-8")
    entry = _entry(
        plan,
        class_="synthetic_fault_injection",
        generation_block=None,
        genuine_opentofu_output=False,
        generated_plan_sha256=None,
        base_plan_sha256="a1" * 32,
        mutation=None,
    )
    result = integrity_ot.verify_fixture_provenance_ot(
        plan_path=plan,
        relative_fixture="fixtures/compliant.plan.json",
        provenance=entry,
        toolchain_lock=lock,
        ot_root=OT_ROOT,
    )
    assert result.valid is False


def test_skeleton_cannot_claim_generated_hash(tmp_path, lock):
    plan = tmp_path / "plan.json"
    plan.write_text("{}", encoding="utf-8")
    entry = _entry(
        plan,
        class_="synthetic_skeleton",
        generation_block=None,
        genuine_opentofu_output=False,
        generated_plan_sha256="a" * 64,
    )
    result = integrity_ot.verify_fixture_provenance_ot(
        plan_path=plan,
        relative_fixture="fixtures/compliant.plan.json",
        provenance=entry,
        toolchain_lock=lock,
        ot_root=OT_ROOT,
    )
    assert result.valid is False


def test_phase0_reuse_manifest_matches_lock():
    lock = json.loads((OT_ROOT / "experiment.lock.json").read_text(encoding="utf-8"))
    ok, problems = verify_phase0_reuse(lock["phase0_reuse"])
    assert ok is True, problems
