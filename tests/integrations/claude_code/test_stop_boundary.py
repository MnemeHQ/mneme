"""ADR-021: the Stop completion boundary.

Post-mutation / pre-completion session-delta checks. The boundary blocks the
turn on trusted verdicts over session-introduced lines only, honors
stop_hook_active, and degrades visibly (never a fabricated pass) when
attribution is unavailable.
"""
import io
import json
import subprocess
from pathlib import Path

import pytest

from mneme.integrations.claude_code.hook import handle_event

FIXTURE = Path(__file__).parent / "fixtures" / "project_memory.json"


@pytest.fixture
def repo(tmp_path, monkeypatch):
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.setenv("MNEME_SESSION_STATE_DIR", str(tmp_path / "state"))
    (tmp_path / "state").mkdir()
    subprocess.run(["git", "init", "-q"], cwd=work, check=True)
    subprocess.run(
        ["git", "-C", str(work), "-c", "user.email=t@t", "-c", "user.name=t",
         "commit", "-q", "--allow-empty", "-m", "init"],
        check=True,
    )
    (work / ".mneme").mkdir()
    (work / ".mneme" / "project_memory.json").write_text(
        FIXTURE.read_text(encoding="utf-8"), encoding="utf-8"
    )
    return work


def _stop_event(cwd, **extra):
    event = {
        "hook_event_name": "Stop",
        "session_id": "sess-1",
        "cwd": str(cwd),
    }
    event.update(extra)
    return event


def _session_start(cwd):
    return {
        "hook_event_name": "SessionStart",
        "source": "startup",
        "session_id": "sess-1",
        "cwd": str(cwd),
    }


def _run(event):
    err, out = io.StringIO(), io.StringIO()
    rc = handle_event(event, stderr=err, stdout=out)
    return rc, err.getvalue(), out.getvalue()


class TestBlocking:
    def test_shell_generated_violation_blocks_stop(self, repo):
        assert _run(_session_start(repo))[0] == 0
        # An unsupported indirect mutation lands on disk.
        target = repo / "storage_db.py"
        target.write_text("import psycopg2\n", encoding="utf-8")
        rc, err, out = _run(_stop_event(repo))
        assert rc == 0  # Stop blocks via JSON decision, not exit code
        decision = json.loads(out)
        assert decision["decision"] == "block"
        assert "psycopg2" in decision["reason"]
        assert "storage_db.py" in decision["reason"]

    def test_new_untracked_violation_blocks(self, repo):
        assert _run(_session_start(repo))[0] == 0
        (repo / "fresh_violation.py").write_text("import psycopg2\n", encoding="utf-8")
        rc, _, out = _run(_stop_event(repo))
        assert json.loads(out)["decision"] == "block"

    def test_compliant_session_passes(self, repo):
        assert _run(_session_start(repo))[0] == 0
        (repo / "clean.py").write_text("import sqlite3\n", encoding="utf-8")
        rc, _, out = _run(_stop_event(repo))
        assert rc == 0
        assert out.strip() == ""

    def test_repair_converges_without_new_baseline(self, repo):
        """After a blocked Stop, fixing the delta must let the next Stop pass."""
        assert _run(_session_start(repo))[0] == 0
        (repo / "storage_db.py").write_text("import psycopg2\n", encoding="utf-8")
        rc, _, out = _run(_stop_event(repo))
        assert json.loads(out)["decision"] == "block"
        # Agent repairs.
        (repo / "storage_db.py").write_text("import sqlite3\n", encoding="utf-8")
        rc, _, out = _run(_stop_event(repo))
        assert rc == 0
        assert out.strip() == ""

    def test_multiple_dirty_artifacts_names_the_right_one(self, repo):
        assert _run(_session_start(repo))[0] == 0
        (repo / "fine.py").write_text("ok = True\n", encoding="utf-8")
        (repo / "guilty.py").write_text("import psycopg2\n", encoding="utf-8")
        rc, _, out = _run(_stop_event(repo))
        reason = json.loads(out)["reason"]
        assert "guilty.py" in reason
        assert "fine.py" not in reason

    def test_deletion_only_remediation_never_blocks(self, repo):
        (repo / "pre_bad.py").write_text("import psycopg2\n", encoding="utf-8")  # pre-session
        assert _run(_session_start(repo))[0] == 0
        (repo / "pre_bad.py").unlink()
        rc, _, out = _run(_stop_event(repo))
        assert out.strip() == ""


