"""``mneme protect legacy``: read-only report of legacy "no X" constraints.

ADR-036 section 2. The report lists the constraints ADR-035-IE-879 covers,
prompts about wording that reads like a historical note, and counts the files
that would block once the exception ends. It never changes anything.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import date
from pathlib import Path

import pytest

from mneme import interim_exceptions as ie
from mneme.cli import main
from mneme.decision_retriever import DecisionRetriever
from mneme.enforcer import check_prompt
from mneme.legacy_constraints import find_legacy_constraints, scan_repository
from mneme.memory_store import MemoryStore

NOTE = (
    "No blanket Guest Mode switch, CSS/JS unloading or cache-warmer "
    "deployment was made; maintain current stored caching settings"
)
BAN = "no hardcoded secrets"


def _decision(did: str, scope: list[str], constraints: list[str], **extra) -> dict:
    return {
        "id": did, "decision": f"Decision about {scope[0]}", "rationale": "r",
        "scope": scope, "constraints": constraints, "anti_patterns": [],
        "created_at": "2026-12-01", **extra,
    }


DECISIONS = [
    _decision("perf", ["templates", "audits"], [NOTE, "Keep scripts in the footer"]),
    _decision("creds", ["config"], [BAN, "no redis"]),
    _decision("plain", ["docs"], ["Write short notes"]),
]


@pytest.fixture(autouse=True)
def _active(monkeypatch):
    monkeypatch.delenv(ie.OPT_OUT_ENV_VAR, raising=False)
    monkeypatch.setattr(ie, "_utc_today", lambda: date(2027, 1, 1))


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    files = {
        "docs/audits/note.md": b"Post 440192 was trashed.\n",
        "docs/audits/clean.md": b"Nothing relevant here.\n",
        "config/app.yaml": b"secrets: none\n",
        "src/other.py": b"x = 'was made'\n",
        "docs/audits/image.bin": b"\xff\xfe\x00was",
        "docs/audits/ignored.md": b"This was ignored.\n",
        ".gitignore": b"ignored.md\n",
    }
    for rel, body in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    return root


def _memory(tmp_path: Path, decisions: list[dict]) -> Path:
    path = tmp_path / "project_memory.json"
    path.write_text(
        json.dumps({
            "meta": {"name": "t", "description": "t"},
            "items": [], "examples": [], "decisions": decisions,
        }),
        encoding="utf-8",
    )
    return path


def _load(path: Path) -> list:
    store = MemoryStore(path)
    store.load()
    return store.decisions()


def _tree(root: Path) -> dict[str, str]:
    return {
        str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*")) if p.is_file()
    }


def test_lists_only_multi_word_no_constraints(tmp_path):
    found = find_legacy_constraints(_load(_memory(tmp_path, DECISIONS)))
    assert [(c.decision_id, c.constraint) for c in found] == [
        ("perf", NOTE), ("creds", BAN),
    ]


def test_flags_wording_that_reads_like_a_historical_note(tmp_path):
    found = find_legacy_constraints(_load(_memory(tmp_path, DECISIONS)))
    assert [c.reads_as_history for c in found] == [True, False]


@pytest.mark.parametrize("text, covered", [
    (NOTE, True), (BAN, True), ("no left-pad", True),
    ("no redis", False), ("never use redis here", False), ("no", False),
])
def test_report_and_exception_share_one_predicate(text, covered):
    assert ie.is_multi_term_no_constraint(text) is covered


def test_scan_counts_files_that_would_block(tmp_path, repo):
    decisions = _load(_memory(tmp_path, DECISIONS))
    scan = scan_repository(decisions, repo)
    assert scan.matches[("perf", NOTE)] == ["docs/audits/note.md"]
    assert scan.matches[("creds", BAN)] == ["config/app.yaml"]
    # Retrieval-gated: src/other.py contains "was" but retrieves no decision.
    assert all("src/other.py" not in v for v in scan.matches.values())
    assert scan.skipped == ["docs/audits/image.bin"]
    assert scan.evaluated == 5


def test_scan_agrees_with_the_real_check_on_every_file(tmp_path, repo):
    decisions = _load(_memory(tmp_path, DECISIONS))
    scan = scan_repository(decisions, repo)
    retriever = DecisionRetriever(decisions)
    for rel in ("docs/audits/note.md", "docs/audits/clean.md",
                "config/app.yaml", "src/other.py", ".gitignore"):
        text = (repo / rel).read_text(encoding="utf-8")
        result = check_prompt(text, retriever.retrieve(f"edit to {rel}"))
        expected = {
            (v.decision_id, v.rule) for v in result.violations
            if ie.is_multi_term_constraint(v)
        }
        assert {k for k, v in scan.matches.items() if rel in v} == expected


def test_cli_report_is_read_only_and_explains_the_choices(tmp_path, repo, capsys):
    memory = _memory(tmp_path, DECISIONS)
    before = (_tree(repo), memory.read_bytes())
    rc = main(["protect", "legacy", "--memory", str(memory),
               "--repo-root", str(repo)])
    out = capsys.readouterr().out
    assert rc == 0
    assert (_tree(repo), memory.read_bytes()) == before
    assert NOTE in out and BAN in out
    assert "2027-02-28" in out
    assert "historical note" in out
    assert "docs/audits/note.md" in out
    assert "exact typed rule" in out and "guidance" in out


def test_cli_without_repo_root_lists_and_does_not_claim_a_scan(tmp_path, capsys):
    rc = main(["protect", "legacy", "--memory", str(_memory(tmp_path, DECISIONS))])
    out = capsys.readouterr().out
    assert rc == 0
    assert BAN in out
    assert "--repo-root" in out and "would block" not in out


def test_cli_nothing_to_report(tmp_path, capsys):
    rc = main(["protect", "legacy", "--memory",
               str(_memory(tmp_path, DECISIONS[2:]))])
    assert rc == 0
    assert "No multi-word" in capsys.readouterr().out


@pytest.mark.parametrize("how", ["expired", "opted_out"])
def test_cli_says_when_constraints_block_now(tmp_path, monkeypatch, capsys, how):
    if how == "expired":
        monkeypatch.setattr(ie, "_utc_today", lambda: date(2027, 3, 1))
    else:
        monkeypatch.setenv(ie.OPT_OUT_ENV_VAR, "off")
    assert main(["protect", "legacy", "--memory",
                 str(_memory(tmp_path, DECISIONS))]) == 0
    assert "block in strict mode now" in capsys.readouterr().out


def test_cli_json(tmp_path, repo):
    out = tmp_path / "report.json"
    rc = main(["protect", "legacy", "--memory", str(_memory(tmp_path, DECISIONS)),
               "--repo-root", str(repo), "--json", str(out)])
    data = json.loads(out.read_text(encoding="utf-8"))
    assert rc == 0
    assert data["schema"] == "mneme.legacy_constraints/v1"
    assert data["interim_exception"] == {
        "id": "ADR-035-IE-879", "active": True, "expires": "2027-02-28",
    }
    assert data["scan"] == {"evaluated": 5, "skipped": ["docs/audits/image.bin"]}
    assert data["constraints"][0] == {
        "decision_id": "perf", "constraint": NOTE, "reads_as_history": True,
        "matched_files": ["docs/audits/note.md"],
    }


def test_cli_json_without_a_scan_reports_null_not_zero(tmp_path):
    out = tmp_path / "report.json"
    main(["protect", "legacy", "--memory", str(_memory(tmp_path, DECISIONS)),
          "--json", str(out)])
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["scan"] is None
    assert data["constraints"][0]["matched_files"] is None


@pytest.mark.parametrize("case", ["memory", "root", "not_git"])
def test_cli_operational_errors_exit_2(tmp_path, capsys, case):
    memory = _memory(tmp_path, DECISIONS)
    plain = tmp_path / "plain"
    plain.mkdir()
    args = {
        "memory": ["--memory", str(tmp_path / "nope.json")],
        "root": ["--memory", str(memory), "--repo-root", str(tmp_path / "nope")],
        "not_git": ["--memory", str(memory), "--repo-root", str(plain)],
    }[case]
    assert main(["protect", "legacy", *args]) == 2
    assert capsys.readouterr().err


def test_cli_bad_repo_root_is_an_error_even_with_nothing_to_report(tmp_path):
    memory = _memory(tmp_path, DECISIONS[2:])
    assert main(["protect", "legacy", "--memory", str(memory),
                 "--repo-root", str(tmp_path / "nope")]) == 2


def test_surrounding_whitespace_does_not_hide_matches(tmp_path, repo):
    decisions = _load(_memory(tmp_path, [
        _decision("creds", ["config"], [f"  {BAN} "])]))
    (item,) = find_legacy_constraints(decisions)
    assert scan_repository(decisions, repo).matches[item.key] == ["config/app.yaml"]


def test_json_never_overwrites_a_file(tmp_path, capsys):
    memory = _memory(tmp_path, DECISIONS)
    before = memory.read_bytes()
    assert main(["protect", "legacy", "--memory", str(memory),
                 "--json", str(memory)]) == 2
    assert memory.read_bytes() == before
    assert "already exists" in capsys.readouterr().err
