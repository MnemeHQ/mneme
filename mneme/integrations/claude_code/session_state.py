"""ADR-021 session state: baseline capture and session-delta attribution.

One snapshot per (repository root, Claude session_id), stored outside the
governed repository in the platform temp directory. The snapshot records
SHA-256, size, and UTF-8 body for every tracked and untracked-but-not-ignored
artifact under the policy root, within per-artifact and total budgets;
oversized or non-text artifacts are hash-only.

The delta attributes to the session exactly what ADR-018 attributes to an
edit: inserted or replaced lines of a deterministic diff between the
baseline body and the current body. New artifacts introduce everything;
deleted artifacts introduce nothing and are reported separately so that
deletion-only remediation can never be blocked.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

SNAPSHOT_VERSION = 1
SNAPSHOT_DIR_NAME = "mneme-sessions"
MAX_FILE_BYTES = 256 * 1024            # per-artifact body budget
MAX_TOTAL_BYTES = 32 * 1024 * 1024     # aggregate body budget
STALE_SNAPSHOT_SECONDS = 7 * 24 * 3600


@dataclass
class SessionDelta:
    new: List[str] = field(default_factory=list)
    modified: Dict[str, str] = field(default_factory=dict)   # rel -> introduced text
    deleted: List[str] = field(default_factory=list)
    skipped: Dict[str, str] = field(default_factory=dict)  # rel -> reason
    renamed: Dict[str, str] = field(default_factory=dict)  # new rel -> vanished source rel


def state_dir() -> Path:
    override = os.environ.get("MNEME_SESSION_STATE_DIR")
    base = Path(override) if override else Path(tempfile.gettempdir())
    return base / SNAPSHOT_DIR_NAME


def _root_key(root: Path) -> str:
    return hashlib.sha256(str(root.resolve()).encode("utf-8")).hexdigest()[:16]


def _safe_session_id(session_id: str) -> str:
    cleaned = "".join(c if c.isalnum() or c in "-_" else "_" for c in session_id)
    return cleaned[:80] or "unknown"


def snapshot_path(root: Path, session_id: str) -> Path:
    return (
        state_dir()
        / f"{_root_key(root)}-{_safe_session_id(session_id)}.json"
    )


# Non-blocking Stop notes (ADR-021 degraded states, warn-mode reports) may
# continue the turn at most this many times per session, whatever their
# text. The bound is content-independent: varying sizes, filenames or reasons
# cannot re-arm it.
STOP_NOTE_CONTINUATION_BUDGET = 2
_STOP_NOTE_SLOT_MARKER = ".stop-note-slot-"
_NOTE_HASH_RE = re.compile(r"[0-9a-f]{64}")


def stop_note_slot_paths(root: Path, session_id: str) -> List[Path]:
    """One claim file per budget unit for this (root, session).

    Each slot is created with O_CREAT|O_EXCL, so a slot can be spent exactly
    once even under concurrent Stop hooks: there is no read-modify-write.
    Slot files deliberately do not end in ``.json``, so ``cleanup_stale``
    (which ages out snapshots) never removes them; a resumed session cannot
    regain its budget. They are at most STOP_NOTE_CONTINUATION_BUDGET files
    of 64 bytes per session.
    """
    snap = snapshot_path(root, session_id)
    return [
        snap.with_name(f"{snap.stem}{_STOP_NOTE_SLOT_MARKER}{i}")
        for i in range(STOP_NOTE_CONTINUATION_BUDGET)
    ]


def _note_key(message: str) -> str:
    return hashlib.sha256(message.encode("utf-8")).hexdigest()


def _read_slot(path: Path) -> Optional[str]:
    """Untrusted read of one spent slot. Returns its note hash, or None when
    the slot is not a regular file or does not hold exactly one lowercase
    hex SHA-256 digest."""
    st = path.lstat()  # FileNotFoundError propagates: slot is unspent
    if not stat.S_ISREG(st.st_mode) or st.st_size != 64:
        return None
    with open(path, "rb") as fh:
        raw = fh.read(65)
    try:
        text = raw.decode("ascii")
    except UnicodeError:
        return None
    return text if _NOTE_HASH_RE.fullmatch(text) else None


def claim_stop_note_continuation(root: Path, session_id: str, message: str) -> bool:
    """Spend one unit of the session's note-continuation budget.

    True only when every spent slot is well formed (contiguous from slot 0,
    each a unique lowercase-hex SHA-256), ``message`` was not already shown,
    a slot remains, and that slot was exclusively created and fully written
    BEFORE the caller continues the turn. Every other outcome, including a
    lost race for the slot, is False: the caller must then deliver the note
    without continuing the turn.
    """
    paths = stop_note_slot_paths(root, session_id)
    seen: List[str] = []
    free: Optional[Path] = None
    try:
        for path in paths:
            try:
                key = _read_slot(path)
            except FileNotFoundError:
                if free is None:
                    free = path
                continue
            if free is not None or key is None or key in seen:
                return False  # gap, malformed slot or duplicate: fail closed
            seen.append(key)
        # Strict enumeration: os.listdir raises on an unreadable directory
        # (unlike Path.glob, which swallows it), so a hidden extra slot can
        # never be missed. Only a missing state dir means "no slots yet".
        prefix = paths[0].name.rsplit(_STOP_NOTE_SLOT_MARKER, 1)[0] + _STOP_NOTE_SLOT_MARKER
        expected = {p.name for p in paths}
        try:
            names = os.listdir(paths[0].parent)
        except FileNotFoundError:
            names = []
        if any(n.startswith(prefix) and n not in expected for n in names):
            return False
    except OSError:
        return False

    key = _note_key(message)
    if key in seen or free is None:
        return False
    try:
        free.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(
            str(free),
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0),
            0o600,
        )
    except OSError:  # includes FileExistsError: a concurrent claim won
        return False
    try:
        data = key.encode("ascii")
        written = os.write(fd, data)
        os.fsync(fd)
    except OSError:
        return False  # the slot stays spent and malformed: fails closed
    finally:
        os.close(fd)
    return written == len(data)


def enumerate_repo_files(root: Path) -> Optional[List[str]]:
    """Policy-root-relative POSIX paths of tracked + untracked-not-ignored files.

    Returns None when git is unavailable or root is not inside a work tree,
    which callers must surface as an explicit operational state.
    """
    if shutil.which("git") is None:
        return None
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z",
             "--cached", "--others", "--exclude-standard"],
            capture_output=True, text=True, check=False, timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    out = []
    for entry in proc.stdout.split("\0"):
        if entry:
            out.append(entry.replace("\\", "/"))
    return sorted(set(out))


def _hash_and_body(path: Path, budget_left: int) -> Dict[str, object]:
    data = path.read_bytes()
    entry: Dict[str, object] = {
        "sha256": hashlib.sha256(data).hexdigest(),
        "size": len(data),
        "content": None,
    }
    if len(data) <= MAX_FILE_BYTES and budget_left >= len(data):
        try:
            entry["content"] = data.decode("utf-8")
        except UnicodeDecodeError:
            entry["content"] = None  # binary artifact: hash-only
    return entry


_UNAVAILABLE_SHA = "unavailable"


def capture_baseline(root: Path) -> Optional[dict]:
    """Snapshot the repository, or None when enumeration itself failed.

    A failed enumeration must never persist as a valid (empty) baseline:
    that would later attribute every real file to whichever session reads
    it. Callers treat None as "no baseline exists".
    """
    files = enumerate_repo_files(root)
    if files is None:
        return None
    entries: Dict[str, dict] = {}
    spent = 0
    for rel in files:
        abs_path = root / rel
        try:
            if not abs_path.is_file():
                continue
            entry = _hash_and_body(abs_path, MAX_TOTAL_BYTES - spent)
            content = entry.get("content")
            if isinstance(content, str):
                spent += len(content.encode("utf-8"))
            entries[rel] = entry
        except OSError:
            # Never omit an artifact we could not read: record a placeholder
            # so a later readable state is reported as unevaluated rather
            # than attributed to the session as new.
            entries[rel] = {
                "sha256": _UNAVAILABLE_SHA,
                "size": -1,
                "content": None,
            }
    return {
        "version": SNAPSHOT_VERSION,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "root": str(Path(root).resolve()),
        "files": entries,
    }


def load_snapshot(path: Path, expected_root: Optional[Path] = None) -> Optional[dict]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None
    if not isinstance(raw, dict):
        return None
    if raw.get("version") != SNAPSHOT_VERSION:
        return None
    if not isinstance(raw.get("files"), dict):
        return None
    if expected_root is not None:
        stored_root = raw.get("root")
        if not isinstance(stored_root, str):
            return None
        try:
            if Path(stored_root).resolve() != Path(expected_root).resolve():
                return None
        except OSError:
            return None
    return raw


def save_snapshot(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def cleanup_stale(max_age_seconds: int = STALE_SNAPSHOT_SECONDS) -> List[str]:
    removed: List[str] = []
    directory = state_dir()
    try:
        now = time.time()
        # Only snapshots age out. Stop-note budget slots are not ``*.json`` and
        # are kept for the life of the session id (see stop_note_slot_paths).
        for p in directory.glob("*.json"):
            try:
                if now - p.stat().st_mtime > max_age_seconds:
                    p.unlink(missing_ok=True)
                    removed.append(p.name)
            except OSError:
                continue
    except OSError:
        pass
    return removed


def _is_snapshot_artifact(root: Path, rel: str) -> bool:
    """True when a repository-relative path lands in the snapshot store.

    Guards against MNEME_SESSION_STATE_DIR being placed inside the governed
    tree: snapshots must never audit themselves or they would perpetually
    appear as session deltas.
    """
    try:
        resolved = (root / rel).resolve()
        return state_dir() in resolved.parents
    except OSError:
        return False


def compute_session_delta(
    root: Path,
    baseline: dict,
    current_files: Optional[List[str]] = None,
) -> SessionDelta:
    """Diff current repository state against the baseline snapshot."""
    # Local import keeps this module decoupled from the hook shim's CLI surface.
    from mneme.integrations.claude_code.hook import introduced_between

    delta = SessionDelta()
    before_files: Dict[str, dict] = baseline.get("files", {})
    after_names = current_files if current_files is not None else (enumerate_repo_files(root) or [])
    after_names = [rel for rel in after_names if not _is_snapshot_artifact(root, rel)]

    # Exact-content move detection: a baseline path that has vanished while
    # its byte-identical content reappears at a new path is a rename/move of
    # pre-session content. Attributing the whole target to the session would
    # blame pre-existing lines on this session (the ADR-018 wall at a new
    # boundary). Only exact vanished-source matches qualify; copies from live
    # sources stay fully attributed (conservative direction).
    #
    # Provenance is never guessed: when several vanished paths share the same
    # bytes, no single source can be proven, so the target is reported as an
    # ambiguous, unevaluated delta instead of being paired with whichever
    # identical source happened to be enumerated first (the choice would
    # decide the ADR-020 applicability verdict).
    current_set = set(after_names)
    vanished_by_sha: Dict[str, List[str]] = {}
    for old_rel, entry in before_files.items():
        if old_rel not in current_set and isinstance(entry.get("sha256"), str):
            vanished_by_sha.setdefault(entry["sha256"], []).append(old_rel)
    renamed: Dict[str, str] = {}

    for rel in after_names:
        abs_path = root / rel
        before = before_files.get(rel)
        try:
            if not abs_path.is_file():
                if before is not None:
                    delta.deleted.append(rel)
                continue
            data = abs_path.read_bytes()
        except OSError as exc:
            delta.skipped[rel] = f"unreadable during evaluation: {exc}"
            continue
        current_sha = hashlib.sha256(data).hexdigest()

        if before is None:
            sources = vanished_by_sha.get(current_sha)
            if sources and len(sources) == 1:
                renamed[rel] = sources.pop()
                continue
            if sources:
                delta.skipped[rel] = (
                    "ambiguous rename provenance: content matches "
                    f"{len(sources)} identical pre-session artifacts "
                    f"({', '.join(sorted(sources))}); cannot prove which "
                    "moved, so the session delta was not evaluated"
                )
                continue
            delta.new.append(rel)
            continue

        if before.get("sha256") == current_sha:
            continue

        body = before.get("content")
        if not isinstance(body, str):
            delta.skipped[rel] = (
                "baseline body unavailable (binary artifact or over the "
                "snapshot size budget); session delta not evaluated"
            )
            continue
        try:
            current_text = data.decode("utf-8")
        except UnicodeDecodeError:
            delta.skipped[rel] = (
                "current bytes are not valid UTF-8; session delta not evaluated"
            )
            continue
        introduced = introduced_between(body, current_text)
        if introduced.strip():
            delta.modified[rel] = introduced

    delta.renamed = renamed
    return delta
