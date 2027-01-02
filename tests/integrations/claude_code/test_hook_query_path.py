"""#902: where a project lives on disk must not change which rules apply.

The pre-write hook puts the edited path in the retrieval query. It must use
the policy-root-relative path, as the Stop check does, so folder names above
the project never influence retrieval.
"""
from __future__ import annotations

import io
import json
import subprocess
from pathlib import Path

import pytest

from mneme.integrations.claude_code import hook


def _project(root: Path, decisions: list[dict]) -> Path:
    memory = root / ".mneme" / "project_memory.json"
    memory.parent.mkdir(parents=True)
    memory.write_text(json.dumps({
        "meta": {"name": "t", "description": "t"},
        "items": [], "examples": [], "decisions": decisions,
    }), encoding="utf-8")
    return memory


def _decision(did: str, scope: str, **extra) -> dict:
    return {"id": did, "decision": did, "rationale": "r", "scope": [scope],
            "constraints": [], "anti_patterns": [], "created_at": "2026-12-01",
            **extra}


def _write_event(path: str, cwd: Path, content: str = "raw sql string here\n") -> dict:
    return {"hook_event_name": "PreToolUse", "tool_name": "Write",
            "session_id": "s", "cwd": str(cwd),
            "tool_input": {"file_path": path, "content": content}}


def _run(event: dict) -> tuple[int, str]:
    err = io.StringIO()
    rc = hook.main(io.StringIO(json.dumps(event)), err, io.StringIO())
    return rc, err.getvalue()


@pytest.fixture
def argv(monkeypatch):
    """Capture the real ``mneme check`` command without running it."""
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(hook.subprocess, "run", fake_run)
    return calls


def _option(command: list[str], name: str) -> str:
    return command[command.index(name) + 1]


@pytest.mark.parametrize("form", ["absolute", "relative", "from_subfolder"])
def test_query_uses_the_project_relative_path(tmp_path, argv, form):
    root = tmp_path / "billing-service"
    _project(root, [])
    target = root / "src" / "app.py"
    target.parent.mkdir()
    path, cwd = {
        "absolute": (str(target), root),
        "relative": ("src/app.py", root),
        "from_subfolder": ("app.py", root / "src"),
    }[form]
    _run(_write_event(path, cwd))
    command = next(c for c in argv if "--query" in c)
    assert _option(command, "--query") == "edit to src/app.py"
    # Rule paths and the checked target keep the real absolute path.
    assert Path(_option(command, "--target-path")) == target


def test_path_outside_the_project_keeps_the_event_path(tmp_path):
    memory = _project(tmp_path / "project", [])
    outside = str(tmp_path / "elsewhere" / "app.py")
    assert hook._query_label(outside, outside, memory) == outside


@pytest.mark.parametrize("rel, target", [("(unknown)", ""), ("src/a.py", "src/a.py")])
def test_unresolvable_target_keeps_the_event_path(tmp_path, rel, target):
    memory = _project(tmp_path / "project", [])
    assert hook._query_label(rel, target, memory) == rel


@pytest.mark.parametrize("folder", ["plain", "alpha-beta-gamma"])
def test_folder_name_does_not_change_the_verdict(tmp_path, monkeypatch, folder):
    """Three decisions named after the folder must not crowd out the rule."""
    monkeypatch.setenv("MNEME_HOOK_MODE", "strict")
    root = tmp_path / folder
    _project(root, [
        *(_decision(f"d-{w}", f"alpha beta gamma {w}") for w in "xyz"),
        _decision("sql", "storage", anti_patterns=["raw sql string"]),
    ])
    rc, err = _run(_write_event(str(root / "storage.py"), root))
    assert rc == 2 and "raw sql string" in err
