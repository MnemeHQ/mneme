from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from adapter.revision import (
    create_snapshot,
    snapshot_digest,
    verify_repository_revision,
    verify_revision_record,
)


def git(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.strip()


def make_repo(tmp_path: Path) -> tuple[Path, str]:
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    git(repo, "config", "user.email", "test@example.invalid")
    git(repo, "config", "user.name", "Test")
    (repo / "file.txt").write_text("hello\n", encoding="utf-8", newline="\n")
    git(repo, "add", "file.txt")
    git(repo, "commit", "-q", "-m", "initial")
    return repo, git(repo, "rev-parse", "HEAD")


def test_clean_repository_revision_is_verified(tmp_path):
    repo, revision = make_repo(tmp_path)
    result = verify_repository_revision(repo, revision)
    assert result.valid, result.problems
    assert result.observed_revision == revision
    assert result.clean is True


def test_wrong_revision_is_rejected(tmp_path):
    repo, revision = make_repo(tmp_path)
    result = verify_repository_revision(repo, "a" * 40)
    assert not result.valid
    assert result.observed_revision == revision
    assert any("does not match" in problem for problem in result.problems)


def test_dirty_tracked_source_is_rejected(tmp_path):
    repo, revision = make_repo(tmp_path)
    (repo / "file.txt").write_text("changed\n", encoding="utf-8", newline="\n")
    result = verify_repository_revision(repo, revision)
    assert not result.valid
    assert result.clean is False
    assert any("dirty" in problem for problem in result.problems)


def test_untracked_source_is_rejected(tmp_path):
    repo, revision = make_repo(tmp_path)
    (repo / "untracked.txt").write_text("new\n", encoding="utf-8", newline="\n")
    result = verify_repository_revision(repo, revision)
    assert not result.valid
    assert result.clean is False


def test_snapshot_is_bound_to_the_revision(tmp_path):
    repo, revision = make_repo(tmp_path)
    destination = tmp_path / "snapshot"
    record = create_snapshot(repo_root=repo, revision=revision, destination=destination)
    assert record["revision"] == revision
    assert record["clean"] is True
    assert record["snapshot_sha256"] == snapshot_digest(destination)
    assert record["file_count"] == 1
    result = verify_revision_record(
        record,
        expected_revision=revision,
        snapshot_root=destination,
        require_read_only=False,
    )
    assert result.verified, result.problems


def test_snapshot_read_only_check_is_enforced(tmp_path, monkeypatch):
    repo, revision = make_repo(tmp_path)
    destination = tmp_path / "snapshot"
    record = create_snapshot(repo_root=repo, revision=revision, destination=destination)
    monkeypatch.setattr("adapter.revision.snapshot_is_read_only", lambda _root: True)
    assert verify_revision_record(
        record,
        expected_revision=revision,
        snapshot_root=destination,
        require_read_only=True,
    ).verified
    monkeypatch.setattr("adapter.revision.snapshot_is_read_only", lambda _root: False)
    result = verify_revision_record(
        record,
        expected_revision=revision,
        snapshot_root=destination,
        require_read_only=True,
    )
    assert not result.verified
    assert any("read-only" in problem for problem in result.problems)


def test_snapshot_subtree_is_bound_to_the_revision(tmp_path):
    repo, revision = make_repo(tmp_path)
    nested = repo / "validation" / "inf-e1" / "phase0"
    nested.mkdir(parents=True)
    (nested / "run_matrix.py").write_text("print('ok')\n", encoding="utf-8", newline="\n")
    git(repo, "add", "validation/inf-e1/phase0/run_matrix.py")
    git(repo, "commit", "-q", "-m", "nested")
    revision = git(repo, "rev-parse", "HEAD")
    destination = tmp_path / "snapshot"
    bound_root = destination / "validation" / "inf-e1" / "phase0"
    record = create_snapshot(
        repo_root=repo,
        revision=revision,
        destination=destination,
        snapshot_path=bound_root,
    )
    assert record["snapshot_path"] == "validation/inf-e1/phase0"
    assert record["snapshot_sha256"] == snapshot_digest(bound_root)
    assert record["file_count"] == 1
    assert verify_revision_record(
        record,
        expected_revision=revision,
        snapshot_root=bound_root,
        require_read_only=False,
    ).verified


def test_missing_record_is_not_a_fallback(tmp_path):
    result = verify_revision_record(
        None,
        expected_revision="a" * 40,
        snapshot_root=tmp_path,
        require_read_only=False,
    )
    assert not result.verified
    assert result.status == "missing"
    assert result.observed_revision is None


def test_mismatched_dirty_and_snapshot_records_are_rejected(tmp_path):
    repo, revision = make_repo(tmp_path)
    destination = tmp_path / "snapshot"
    record = create_snapshot(repo_root=repo, revision=revision, destination=destination)
    wrong = {**record, "revision": "b" * 40}
    assert verify_revision_record(
        wrong,
        expected_revision=revision,
        snapshot_root=destination,
        require_read_only=False,
    ).status == "mismatch"
    dirty = {**record, "clean": False}
    assert verify_revision_record(
        dirty,
        expected_revision=revision,
        snapshot_root=destination,
        require_read_only=False,
    ).status == "dirty"
    bad_digest = {**record, "snapshot_sha256": "0" * 64}
    assert verify_revision_record(
        bad_digest,
        expected_revision=revision,
        snapshot_root=destination,
        require_read_only=False,
    ).status == "snapshot_mismatch"
    not_read_only = {**record, "read_only": False}
    assert not verify_revision_record(
        not_read_only,
        expected_revision=revision,
        snapshot_root=destination,
        require_read_only=False,
    ).verified
    no_timestamp = {**record, "commit_timestamp": None}
    assert not verify_revision_record(
        no_timestamp,
        expected_revision=revision,
        snapshot_root=destination,
        require_read_only=False,
    ).verified
