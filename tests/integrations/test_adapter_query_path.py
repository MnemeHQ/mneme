"""#902: every integration looks decisions up by the project-relative path.

Each one is given an absolute path, as its host sends. Folder names above the
project must not reach the retrieval query; ``--target-path`` stays absolute.
"""
from __future__ import annotations

import io
import json
import subprocess

import pytest

from mneme.integrations.agent_sdk import MnemeAgentSdk
from mneme.integrations.antigravity import adapter as antigravity
from mneme.integrations.hermes.adapter import MnemeHermes
from mneme.integrations.kiro import hook as kiro
from tests.integrations.relative_paths import TARGET, VIOLATING, make_layout


def _agent_sdk(project, path, runner, _monkeypatch):
    sdk = MnemeAgentSdk(project_dir=project, mode="strict", check_runner=runner)
    sdk.evaluate_mutation(
        "Write", {"file_path": path, "content": VIOLATING}, cwd=str(project))


def _antigravity(project, path, runner, _monkeypatch):
    raw = json.dumps({
        "toolCall": {"name": "write_to_file",
                     "args": {"TargetFile": path, "CodeContent": VIOLATING}},
        "workspacePaths": [str(project)],
    })
    antigravity.main(stdin=io.StringIO(raw), stderr=io.StringIO(),
                     stdout=io.StringIO(), check_runner=runner)


def _hermes(project, path, runner, _monkeypatch):
    gate = MnemeHermes(project_dir=str(project), mode="strict", check_runner=runner)
    gate.evaluate_tool_call(
        "write_file", {"path": path, "content": VIOLATING}, cwd=str(project))


def _kiro(project, path, runner, monkeypatch):
    monkeypatch.setattr(kiro.subprocess, "run", runner)
    raw = json.dumps({
        "hook_event_name": "preToolUse", "cwd": str(project),
        "tool_name": "fs_write", "tool_input": {"path": path, "content": VIOLATING},
    })
    kiro.main(stdin=io.StringIO(raw), stderr=io.StringIO(), stdout=io.StringIO())


@pytest.mark.parametrize("send", [_agent_sdk, _antigravity, _hermes, _kiro])
@pytest.mark.parametrize("absolute", [True, False])
def test_query_uses_the_project_relative_path(tmp_path, monkeypatch, send, absolute):
    layout = make_layout(tmp_path, monkeypatch)
    commands = []

    def runner(command, **_kwargs):
        commands.append(list(command))
        return subprocess.CompletedProcess(command, 0, "", "")

    path = str(layout.real()) if absolute else TARGET
    send(layout.project, path, runner, monkeypatch)
    (command,) = commands
    assert command[command.index("--query") + 1] == f"edit to {TARGET}"
    assert command[command.index("--target-path") + 1] == str(layout.project / TARGET)