class TestAttribution:
    def test_pre_session_violation_not_blamed(self, repo):
        (repo / "legacy_wound.py").write_text("import psycopg2\n", encoding="utf-8")
        assert _run(_session_start(repo))[0] == 0
        # Claude does unrelated work.
        (repo / "unrelated.txt").write_text("notes\n", encoding="utf-8")
        rc, _, out = _run(_stop_event(repo))
        assert out.strip() == "", "a pre-session violation must not block the session"

    def test_unrelated_edit_to_wounded_artifact_not_blamed(self, repo):
        wounded = repo / "wounded.py"
        wounded.write_text("import psycopg2\nstable = 1\n", encoding="utf-8")
        assert _run(_session_start(repo))[0] == 0
        wounded.write_text("import psycopg2\nstable = 1\ninnocent = 2\n", encoding="utf-8")
        rc, _, out = _run(_stop_event(repo))
        assert out.strip() == ""

    def test_violation_on_top_of_dirty_lines_is_caught(self, repo):
        wounded = repo / "wounded.py"
        wounded.write_text("import psycopg2\nstable = 1\n", encoding="utf-8")
        assert _run(_session_start(repo))[0] == 0
        wounded.write_text(
            "import psycopg2\nstable = 1\nguilty_addition = 'import psycopg2'\n",
            encoding="utf-8",
        )
        rc, _, out = _run(_stop_event(repo))
        assert json.loads(out)["decision"] == "block"

    def test_pre_session_untracked_untouched_not_attributed(self, repo):
        (repo / "old_untracked.py").write_text("import psycopg2\n", encoding="utf-8")
        assert _run(_session_start(repo))[0] == 0
        rc, _, out = _run(_stop_event(repo))
        assert out.strip() == ""

    def test_exact_content_move_not_attributed_to_session(self, repo):
        """mv of a pre-session artifact must not blame its lines on Claude."""
        (repo / "legacy.py").write_text("import psycopg2\n", encoding="utf-8")
        assert _run(_session_start(repo))[0] == 0
        (repo / "legacy.py").rename(repo / "moved.py")
        rc, _, out = _run(_stop_event(repo))
        assert out.strip() == "", "an exact-content move introduces nothing new"

    def test_copy_of_violating_artifact_still_attributed(self, repo):
        """A copy whose source still exists is new content: attributed."""
        (repo / "src_bad.py").write_text("import psycopg2\n", encoding="utf-8")
        assert _run(_session_start(repo))[0] == 0
        (repo / "copy_bad.py").write_text("import psycopg2\n", encoding="utf-8")
        rc, _, out = _run(_stop_event(repo))
        reason = json.loads(out)["reason"]
        assert "copy_bad.py" in reason

    def test_moved_then_edited_is_attributed_for_its_edit(self, repo):
        """Rename plus edit falls back to full attribution (conservative)."""
        (repo / "a.py").write_text("x = 1\n", encoding="utf-8")
        assert _run(_session_start(repo))[0] == 0
        target = repo / "b.py"
        target.write_text("x = 1\nimport psycopg2\n", encoding="utf-8")
        (repo / "a.py").unlink()
        rc, _, out = _run(_stop_event(repo))
        assert json.loads(out)["decision"] == "block"

    def test_ambiguous_duplicate_content_rename_is_unevaluated_not_guessed(
        self, repo
    ):
        """Two identical vanished sources: provenance is unknowable, so the
        delta must be surfaced as unevaluated rather than paired with
        whichever identical source was enumerated first."""
        (repo / "tests_dir").mkdir()
        (repo / "tests_dir" / "a.py").write_text(
            "same = 'bytes'\n", encoding="utf-8"
        )
        (repo / "src_dir").mkdir()
        (repo / "src_dir" / "b.py").write_text(
            "same = 'bytes'\n", encoding="utf-8"
        )
        assert _run(_session_start(repo))[0] == 0
        (repo / "tests_dir" / "a.py").unlink()
        (repo / "src_dir" / "b.py").unlink()
        (repo / "src_dir" / "c.py").write_text("same = 'bytes'\n", encoding="utf-8")

        from mneme.integrations.claude_code import session_state as ss

        base = ss.load_snapshot(ss.snapshot_path(repo, "sess-1"), expected_root=repo)
        d = ss.compute_session_delta(repo, base)
        assert d.renamed == {}
        assert "ambiguous rename provenance" in d.skipped.get("src_dir/c.py", "")

        rc, err, out = _run(_stop_event(repo))
        assert rc == 0
        emitted = json.loads(out)
        context = emitted["hookSpecificOutput"]["additionalContext"]
        assert "c.py" in context and "ambiguous" in context
        assert "decision" not in emitted

    def test_session_start_storage_failure_is_agent_visible(self, repo, monkeypatch):
        import mneme.integrations.claude_code.hook as hook

        def boom(path, data):
            raise OSError("disk full")

        monkeypatch.setattr(hook, "save_snapshot", boom)
        out = io.StringIO()
        rc = handle_event(_session_start(repo), stderr=io.StringIO(), stdout=out)
        assert rc == 0
        text = out.getvalue()
        assert "could not be stored" in text
        assert "disk full" in text


