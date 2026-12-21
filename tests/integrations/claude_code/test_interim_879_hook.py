"""ADR-035-IE-879 through the Claude Code hook (PreToolUse, Bash, Stop).

A multi-term "no X" constraint match arrives as a payload advisory. The hook
never blocks on it, and makes it visible through the existing non-blocking
channels only: the PreToolUse ``additionalContext`` proceed object, and the
Stop note under the #870 continuation budget (``systemMessage`` on
``stop_hook_active`` turns). Every check runs in-process so the injected
clock reaches the CLI.
"""
from __future__ import annotations

import io
import json
import subprocess
from datetime import date
from pathlib import Path

import pytest

from mneme import interim_exceptions as ie
from mneme.integrations.claude_code import hook
from mneme.integrations.claude_code.hook import handle_event
from mneme.numeric_rule import NumericContract
from mneme.schemas import Rule
from tests.canonical_fixtures import canonical_document

CONSTRAINT_879 = (
    "No blanket Guest Mode switch, CSS/JS unloading or cache-warmer "
    "deployment was made; changes stay per post"
)
BENIGN = "Post 440192 was trashed.\n"
SEED = "# seed line"
NUMERIC = Rule(
    type="FORBID_NUMERIC_ABOVE",
    value=NumericContract(
        max="5", unit="seconds", symbol="ROUTER_DEADLINE_S",
        call_function="classify", call_position=1,
    ).canonical_value(),
    include_paths=("src/**",),
)


def _decisions(*, numeric=False):
    out = [
        {"id": "D879", "decision": "Per-post changes only", "rationale": "r",
         # Shares tokens with the hook query "edit to posts_report.md" and
         # "edit to src/router.py", so the decision is in the gated tier.
         "scope": ["posts", "report", "router"],
         "constraints": [CONSTRAINT_879], "anti_patterns": [],
         "created_at": "2026-12-20", "updated_at": "2026-12-20"},
        {"id": "LIT", "decision": "Do not use psycopg2", "rationale": "r",
         "scope": ["storage"],
         "rules": [{"type": "FORBID_LITERAL", "value": "psycopg2"}],
         "created_at": "2026-12-20", "updated_at": "2026-12-20"},
    ]
    if numeric:
        out.append(
            {"id": "NUM", "decision": "Router deadline at most 5 seconds",
             "rationale": "r", "scope": ["router"],
             "rules": [{"type": NUMERIC.type, "value": NUMERIC.value,
                        "include_paths": ["src/**"]}],
             "created_at": "2026-12-20", "updated_at": "2026-12-20"})
    return out


def _install_memory(root: Path, *, numeric=False):
    (root / ".mneme").mkdir(exist_ok=True)
    doc = canonical_document({
        "meta": {"name": "ie879", "description": "t"}, "items": [],
        "decisions": _decisions(numeric=numeric),
    })
    (root / ".mneme" / "project_memory.json").write_text(
        json.dumps(doc), encoding="utf-8")


@pytest.fixture(autouse=True)
def _env(monkeypatch, tmp_path):
    for name in ("MNEME_MEMORY", "MNEME_HOOK_MODE", "CLAUDE_PLUGIN_OPTION_MODE",
                 ie.OPT_OUT_ENV_VAR):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(ie, "_utc_today", lambda: date(2026, 12, 20))
    monkeypatch.setenv("MNEME_HOOK_CHECK_TRANSPORT", "inprocess")
    # Stop and rename checks always use the subprocess transport; route them
    # in-process too so the injected clock applies.
    real = hook._invoke_check

    def inprocess(*args, **kwargs):
        if not kwargs.get("carrier"):
            kwargs["transport"] = "inprocess"
        return real(*args, **kwargs)

    monkeypatch.setattr(hook, "_invoke_check", inprocess)
    state = tmp_path / "state"
    state.mkdir()
    monkeypatch.setenv("MNEME_SESSION_STATE_DIR", str(state))


def _run(event):
    err, out = io.StringIO(), io.StringIO()
    rc = handle_event(event, stderr=err, stdout=out)
    return rc, err.getvalue(), out.getvalue()


def _objects(out: str):
    return [json.loads(line) for line in out.splitlines() if line.strip()]


# ── PreToolUse (Edit) ────────────────────────────────────────────────────────

