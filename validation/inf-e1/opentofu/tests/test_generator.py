from __future__ import annotations

import json
from pathlib import Path

from adapter_ot.phase0_reuse import phase0_primitives
from fixtures import generate_fixtures_ot as gen


def _workspace(tmp_path: Path) -> tuple[Path, str]:
    workspace = tmp_path / "init"
    workspace.mkdir()
    lock = workspace / ".terraform.lock.hcl"
    lock.write_text("approved-lock\n", encoding="utf-8")
    return workspace, phase0_primitives.sha256_file(lock)


def test_initialization_preserves_approved_lock(tmp_path, monkeypatch):
    workspace, approved = _workspace(tmp_path)

    def no_change(argv, cwd, env):
        return b""

    monkeypatch.setattr(gen, "_run", no_change)
    result = gen.initialize_disposable(
        tofu=tmp_path / "tofu",
        workspace=workspace,
        env={},
        approved_lock_sha256=approved,
    )
    assert result["lock_equal"] is True
    assert result["lock_after_sha256"] == approved
    assert result["immutability_claimed"] is False


def test_initialization_cannot_replace_approved_lock(tmp_path, monkeypatch):
    workspace, approved = _workspace(tmp_path)

    def replace_lock(argv, cwd, env):
        (workspace / ".terraform.lock.hcl").write_text("replacement-lock\n", encoding="utf-8")
        return b""

    monkeypatch.setattr(gen, "_run", replace_lock)
    try:
        gen.initialize_disposable(
            tofu=tmp_path / "tofu",
            workspace=workspace,
            env={},
            approved_lock_sha256=approved,
        )
    except SystemExit as exc:
        assert "changed the approved lock" in str(exc)
    else:
        raise AssertionError("initialization must fail when the lock changes")


def test_initialization_cannot_discard_approved_lock(tmp_path, monkeypatch):
    workspace, approved = _workspace(tmp_path)

    def discard_lock(argv, cwd, env):
        (workspace / ".terraform.lock.hcl").unlink()
        return b""

    monkeypatch.setattr(gen, "_run", discard_lock)
    try:
        gen.initialize_disposable(
            tofu=tmp_path / "tofu",
            workspace=workspace,
            env={},
            approved_lock_sha256=approved,
        )
    except (SystemExit, FileNotFoundError):
        pass
    else:
        raise AssertionError("initialization must fail when the lock disappears")


def test_freeze_records_lock_and_initialization(tmp_path):
    workspace, approved = _workspace(tmp_path)
    provider = workspace / ".terraform" / "providers" / "registry.terraform.io" / "hashicorp" / "aws" / "6.74.0" / "linux_amd64"
    provider.mkdir(parents=True)
    (provider / "terraform-provider-aws_v6.74.0_x5").write_bytes(b"provider")
    out = tmp_path / "freeze.json"
    manifest = gen.freeze_initialized_inputs(
        workspace=workspace,
        out_path=out,
        initialization={"lock_equal": True, "approved_lock_sha256": approved},
        metadata={"producer": "opentofu"},
    )
    assert manifest["schema"] == "mneme.inf-e1.opentofu.initialized-input-freeze/v0"
    paths = {entry["path"] for entry in manifest["files"]}
    assert ".terraform.lock.hcl" in paths
    assert any(path.endswith("terraform-provider-aws_v6.74.0_x5") for path in paths)
    assert json.loads(out.read_text(encoding="utf-8"))["initialization"]["lock_equal"] is True


def test_generation_evidence_binds_plan_show_and_a7(tmp_path):
    from adapter_ot import schemas
    from conftest import step

    plan = tmp_path / "plan.tfplan"
    plan.write_bytes(b"plan")
    plan_json = tmp_path / "plan.json"
    plan_json.write_text("{}", encoding="utf-8")
    steps = {"plan": step("plan"), "show": step("show")}
    out = tmp_path / "generation.json"
    evidence = gen.write_generation_evidence(
        out_path=out,
        case_id="P1",
        plan_file=plan,
        plan_json=plan_json,
        steps=steps,
        initialization={"lock_equal": True},
        freeze_manifest_sha256="a1" * 32,
        output_dir=tmp_path,
        owner_acceptance_ref="MnemeHQ/mneme-enterprise#32",
    )
    assert evidence["a7"]["init_executed_during_evaluation"] is False
    assert evidence["evaluation"]["plan_json_source"] == "show_stdout"
    assert schemas.validate_generation(evidence).valid is True
