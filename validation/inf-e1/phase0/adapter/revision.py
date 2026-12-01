"""Repository revision and read-only execution-snapshot verification.

The final experiment must run from the exact reviewed implementation revision,
not from a moving worktree and not from a caller-supplied "observed" value. This
module verifies the Git revision and clean state on the host, creates a
read-only snapshot from that revision, hashes the snapshot, and verifies the
snapshot record inside the final container.

Nothing here authenticates a human or replaces the owner-approval document; it
only establishes which source bytes the isolated process actually loaded.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import io
import re
import subprocess
import tarfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REVISION_RE = re.compile(r"^[0-9a-f]{40}$")


def is_revision(value: Any) -> bool:
    return isinstance(value, str) and bool(REVISION_RE.fullmatch(value))


def _git(repo_root: Path, *args: str, timeout: float = 120.0) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(repo_root), *args],
        capture_output=True,
        text=False,
        timeout=timeout,
        check=False,
    )


def _parse_timestamp(value: Any) -> dt.datetime | None:
    if not isinstance(value, str) or not value:
        return None
    text = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        parsed = dt.datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(dt.UTC)


@dataclass(frozen=True)
class RepositoryRevision:
    valid: bool
    expected_revision: str | None
    observed_revision: str | None
    clean: bool | None
    problems: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "expected_revision": self.expected_revision,
            "observed_revision": self.observed_revision,
            "clean": self.clean,
            "problems": list(self.problems),
        }


def verify_repository_revision(
    repo_root: Path,
    expected_revision: str | None,
) -> RepositoryRevision:
    problems: list[str] = []
    if not is_revision(expected_revision):
        return RepositoryRevision(
            False,
            expected_revision,
            None,
            None,
            ("expected_revision is missing or not a full 40-hex Git revision",),
        )
    head = _git(repo_root, "rev-parse", "HEAD")
    observed = head.stdout.decode("utf-8", "replace").strip() if head.returncode == 0 else None
    if observed is None:
        problems.append("git rev-parse HEAD failed")
    elif observed != expected_revision:
        problems.append("repository HEAD does not match expected_revision")
    status = _git(repo_root, "status", "--porcelain=v1", "--untracked-files=all")
    if status.returncode != 0:
        problems.append("git status failed")
        clean = None
    else:
        dirty = status.stdout.decode("utf-8", "replace").strip()
        clean = not bool(dirty)
        if not clean:
            problems.append("repository worktree is dirty or has untracked files")
    return RepositoryRevision(
        valid=not problems,
        expected_revision=expected_revision,
        observed_revision=observed,
        clean=clean,
        problems=tuple(problems),
    )


def snapshot_digest(root: Path) -> str:
    """SHA-256 over sorted relative paths and exact file bytes.

    The snapshot comes from ``git archive`` so it contains tracked files only;
    ``.git`` is excluded defensively. No other path is excluded: a runtime cache
    appearing in the snapshot is a digest mismatch, not something to ignore.
    """
    digest = hashlib.sha256()
    root = Path(root).resolve()
    paths = [p for p in root.rglob("*") if p.is_file()]
    paths.sort(key=lambda p: p.relative_to(root).as_posix())
    for path in paths:
        rel = path.relative_to(root)
        if rel.parts and rel.parts[0] == ".git":
            continue
        digest.update(rel.as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def commit_timestamp(repo_root: Path, revision: str) -> str | None:
    proc = _git(repo_root, "show", "-s", "--format=%cI", revision)
    if proc.returncode != 0:
        return None
    value = proc.stdout.decode("utf-8", "replace").strip()
    return value or None


def create_snapshot(
    *,
    repo_root: Path,
    revision: str,
    destination: Path,
    snapshot_path: Path | None = None,
) -> dict[str, Any]:
    """Create a tracked-files-only snapshot and return its binding record.

    ``snapshot_path`` selects the subtree that will be mounted for execution;
    the recorded SHA-256 covers exactly that subtree.
    """
    if not is_revision(revision):
        raise ValueError("revision must be a full 40-hex Git revision")
    archive = _git(repo_root, "archive", "--format=tar", revision)
    if archive.returncode != 0:
        raise RuntimeError(
            "git archive failed: "
            + archive.stderr.decode("utf-8", "replace").strip()
        )
    destination = Path(destination)
    if destination.exists():
        if any(destination.iterdir()):
            raise FileExistsError(destination)
    else:
        destination.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(archive.stdout), mode="r:") as tar:
        tar.extractall(destination, filter="data")
    bound_root = Path(snapshot_path) if snapshot_path is not None else destination
    if not bound_root.exists():
        raise FileNotFoundError(bound_root)
    files = [p for p in bound_root.rglob("*") if p.is_file()]
    relative = (
        bound_root.relative_to(destination).as_posix()
        if bound_root != destination
        else "."
    )
    return {
        "schema": "mneme.inf-e1.revision-record/v0",
        "phase": 0,
        "revision": revision,
        "clean": True,
        "snapshot_sha256": snapshot_digest(bound_root),
        "snapshot_path": relative,
        "file_count": len(files),
        "commit_timestamp": commit_timestamp(repo_root, revision),
        "read_only": True,
        "source": "git_archive",
        "verified_at": (
            dt.datetime.now(dt.UTC)
            .isoformat(timespec="seconds")
            .replace("+00:00", "Z")
        ),
    }


def snapshot_is_read_only(root: Path) -> bool:
    """Check Linux mountinfo for a read-only mount at ``root``.

    Native Windows cannot satisfy the final-run requirement and returns False.
    The final matrix runs inside Docker with the snapshot mounted ``:ro``.
    """
    mountinfo = Path("/proc/self/mountinfo")
    if not mountinfo.is_file():
        return False
    target = Path(root).resolve()
    for line in mountinfo.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = line.split()
        if len(parts) < 6:
            continue
        try:
            mount_point = Path(parts[4]).resolve()
        except OSError:
            continue
        if mount_point != target:
            continue
        options = parts[5].split(",")
        return "ro" in options
    return False


@dataclass(frozen=True)
class RevisionVerification:
    verified: bool
    status: str
    expected_revision: str | None
    observed_revision: str | None
    clean: bool | None
    snapshot_sha256: str | None
    read_only: bool | None
    commit_timestamp: str | None
    problems: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "verified": self.verified,
            "status": self.status,
            "expected_revision": self.expected_revision,
            "observed_revision": self.observed_revision,
            "clean": self.clean,
            "snapshot_sha256": self.snapshot_sha256,
            "read_only": self.read_only,
            "commit_timestamp": self.commit_timestamp,
            "problems": list(self.problems),
        }


def verify_revision_record(
    record: Any,
    *,
    expected_revision: str | None,
    snapshot_root: Path,
    require_read_only: bool,
) -> RevisionVerification:
    if not isinstance(record, dict):
        status = "missing" if expected_revision else "unverified"
        problems = (
            ("no revision record was supplied",)
            if expected_revision
            else ("no revision verification was requested",)
        )
        return RevisionVerification(
            False, status, expected_revision, None, None, None, None, None, problems
        )
    problems: list[str] = []
    observed = record.get("revision")
    if not is_revision(observed):
        problems.append("revision record revision is missing or malformed")
    if not is_revision(expected_revision):
        problems.append("expected_revision is missing or malformed")
    elif observed != expected_revision:
        problems.append("observed revision does not match the expected revision")
    clean = record.get("clean")
    if clean is not True:
        problems.append("revision record does not attest a clean source tree")
    snapshot_hash = record.get("snapshot_sha256")
    actual_snapshot_hash = snapshot_digest(snapshot_root)
    if not isinstance(snapshot_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", snapshot_hash):
        problems.append("revision record snapshot_sha256 is missing or malformed")
    elif snapshot_hash != actual_snapshot_hash:
        problems.append("execution snapshot digest does not match the verified revision")
    if not isinstance(record.get("commit_timestamp"), str) or _parse_timestamp(
        record.get("commit_timestamp")
    ) is None:
        problems.append("revision record commit_timestamp is missing or malformed")
    read_only = record.get("read_only")
    if read_only is not True:
        problems.append("revision record does not attest a read-only snapshot")
    if require_read_only and not snapshot_is_read_only(snapshot_root):
        problems.append("execution snapshot is not mounted read-only")
        read_only = False
    if record.get("file_count") is None or not isinstance(record.get("file_count"), int):
        problems.append("revision record file_count is missing")
    if problems:
        if any("dirty" in p or "clean" in p for p in problems):
            status = "dirty"
        elif any("snapshot digest" in p or "read-only" in p for p in problems):
            status = "snapshot_mismatch"
        elif any("does not match" in p for p in problems):
            status = "mismatch"
        else:
            status = "invalid"
    else:
        status = "verified"
    return RevisionVerification(
        verified=not problems,
        status=status,
        expected_revision=expected_revision,
        observed_revision=observed if isinstance(observed, str) else None,
        clean=clean if isinstance(clean, bool) else None,
        snapshot_sha256=snapshot_hash if isinstance(snapshot_hash, str) else None,
        read_only=bool(read_only),
        commit_timestamp=(
            record.get("commit_timestamp")
            if isinstance(record.get("commit_timestamp"), str)
            else None
        ),
        problems=tuple(problems),
    )
