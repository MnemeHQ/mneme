from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import run_matrix
from adapter.primitives import load_json, policy_bundle_digest, sha256_file
from adapter.revision import snapshot_digest

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OPA = Path(r"C:\Users\hi\AppData\Local\Temp\opencode\inf-e1-toolchain-20261201\bin\opa.exe")
REVISION = "a" * 40


def opa_path() -> Path | None:
    candidates = [os.environ.get("INF_E1_OPA"), str(DEFAULT_OPA), shutil.which("opa")]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return Path(candidate)
    return None


def isolation_record(
    tmp_path: Path,
    *,
    revision: str | None = None,
    snapshot_sha256: str | None = None,
) -> Path:
    config = load_json(ROOT / "experiment.lock.json")
    record = {
        "mode": "docker_network_none",
        "network_mode": "none",
        "verified": True,
        "container_image": config["isolation"]["container_image"],
        "opa_linux_amd64_sha256": config["isolation"]["opa_linux_amd64_sha256"],
        "probe": {"dns": "blocked:gaierror", "tcp": "blocked:OSError", "blocked": True},
        "implementation_revision": revision,
        "execution_snapshot_sha256": snapshot_sha256,
    }
    path = tmp_path / "isolation.json"
    path.write_text(json.dumps(record), encoding="utf-8", newline="\n")
    return path


def revision_record(
    *,
    revision: str = REVISION,
    clean: bool = True,
    digest: str | None = None,
    read_only: bool = True,
) -> dict:
    return {
        "schema": "mneme.inf-e1.revision-record/v0",
        "phase": 0,
        "revision": revision,
        "clean": clean,
        "snapshot_sha256": digest if digest is not None else snapshot_digest(ROOT),
        "file_count": 1,
        "commit_timestamp": "2026-12-01T00:00:00Z",
        "read_only": read_only,
        "source": "git_archive",
    }


@pytest.fixture
def final_environment(tmp_path, monkeypatch):
    opa = opa_path()
    if opa is None:
        pytest.skip("pinned OPA is not available")
    monkeypatch.setattr(
        run_matrix,
        "probe_network",
        lambda: {"dns": "blocked:gaierror", "tcp": "blocked:OSError", "blocked": True},
    )
    monkeypatch.setattr("adapter.revision.snapshot_is_read_only", lambda _root: True)
    return opa, isolation_record(tmp_path), tmp_path


def run_final(
    *,
    opa: Path,
    isolation_path: Path,
    output: Path,
    revision_path: Path | None = None,
    expected_revision: str | None = REVISION,
    owner_approval: Path | None = None,
) -> int:
    args = [
        "--final",
        "--opa",
        str(opa),
        "--output",
        str(output),
        "--isolation-record",
        str(isolation_path),
    ]
    if expected_revision is not None:
        args.extend(["--expected-revision", expected_revision])
    if revision_path is not None:
        args.extend(["--revision-record", str(revision_path)])
    if owner_approval is not None:
        args.extend(["--owner-approval", str(owner_approval)])
    return run_matrix.main(args)


def test_final_blocks_on_missing_revision_record(final_environment, capsys):
    opa, isolation_path, tmp_path = final_environment
    code = run_final(
        opa=opa,
        isolation_path=isolation_path,
        output=tmp_path / "out",
    )
    captured = capsys.readouterr().out
    assert code == 2
    assert "no revision record was supplied" in captured
    assert not (tmp_path / "out" / "summary.json").exists()


def test_final_blocks_on_revision_mismatch(final_environment, capsys):
    opa, isolation_path, tmp_path = final_environment
    record_path = tmp_path / "revision.json"
    record_path.write_text(
        json.dumps(revision_record(revision="b" * 40)), encoding="utf-8", newline="\n"
    )
    code = run_final(
        opa=opa,
        isolation_path=isolation_path,
        output=tmp_path / "out",
        revision_path=record_path,
    )
    captured = capsys.readouterr().out
    assert code == 2
    assert "does not match the expected revision" in captured


def test_final_blocks_on_dirty_source(final_environment, capsys):
    opa, isolation_path, tmp_path = final_environment
    record_path = tmp_path / "revision.json"
    record_path.write_text(
        json.dumps(revision_record(clean=False)), encoding="utf-8", newline="\n"
    )
    code = run_final(
        opa=opa,
        isolation_path=isolation_path,
        output=tmp_path / "out",
        revision_path=record_path,
    )
    captured = capsys.readouterr().out
    assert code == 2
    assert "clean source tree" in captured