class TestLoopSafetyAndDegrade:
    def test_stop_hook_active_still_evaluates_and_blocks(self, repo):
        """The repair-recheck turn (stop_hook_active=true) must be evaluated."""
        assert _run(_session_start(repo))[0] == 0
        (repo / "storage_db.py").write_text("import psycopg2\n", encoding="utf-8")
        rc, _, out = _run(_stop_event(repo, stop_hook_active=True))
        assert rc == 0
        assert json.loads(out)["decision"] == "block"

    def test_repaired_state_passes_on_stop_hook_active_turn(self, repo):
        """First Stop blocks; the repair converges on the very next Stop."""
        assert _run(_session_start(repo))[0] == 0
        target = repo / "storage_db.py"
        target.write_text("import psycopg2\n", encoding="utf-8")
        rc, _, out = _run(_stop_event(repo))
        assert json.loads(out)["decision"] == "block"
        target.write_text("import sqlite3\n", encoding="utf-8")
        rc, _, out = _run(_stop_event(repo, stop_hook_active=True))
        assert rc == 0
        assert out.strip() == "", "a verified repair must allow completion"

    def test_unrepaired_violation_blocks_again(self, repo):
        """No repair -> second Stop blocks again (bounded by harness cap)."""
        assert _run(_session_start(repo))[0] == 0
        (repo / "storage_db.py").write_text("import psycopg2\n", encoding="utf-8")
        assert json.loads(_run(_stop_event(repo))[2])["decision"] == "block"
        rc, _, out = _run(_stop_event(repo, stop_hook_active=True))
        assert json.loads(out)["decision"] == "block"

    def test_missing_baseline_created_visibly_no_block(self, repo):
        # No SessionStart ran; a violation already sits in the tree.
        (repo / "storage_db.py").write_text("import psycopg2\n", encoding="utf-8")
        rc, err, out = _run(_stop_event(repo))
        assert rc == 0
        emitted = json.loads(out)
        context = emitted["hookSpecificOutput"]["additionalContext"]
        assert "baseline" in context.lower()
        assert "decision" not in emitted

    def test_second_stop_after_late_baseline_enforces(self, repo):
        rc, _, _ = _run(_stop_event(repo))  # creates late baseline
        (repo / "storage_db.py").write_text("import psycopg2\n", encoding="utf-8")
        rc, _, out = _run(_stop_event(repo))
        assert json.loads(out)["decision"] == "block"

    def test_non_git_directory_reports_inactive_to_agent(self, tmp_path, monkeypatch):
        monkeypatch.setenv("MNEME_SESSION_STATE_DIR", str(tmp_path / "state"))
        (tmp_path / "state").mkdir()
        (tmp_path / ".mneme").mkdir()
        (tmp_path / ".mneme" / "project_memory.json").write_text(
            FIXTURE.read_text(encoding="utf-8"), encoding="utf-8"
        )
        rc, err, out = _run(_stop_event(tmp_path))
        assert rc == 0
        emitted = json.loads(out)
        context = emitted["hookSpecificOutput"]["additionalContext"]
        assert "git" in context.lower()
        assert "inactive" in context
        assert "decision" not in emitted

    def test_corrupt_baseline_degrades_visibly(self, repo):
        from mneme.integrations.claude_code import session_state as ss

        snap_path = ss.snapshot_path(repo, "sess-1")
        snap_path.parent.mkdir(parents=True, exist_ok=True)
        snap_path.write_text("{ corrupt", encoding="utf-8")
        rc, err, out = _run(_stop_event(repo))
        assert rc == 0
        emitted = json.loads(out)
        context = emitted["hookSpecificOutput"]["additionalContext"]
        assert "baseline" in context.lower()
        assert "decision" not in emitted

    def test_oversized_changed_artifact_reported_not_passed_silently(self, repo):
        assert _run(_session_start(repo))[0] == 0
        big = repo / "big.log"
        big.write_text("x" * 20, encoding="utf-8")
        # Re-capture is not done; simulate an oversized baseline entry instead.
        from mneme.integrations.claude_code import session_state as ss

        path = ss.snapshot_path(repo, "sess-1")
        snap = ss.load_snapshot(path)
        snap["files"]["big.log"] = {
            "sha256": "0" * 64,
            "size": ss.MAX_FILE_BYTES + 5,
            "content": None,
        }
        ss.save_snapshot(path, snap)
        big.write_text("y" * (ss.MAX_FILE_BYTES + 5), encoding="utf-8")
        rc, err, out = _run(_stop_event(repo))
        assert rc == 0
        # Claude never sees exit-0 stderr, so the unevaluated delta must be
        # surfaced as non-blocking Stop feedback instead.
        emitted = json.loads(out)
        context = emitted["hookSpecificOutput"]["additionalContext"]
        assert "big.log" in context
        assert "not evaluated" in context
        assert "decision" not in emitted

    def test_crashing_checker_fails_open_with_diagnostics(self, repo):
        assert _run(_session_start(repo))[0] == 0
        (repo / ".mneme" / "project_memory.json").write_text(
            "{ broken", encoding="utf-8"
        )
        (repo / "storage_db.py").write_text("import psycopg2\n", encoding="utf-8")
        rc, err, out = _run(_stop_event(repo))
        assert rc == 0
        emitted = json.loads(out)
        assert "decision" not in emitted, "an untrusted verdict must never block"
        context = emitted["hookSpecificOutput"]["additionalContext"]
        assert "could not be evaluated" in context

    def test_contradictory_checker_result_never_blocks(self, repo, monkeypatch):
        """A FAIL payload exiting 1 in strict mode broke the CLI contract (#260)."""
        from mneme.integrations.claude_code import hook
        from tests.integrations.check_contract import check_payload

        assert _run(_session_start(repo))[0] == 0
        (repo / "storage_db.py").write_text("import psycopg2\n", encoding="utf-8")
        monkeypatch.setattr(
            hook,
            "_invoke_check",
            lambda *a, **k: subprocess.CompletedProcess(
                [], 1, json.dumps(check_payload("FAIL")), ""
            ),
        )
        rc, err, out = _run(_stop_event(repo))
        assert rc == 0
        emitted = json.loads(out)
        assert "decision" not in emitted, "an incoherent verdict must never block"
        assert "could not be evaluated" in emitted["hookSpecificOutput"]["additionalContext"]
        assert "inconsistent verdict payload (FAIL with exit 1 in strict mode)" in err

    def test_warn_mode_reports_without_blocking(self, repo, monkeypatch):
        monkeypatch.setenv("MNEME_HOOK_MODE", "warn")
        assert _run(_session_start(repo))[0] == 0
        (repo / "storage_db.py").write_text("import psycopg2\n", encoding="utf-8")
        rc, _, out = _run(_stop_event(repo))
        assert rc == 0
        emitted = json.loads(out)
        assert emitted["hookSpecificOutput"]["additionalContext"]
        assert "decision" not in emitted