@pytest.fixture
def project(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    _install_memory(work)
    target = work / "posts_report.md"
    target.write_text(SEED + "\n", encoding="utf-8")
    return work, target


def _edit(cwd, target, new):
    return {"hook_event_name": "PreToolUse", "tool_name": "Edit", "cwd": str(cwd),
            "tool_input": {"file_path": str(target), "old_string": SEED,
                           "new_string": new}}


def _context(out):
    [obj] = _objects(out)
    spec = obj["hookSpecificOutput"]
    assert spec["hookEventName"] == "PreToolUse"
    assert "permissionDecision" not in spec
    return spec["additionalContext"]


def test_strict_benign_edit_proceeds_with_visible_advisory(project):
    cwd, target = project
    rc, _err, out = _run(_edit(cwd, target, BENIGN))
    assert rc == 0
    text = _context(out)
    assert "ADVISORY" in text and "ADR-035-IE-879" in text
    assert "expires 2027-02-28" in text
    assert "not a pass" in text
    assert "trigger: was" in text


def test_strict_literal_violation_still_blocks_and_names_advisory(project):
    cwd, target = project
    rc, err, out = _run(_edit(cwd, target, BENIGN + "import psycopg2\n"))
    assert rc == 2
    assert "psycopg2" in err
    assert "ADVISORY" in err
    assert out == ""


def test_warn_mode_benign_edit_is_context_not_defer(project, monkeypatch):
    monkeypatch.setenv("MNEME_HOOK_MODE", "warn")
    cwd, target = project
    rc, _err, out = _run(_edit(cwd, target, BENIGN))
    assert rc == 0
    assert "ADVISORY" in _context(out)


def test_warn_mode_violation_defer_carries_advisory(project, monkeypatch):
    monkeypatch.setenv("MNEME_HOOK_MODE", "warn")
    cwd, target = project
    rc, _err, out = _run(_edit(cwd, target, BENIGN + "import psycopg2\n"))
    assert rc == 0
    [obj] = _objects(out)
    spec = obj["hookSpecificOutput"]
    assert spec["permissionDecision"] == "defer"
    assert "psycopg2" in spec["permissionDecisionReason"]
    assert "ADVISORY" in spec["permissionDecisionReason"]


def test_opt_out_restores_blocking(project, monkeypatch):
    monkeypatch.setenv(ie.OPT_OUT_ENV_VAR, "off")
    cwd, target = project
    rc, err, _out = _run(_edit(cwd, target, BENIGN))
    assert rc == 2
    assert "trigger: was" in err
    assert "ADVISORY" not in err


def test_after_expiry_blocks_again(project, monkeypatch):
    monkeypatch.setattr(ie, "_utc_today", lambda: date(2027, 3, 1))
    cwd, target = project
    rc, err, _out = _run(_edit(cwd, target, BENIGN))
    assert rc == 2
    assert "ADVISORY" not in err


def test_compliant_edit_writes_nothing(project):
    cwd, target = project
    rc, _err, out = _run(_edit(cwd, target, "Nothing to see.\n"))
    assert (rc, out) == (0, "")


# ── PreToolUse with incomplete evaluation ────────────────────────────────────

def test_incomplete_evaluation_fails_open_with_advisory(tmp_path):
    work = tmp_path / "work"
    (work / "src").mkdir(parents=True)
    _install_memory(work, numeric=True)
    target = work / "src" / "router.py"
    target.write_text(SEED + "\n", encoding="utf-8")
    rc, err, out = _run(_edit(work, target, "# " + BENIGN))
    # Before the exception this was a mixed WARN (M-a) and blocked; the only
    # violation is now an advisory, so the incomplete result fails open,
    # visibly, with the advisory and the numeric diagnostic.
    assert rc == 0
    assert "numeric typed rule(s) not evaluated" in err
    assert "ADVISORY" in _context(out)


def test_incomplete_evaluation_blocked_without_exception(tmp_path, monkeypatch):
    """Control: with the opt-out the same edit is the legacy M-a block."""
    monkeypatch.setenv(ie.OPT_OUT_ENV_VAR, "off")
    work = tmp_path / "work"
    (work / "src").mkdir(parents=True)
    _install_memory(work, numeric=True)
    target = work / "src" / "router.py"
    target.write_text(SEED + "\n", encoding="utf-8")
    rc, err, _out = _run(_edit(work, target, "# " + BENIGN))
    assert rc == 2
    assert "trigger: was" in err


def test_incomplete_evaluation_literal_still_blocks(tmp_path):
    work = tmp_path / "work"
    (work / "src").mkdir(parents=True)
    _install_memory(work, numeric=True)
    target = work / "src" / "router.py"
    target.write_text(SEED + "\n", encoding="utf-8")
    rc, err, _out = _run(_edit(work, target, "import psycopg2  # " + BENIGN))
    assert rc == 2
    assert "psycopg2" in err and "ADVISORY" in err


# ── Bash preflight (no proceed note of its own) ──────────────────────────────

def test_bash_heredoc_benign_proceeds_with_advisory(project):
    cwd, _target = project
    command = "cat > posts_report.md << 'EOF'\n" + BENIGN + "EOF"
    rc, _err, out = _run({"hook_event_name": "PreToolUse", "tool_name": "Bash",
                          "cwd": str(cwd), "tool_input": {"command": command}})
    assert rc == 0
    assert "ADVISORY" in _context(out)


# ── Stop ─────────────────────────────────────────────────────────────────────

@pytest.fixture
def repo(tmp_path):
    work = tmp_path / "repo"
    work.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=work, check=True)
    subprocess.run(
        ["git", "-C", str(work), "-c", "user.email=t@t", "-c", "user.name=t",
         "commit", "-q", "--allow-empty", "-m", "init"], check=True)
    _install_memory(work)
    assert _run({"hook_event_name": "SessionStart", "source": "startup",
                 "session_id": "s1", "cwd": str(work)})[0] == 0
    return work