def test_final_blocks_on_snapshot_digest_mismatch(final_environment, capsys):
    opa, isolation_path, tmp_path = final_environment
    record_path = tmp_path / "revision.json"
    record_path.write_text(
        json.dumps(revision_record(digest="0" * 64)), encoding="utf-8", newline="\n"
    )
    code = run_final(
        opa=opa,
        isolation_path=isolation_path,
        output=tmp_path / "out",
        revision_path=record_path,
    )
    captured = capsys.readouterr().out
    assert code == 2
    assert "snapshot digest does not match" in captured


def test_final_blocks_on_non_read_only_snapshot(final_environment, capsys):
    opa, isolation_path, tmp_path = final_environment
    record_path = tmp_path / "revision.json"
    record_path.write_text(
        json.dumps(revision_record(read_only=False)), encoding="utf-8", newline="\n"
    )
    code = run_final(
        opa=opa,
        isolation_path=isolation_path,
        output=tmp_path / "out",
        revision_path=record_path,
    )
    captured = capsys.readouterr().out
    assert code == 2
    assert "read-only snapshot" in captured


def test_final_blocks_without_external_owner_approval(final_environment, capsys):
    opa, isolation_path, tmp_path = final_environment
    record_path = tmp_path / "revision.json"
    record_path.write_text(
        json.dumps(revision_record()), encoding="utf-8", newline="\n"
    )
    code = run_final(
        opa=opa,
        isolation_path=isolation_path,
        output=tmp_path / "out",
        revision_path=record_path,
    )
    captured = capsys.readouterr().out
    assert code == 2
    assert "external owner approval document" in captured


def test_final_blocks_when_approval_is_inside_snapshot(final_environment, capsys):
    opa, isolation_path, tmp_path = final_environment
    record_path = tmp_path / "revision.json"
    record_path.write_text(
        json.dumps(revision_record()), encoding="utf-8", newline="\n"
    )
    inside = ROOT / "policy" / "bindings" / "candidate.json"
    code = run_final(
        opa=opa,
        isolation_path=isolation_path,
        output=tmp_path / "out",
        revision_path=record_path,
        owner_approval=inside,
    )
    captured = capsys.readouterr().out
    assert code == 2
    assert "outside the implementation snapshot" in captured


def current_revision() -> str:
    return subprocess.run(
        ["git", "-C", str(ROOT.parents[2]), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


def test_valid_external_approval_passes_binding_gate_but_not_toolchain_gate(
    tmp_path, monkeypatch, capsys
):
    opa = opa_path()
    if opa is None:
        pytest.skip("pinned OPA is not available")
    revision = current_revision()
    digest = snapshot_digest(ROOT)
    monkeypatch.setattr(
        run_matrix,
        "probe_network",
        lambda: {"dns": "blocked:gaierror", "tcp": "blocked:OSError", "blocked": True},
    )
    monkeypatch.setattr("adapter.revision.snapshot_is_read_only", lambda _root: True)
    isolation_path = isolation_record(
        tmp_path, revision=revision, snapshot_sha256=digest
    )
    record_path = tmp_path / "revision.json"
    record_path.write_text(
        json.dumps(
            {
                **revision_record(revision=revision, digest=digest),
                "commit_timestamp": "2026-12-01T00:00:00Z",
            }
        ),
        encoding="utf-8",
        newline="\n",
    )
    candidate = load_json(ROOT / "policy" / "bindings" / "candidate.json")
    approval = {
        "schema": "mneme.inf-e1.owner-approval/v0",
        "phase": 0,
        "status": "approved",
        "implementation_revision": revision,
        "config_lock_sha256": sha256_file(ROOT / "experiment.lock.json"),
        "policy_digest": policy_bundle_digest(ROOT / "policy"),
        "bindings": [
            {
                "decision_id": binding["decision_id"],
                "decision_version_id": binding["decision_version_id"],
                "external_policy_entrypoint": binding["external_policy_entrypoint"],
                "binding_id": binding["binding_id"],
            }
            for binding in candidate["bindings"]
        ],
        "approval": {
            "approved_by": "review-human",
            "approved_at": "2030-01-01T00:00:00Z",
            "approval_reference": "#857",
        },
    }
    approval_path = tmp_path / "owner-approval.json"
    approval_path.write_text(json.dumps(approval), encoding="utf-8", newline="\n")
    code = run_final(
        opa=opa,
        isolation_path=isolation_path,
        output=tmp_path / "out",
        revision_path=record_path,
        expected_revision=revision,
        owner_approval=approval_path,
    )
    captured = capsys.readouterr().out
    assert code == 2
    assert "Terraform binary" in captured
    assert "binding set status is 'unbound'" not in captured
    assert "owner approval:" not in captured
    assert "revision verification:" not in captured
    assert not (tmp_path / "out" / "summary.json").exists()