class TestSessionStart:
    def test_startup_captures_baseline(self, repo):
        rc, err, out = _run(_session_start(repo))
        assert rc == 0
        from mneme.integrations.claude_code import session_state as ss

        assert ss.load_snapshot(ss.snapshot_path(repo, "sess-1")) is not None

    def test_compact_source_preserves_existing_baseline(self, repo):
        assert _run(_session_start(repo))[0] == 0
        from mneme.integrations.claude_code import session_state as ss

        path = ss.snapshot_path(repo, "sess-1")
        original = ss.load_snapshot(path)
        original["files"]["marker.xyz"] = {"sha256": "1" * 64, "size": 1, "content": "z"}
        ss.save_snapshot(path, original)

        # compact/clear/resume must NOT refresh the baseline
        event = {
            "hook_event_name": "SessionStart",
            "source": "compact",
            "session_id": "sess-1",
            "cwd": str(repo),
        }
        err, out = io.StringIO(), io.StringIO()
        assert handle_event(event, stderr=err, stdout=out) == 0
        kept = ss.load_snapshot(path)
        assert "marker.xyz" in kept["files"]

    def test_startup_refreshes_existing_baseline(self, repo):
        assert _run(_session_start(repo))[0] == 0
        from mneme.integrations.claude_code import session_state as ss

        path = ss.snapshot_path(repo, "sess-1")
        snap = ss.load_snapshot(path)
        snap["files"]["stale.marker"] = {"sha256": "1" * 64, "size": 1, "content": "z"}
        ss.save_snapshot(path, snap)
        assert _run(_session_start(repo))[0] == 0
        refreshed = ss.load_snapshot(path)
        assert "stale.marker" not in refreshed["files"]

    def test_absent_memory_is_a_no_op(self, tmp_path, monkeypatch):
        monkeypatch.setenv("MNEME_SESSION_STATE_DIR", str(tmp_path / "state"))
        rc, _, _ = _run(_session_start(tmp_path))
        assert rc == 0


SCOPED_MEMORY = {
    "meta": {"name": "scoped", "description": "d", "version": "0", "owner": "t",
             "created": "2026-08-22"},
    "items": [],
    "decisions": [
        {
            "id": "scoped_001",
            "decision": "legacy_client stays out of production code",
            "rationale": "r",
            "scope": ["legacy"],
            "constraints": [],
            "anti_patterns": [],
            "rules": [
                {
                    "type": "FORBID_LITERAL",
                    "value": "legacy_client",
                    "include_paths": ["src/**"],
                    "exclude_paths": ["tests/**"],
                }
            ],
        }
    ],
}