def _stop(cwd, **extra):
    event = {"hook_event_name": "Stop", "session_id": "s1", "cwd": str(cwd)}
    event.update(extra)
    return event


def test_stop_benign_does_not_block_and_notes_advisory(repo):
    (repo / "posts_report.md").write_text(BENIGN, encoding="utf-8")
    rc, _err, out = _run(_stop(repo))
    assert rc == 0
    [obj] = _objects(out)
    assert "decision" not in obj
    text = obj["hookSpecificOutput"]["additionalContext"]
    assert "posts_report.md" in text and "ADVISORY" in text


def test_stop_hook_active_uses_system_message(repo):
    (repo / "posts_report.md").write_text(BENIGN, encoding="utf-8")
    rc, _err, out = _run(_stop(repo, stop_hook_active=True))
    assert rc == 0
    [obj] = _objects(out)
    assert set(obj) == {"systemMessage"}
    assert "ADVISORY" in obj["systemMessage"]


def test_stop_note_respects_continuation_budget(repo):
    """A repeated identical advisory is never a second continuation."""
    (repo / "posts_report.md").write_text(BENIGN, encoding="utf-8")
    _run(_stop(repo))
    rc, _err, out = _run(_stop(repo))
    assert rc == 0
    [obj] = _objects(out)
    assert set(obj) == {"systemMessage"}


def test_stop_offender_blocks_and_lists_advisory(repo):
    (repo / "posts_report.md").write_text(BENIGN, encoding="utf-8")
    (repo / "storage_db.py").write_text("import psycopg2\n", encoding="utf-8")
    rc, _err, out = _run(_stop(repo))
    assert rc == 0
    [obj] = _objects(out)
    assert obj["decision"] == "block"
    assert "storage_db.py" in obj["reason"] and "psycopg2" in obj["reason"]
    assert "posts_report.md" in obj["reason"] and "ADVISORY" in obj["reason"]


def test_stop_opt_out_blocks_benign(repo, monkeypatch):
    monkeypatch.setenv(ie.OPT_OUT_ENV_VAR, "off")
    (repo / "posts_report.md").write_text(BENIGN, encoding="utf-8")
    _rc, _err, out = _run(_stop(repo))
    assert _objects(out)[0]["decision"] == "block"


def test_stop_after_expiry_blocks_benign(repo, monkeypatch):
    monkeypatch.setattr(ie, "_utc_today", lambda: date(2027, 3, 1))
    (repo / "posts_report.md").write_text(BENIGN, encoding="utf-8")
    _rc, _err, out = _run(_stop(repo))
    assert _objects(out)[0]["decision"] == "block"


# ── payload handling ─────────────────────────────────────────────────────────

def test_format_advisories_ignores_malformed_entries():
    assert hook.format_advisories({"advisories": "x"}) == ""
    assert hook.format_advisories({"advisories": [1, {"rule": ""}]}) == ""
    assert hook.format_advisories({}) == ""


def test_pass_payload_with_advisories_is_trusted():
    payload = {"schema": "mneme.check/v1", "verdict": "PASS", "mode": "strict",
               "evaluation_complete": True, "applicability": [], "violations": [],
               "freshness": [],
               "advisories": [{"decision_id": "D", "rule": "no a b",
                               "trigger": "a", "severity": "WARN"}]}
    assessment = hook.assess_verdict(json.dumps(payload), 0, "strict")
    assert assessment.payload is not None


def _evidence(payload):
    routed = hook._RoutedWrite(target="t.py", carrier=b"", carrier_sha256="0" * 64,
                               assessment=hook.VerdictAssessment(payload),
                               mode="strict", cause="no_violation")
    event = hook.ToolEvent(tool_name="Write", file_path="t.py", cwd=".", tool_input={})
    return hook.build_evidence_record(event, {}, routed, "proceeded")


def test_evidence_record_counts_advisories():
    base = {"verdict": "PASS", "violations": [], "evaluation_complete": True}
    assert "advisories" not in _evidence(base)["checker"]
    with_adv = dict(base, advisories=[{"rule": "no a b", "trigger": "a"}])
    assert _evidence(with_adv)["checker"]["advisories"] == 1