class TestRenameApplicability:
    """ADR-020: byte identity is not policy identity across a move."""

    @pytest.fixture
    def scoped_repo(self, tmp_path, monkeypatch):
        work = tmp_path / "work"
        work.mkdir()
        monkeypatch.setenv("MNEME_SESSION_STATE_DIR", str(tmp_path / "state"))
        (tmp_path / "state").mkdir()
        subprocess.run(["git", "init", "-q"], cwd=work, check=True)
        subprocess.run(
            ["git", "-C", str(work), "-c", "user.email=t@t", "-c", "user.name=t",
             "commit", "-q", "--allow-empty", "-m", "init"],
            check=True,
        )
        (work / ".mneme").mkdir()
        (work / ".mneme" / "project_memory.json").write_text(
            json.dumps(SCOPED_MEMORY), encoding="utf-8"
        )
        return work

    def test_move_from_excluded_to_included_blocks(self, scoped_repo):
        fixture = scoped_repo / "tests"
        fixture.mkdir()
        (fixture / "fixture.py").write_text(
            "import legacy_client\n", encoding="utf-8"
        )
        (fixture / "fixture.py").parent.mkdir(parents=True, exist_ok=True)
        assert _run(_session_start(scoped_repo))[0] == 0
        target_dir = scoped_repo / "src"
        target_dir.mkdir()
        (fixture / "fixture.py").rename(target_dir / "production.py")
        rc, _, out = _run(_stop_event(scoped_repo))
        reason = json.loads(out)["reason"]
        assert "production.py" in reason
        assert "legacy_client" in reason

    def test_move_within_same_applicability_passes(self, scoped_repo):
        """No applicability change -> no false attribution of old lines."""
        (scoped_repo / "src").mkdir()
        (scoped_repo / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
        assert _run(_session_start(scoped_repo))[0] == 0
        (scoped_repo / "src" / "a.py").rename(scoped_repo / "src" / "b.py")
        rc, _, out = _run(_stop_event(scoped_repo))
        assert out.strip() == ""

    def test_move_from_included_to_excluded_relaxes(self, scoped_repo):
        (scoped_repo / "src").mkdir()
        (scoped_repo / "src" / "bad.py").write_text(
            "import legacy_client\n", encoding="utf-8"
        )
        assert _run(_session_start(scoped_repo))[0] == 0
        target_dir = scoped_repo / "tests"
        target_dir.mkdir(exist_ok=True)
        (scoped_repo / "src" / "bad.py").rename(target_dir / "ok.py")
        rc, _, out = _run(_stop_event(scoped_repo))
        assert out.strip() == ""


class TestNewFileBudget:
    def test_oversized_new_artifact_reported_not_evaluated(self, repo):
        assert _run(_session_start(repo))[0] == 0
        from mneme.integrations.claude_code import session_state as ss

        big = repo / "huge_generated.txt"
        big.write_text("import psycopg2\n" * (ss.MAX_FILE_BYTES // 16 + 5),
                       encoding="utf-8")
        assert big.stat().st_size > ss.MAX_FILE_BYTES
        rc, err, out = _run(_stop_event(repo))
        assert rc == 0
        emitted = json.loads(out)
        context = emitted["hookSpecificOutput"]["additionalContext"]
        assert "huge_generated.txt" in context
        assert "size budget" in context
        assert "decision" not in emitted


class TestBaselineIntegrity:
    def test_enumeration_failure_does_not_save_empty_baseline(self, repo, monkeypatch):
        import mneme.integrations.claude_code.session_state as ss

        monkeypatch.setattr(ss, "enumerate_repo_files", lambda root: None)
        assert ss.capture_baseline(repo) is None

    def test_unreadable_at_capture_never_attributed_as_new(self, repo, monkeypatch):
        """A placeholder entry makes the later readable state unevaluated."""
        import mneme.integrations.claude_code.session_state as ss
        from pathlib import Path as P

        real_read_bytes = P.read_bytes
        victim = repo / "shy.txt"
        victim.write_text("locked at capture time\n", encoding="utf-8")

        def flaky(self):
            if self == victim:
                raise PermissionError("transient lock")
            return real_read_bytes(self)

        monkeypatch.setattr(P, "read_bytes", flaky)
        base = ss.capture_baseline(repo)
        assert base["files"]["shy.txt"]["sha256"] == ss._UNAVAILABLE_SHA
        monkeypatch.setattr(P, "read_bytes", real_read_bytes)

        d = ss.compute_session_delta(repo, base)
        assert "shy.txt" not in d.new
        assert "not evaluated" in d.skipped.get("shy.txt", "")


class TestNonBlockingNoteLoop:
    """A non-blocking Stop note must not re-prompt the agent in a loop.

    Stop ``hookSpecificOutput.additionalContext`` continues the turn, and the
    harness resets its consecutive-continuation cap whenever a tool runs. An
    unchanged degraded-but-permit note therefore reaches the agent once; any
    repeat (or any note on a stop_hook_active turn) goes to the user via
    ``systemMessage``, which does not continue the turn. Trusted blocking
    verdicts are unaffected.
    """

    @staticmethod
    def _unevaluated_note_setup(repo):
        assert _run(_session_start(repo))[0] == 0
        from mneme.integrations.claude_code import session_state as ss

        big = repo / "huge_generated.txt"
        big.write_text("x\n" * (ss.MAX_FILE_BYTES // 2 + 5), encoding="utf-8")

    def test_repeated_stop_with_same_note_does_not_reprompt(self, repo):
        self._unevaluated_note_setup(repo)
        first = json.loads(_run(_stop_event(repo))[2])
        assert "huge_generated.txt" in first["hookSpecificOutput"]["additionalContext"]
        # A tool call in between resets the harness cap, so stop_hook_active
        # can be false again: the same note must still not continue the turn.
        for active in (False, True, False):
            rc, _, out = _run(_stop_event(repo, stop_hook_active=active))
            assert rc == 0
            emitted = json.loads(out)
            assert "hookSpecificOutput" not in emitted
            assert "decision" not in emitted
            assert "huge_generated.txt" in emitted["systemMessage"]

    def test_note_on_stop_hook_active_turn_never_continues(self, repo):
        self._unevaluated_note_setup(repo)
        rc, _, out = _run(_stop_event(repo, stop_hook_active=True))
        assert rc == 0
        emitted = json.loads(out)
        assert "hookSpecificOutput" not in emitted
        assert "decision" not in emitted
        assert "not evaluated" in emitted["systemMessage"]

    def test_changed_note_reaches_agent_again(self, repo):
        self._unevaluated_note_setup(repo)
        _run(_stop_event(repo))
        from mneme.integrations.claude_code import session_state as ss

        (repo / "second_huge.txt").write_text(
            "y\n" * (ss.MAX_FILE_BYTES // 2 + 5), encoding="utf-8"
        )
        emitted = json.loads(_run(_stop_event(repo))[2])
        assert "second_huge.txt" in emitted["hookSpecificOutput"]["additionalContext"]

    def test_real_violation_still_blocks_after_note_was_delivered(self, repo):
        self._unevaluated_note_setup(repo)
        _run(_stop_event(repo))
        (repo / "storage_db.py").write_text("import psycopg2\n", encoding="utf-8")
        for active in (False, True):
            rc, _, out = _run(_stop_event(repo, stop_hook_active=active))
            assert rc == 0
            assert json.loads(out)["decision"] == "block"

    def test_repeated_warn_mode_report_does_not_reprompt(self, repo, monkeypatch):
        monkeypatch.setenv("MNEME_HOOK_MODE", "warn")
        assert _run(_session_start(repo))[0] == 0
        (repo / "storage_db.py").write_text("import psycopg2\n", encoding="utf-8")
        first = json.loads(_run(_stop_event(repo))[2])
        assert first["hookSpecificOutput"]["additionalContext"]
        emitted = json.loads(_run(_stop_event(repo))[2])
        assert "hookSpecificOutput" not in emitted
        assert "decision" not in emitted
        assert "psycopg2" in emitted["systemMessage"]

    def test_non_git_note_delivered_once(self, tmp_path, monkeypatch):
        monkeypatch.setenv("MNEME_SESSION_STATE_DIR", str(tmp_path / "state"))
        (tmp_path / "state").mkdir()
        (tmp_path / ".mneme").mkdir()
        (tmp_path / ".mneme" / "project_memory.json").write_text(
            FIXTURE.read_text(encoding="utf-8"), encoding="utf-8"
        )
        first = json.loads(_run(_stop_event(tmp_path))[2])
        assert "inactive" in first["hookSpecificOutput"]["additionalContext"]
        emitted = json.loads(_run(_stop_event(tmp_path))[2])
        assert "hookSpecificOutput" not in emitted
        assert "inactive" in emitted["systemMessage"]


def _big_new_file(repo, name):
    from mneme.integrations.claude_code import session_state as ss

    (repo / name).write_text("x\n" * (ss.MAX_FILE_BYTES // 2 + 5), encoding="utf-8")


def _assert_user_only(out, needle):
    emitted = json.loads(out)
    assert "hookSpecificOutput" not in emitted, "a note must not continue the turn"
    assert "decision" not in emitted
    assert needle in emitted["systemMessage"]


class TestNoteContinuationBudgetFailClosed:
    """870-B1/B2/R1/R2: the continuation bound is independent of note content,
    of budget-state health, of stale cleanup and of concurrency. Any state
    that cannot be read, trusted or exclusively claimed degrades to
    systemMessage only; it never starts a continuation."""

    @staticmethod
    def _slots(repo):
        from mneme.integrations.claude_code import session_state as ss

        return ss.stop_note_slot_paths(repo, "sess-1")

    def test_distinct_notes_exhaust_budget(self, repo):
        from mneme.integrations.claude_code import session_state as ss

        assert _run(_session_start(repo))[0] == 0
        continued = 0
        for i in range(ss.STOP_NOTE_CONTINUATION_BUDGET + 4):
            _big_new_file(repo, f"huge_{i}.txt")  # every note text differs
            emitted = json.loads(_run(_stop_event(repo))[2])
            if "hookSpecificOutput" in emitted:
                continued += 1
            else:
                assert "not evaluated" in emitted["systemMessage"]
        assert continued == ss.STOP_NOTE_CONTINUATION_BUDGET

    def test_permission_denied_claim_never_continues(self, repo, monkeypatch):
        from mneme.integrations.claude_code import session_state as ss

        assert _run(_session_start(repo))[0] == 0
        _big_new_file(repo, "huge.txt")
        real_open = ss.os.open

        def denied(path, flags, *a, **k):
            if ".stop-note-slot-" in str(path):
                raise PermissionError("denied")
            return real_open(path, flags, *a, **k)

        monkeypatch.setattr(ss.os, "open", denied)
        # Tool-call resets make stop_hook_active false again; still bounded.
        for active in (False, False, True, False):
            _assert_user_only(_run(_stop_event(repo, stop_hook_active=active))[2],
                              "huge.txt")

    def test_failed_slot_write_spends_slot_and_never_continues(self, repo, monkeypatch):
        from mneme.integrations.claude_code import session_state as ss

        assert _run(_session_start(repo))[0] == 0
        _big_new_file(repo, "huge.txt")

        real_write = ss.os.write

        def failing_write(fd, data):
            raise OSError("disk full")

        monkeypatch.setattr(ss.os, "write", failing_write)
        _assert_user_only(_run(_stop_event(repo))[2], "huge.txt")
        monkeypatch.setattr(ss.os, "write", real_write)
        assert self._slots(repo)[0].exists(), "a failed write still spends the slot"
        # The half-written slot is malformed and keeps failing closed.
        for active in (False, False):
            _assert_user_only(_run(_stop_event(repo, stop_hook_active=active))[2],
                              "huge.txt")

    def test_unavailable_state_dir_never_continues(self, repo, monkeypatch, tmp_path):
        blocker = tmp_path / "not_a_dir"
        blocker.write_text("file", encoding="utf-8")
        monkeypatch.setenv("MNEME_SESSION_STATE_DIR", str(blocker))
        for active in (False, False, False):
            rc, _, out = _run(_stop_event(repo, stop_hook_active=active))
            assert rc == 0
            _assert_user_only(out, "baseline")

    @pytest.mark.parametrize(
        "slot0",
        [
            "bogus",                       # not a digest
            "A" * 64,                      # uppercase hex
            "g" * 64,                      # non-hex
            "a" * 63,                      # short
            "a" * 65,                      # long
            "a" * 64 + "\n",              # trailing newline
            "",                            # empty / crashed claim
            "{\"version\": true}",       # old ledger-style content
        ],
    )
    def test_malformed_slot_fails_closed(self, repo, slot0):
        assert _run(_session_start(repo))[0] == 0
        _big_new_file(repo, "huge.txt")
        self._slots(repo)[0].write_bytes(slot0.encode("utf-8"))
        for _ in range(2):
            _assert_user_only(_run(_stop_event(repo))[2], "huge.txt")

    def test_duplicate_slot_hashes_fail_closed(self, repo):
        assert _run(_session_start(repo))[0] == 0
        _big_new_file(repo, "huge.txt")
        slots = self._slots(repo)
        slots[0].write_text("a" * 64, encoding="ascii")
        slots[1].write_text("a" * 64, encoding="ascii")
        _assert_user_only(_run(_stop_event(repo))[2], "huge.txt")

    def test_gap_in_slots_fails_closed(self, repo):
        """Slot 1 spent while slot 0 is missing cannot re-arm slot 0."""
        assert _run(_session_start(repo))[0] == 0
        _big_new_file(repo, "huge.txt")
        self._slots(repo)[1].write_text("b" * 64, encoding="ascii")
        _assert_user_only(_run(_stop_event(repo))[2], "huge.txt")

    def test_unexpected_extra_slot_fails_closed(self, repo):
        assert _run(_session_start(repo))[0] == 0
        _big_new_file(repo, "huge.txt")
        slot0 = self._slots(repo)[0]
        slot0.with_name(slot0.name[:-1] + "99").write_text("c" * 64, encoding="ascii")
        _assert_user_only(_run(_stop_event(repo))[2], "huge.txt")

    def test_slot_that_is_a_directory_fails_closed(self, repo):
        assert _run(_session_start(repo))[0] == 0
        _big_new_file(repo, "huge.txt")
        self._slots(repo)[0].mkdir(parents=True)
        _assert_user_only(_run(_stop_event(repo))[2], "huge.txt")

    def test_stale_cleanup_does_not_restore_budget(self, repo):
        import os
        import time

        from mneme.integrations.claude_code import session_state as ss

        assert _run(_session_start(repo))[0] == 0
        for i in range(ss.STOP_NOTE_CONTINUATION_BUDGET):
            _big_new_file(repo, f"huge_{i}.txt")
            assert "hookSpecificOutput" in json.loads(_run(_stop_event(repo))[2])
        old = time.time() - ss.STALE_SNAPSHOT_SECONDS - 3600
        for p in ss.state_dir().iterdir():
            os.utime(p, (old, old))
        ss.cleanup_stale()
        assert all(p.exists() for p in self._slots(repo))
        # Resumed long-idle session: baseline is gone, budget is not.
        for i in range(3):
            _big_new_file(repo, f"later_{i}.txt")
            _assert_user_only(_run(_stop_event(repo))[2], "mneme")

    def test_simultaneous_claims_never_double_spend(self, repo):
        """Schedule-independent: concurrent plus follow-up sequential claims
        never exceed the budget, and rejection is required only once the
        budget is actually spent."""
        import threading

        from mneme.integrations.claude_code import session_state as ss

        n = 16
        barrier = threading.Barrier(n)
        results = [None] * n

        def worker(i):
            barrier.wait()
            results[i] = ss.claim_stop_note_continuation(repo, "sess-1", f"note {i}")

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        total = sum(bool(r) for r in results)
        assert 1 <= total <= ss.STOP_NOTE_CONTINUATION_BUDGET
        # Drain sequentially until rejected: losers of a slot-0 race may have
        # left later slots free, which a later claim may legitimately spend.
        for j in range(ss.STOP_NOTE_CONTINUATION_BUDGET + 1):
            if not ss.claim_stop_note_continuation(repo, "sess-1", f"late {j}"):
                break
            total += 1
        assert total == ss.STOP_NOTE_CONTINUATION_BUDGET
        assert all(p.exists() for p in self._slots(repo))
        assert ss.claim_stop_note_continuation(repo, "sess-1", "after spent") is False

    def test_unreadable_state_dir_listing_fails_closed(self, repo, monkeypatch):
        """870-R1: an extra slot hidden behind an unlistable directory must
        not be missed (Path.glob would swallow the PermissionError)."""
        from mneme.integrations.claude_code import session_state as ss

        assert _run(_session_start(repo))[0] == 0
        _big_new_file(repo, "huge.txt")
        slot0 = self._slots(repo)[0]
        slot0.with_name(slot0.name[:-1] + "99").write_text("c" * 64, encoding="ascii")
        real_listdir = ss.os.listdir

        def denied(path):
            if Path(path) == ss.state_dir():
                raise PermissionError("no read permission")
            return real_listdir(path)

        monkeypatch.setattr(ss.os, "listdir", denied)
        for active in (False, False):
            _assert_user_only(_run(_stop_event(repo, stop_hook_active=active))[2],
                              "huge.txt")
        # Unreadable listing fails closed even with no extra slot present.
        assert ss.claim_stop_note_continuation(repo, "sess-2", "fresh") is False

    def test_missing_state_dir_is_a_fresh_budget(self, repo, tmp_path, monkeypatch):
        from mneme.integrations.claude_code import session_state as ss

        monkeypatch.setenv("MNEME_SESSION_STATE_DIR", str(tmp_path / "absent"))
        assert not ss.state_dir().exists()
        assert ss.claim_stop_note_continuation(repo, "sess-1", "first") is True

    def test_same_slot_race_has_one_winner(self, repo, monkeypatch):
        """Two claimers that both saw slot 0 free: O_EXCL lets only one in."""
        from mneme.integrations.claude_code import session_state as ss

        real_read = ss._read_slot
        snapshot_state = {}

        def stale_read(path):
            # Every claimer sees the pre-race state: all slots free.
            if path not in snapshot_state:
                snapshot_state[path] = True
            raise FileNotFoundError(path)

        monkeypatch.setattr(ss, "_read_slot", stale_read)
        first = ss.claim_stop_note_continuation(repo, "sess-1", "note A")
        second = ss.claim_stop_note_continuation(repo, "sess-1", "note B")
        assert (first, second) == (True, False)
        monkeypatch.setattr(ss, "_read_slot", real_read)
        assert self._slots(repo)[0].read_text(encoding="ascii") == ss._note_key("note A")

    def test_blocking_verdict_unaffected_by_broken_budget(self, repo):
        assert _run(_session_start(repo))[0] == 0
        self._slots(repo)[0].write_text("bogus", encoding="ascii")
        (repo / "storage_db.py").write_text("import psycopg2\n", encoding="utf-8")
        for active in (False, True, False):
            assert json.loads(_run(_stop_event(repo, stop_hook_active=active))[2])[
                "decision"] == "block"
        (repo / "storage_db.py").write_text("import sqlite3\n", encoding="utf-8")
        rc, _, out = _run(_stop_event(repo, stop_hook_active=True))
        assert out.strip() == "", "a verified repair must still allow completion"
