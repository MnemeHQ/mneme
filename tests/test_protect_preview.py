"""``mneme protect preview``: what a proposed decision file would change.

ADR-036 section 2. Compares two decision files over a repository and never
changes either file or the repository.
"""
from __future__ import annotations

import copy
import hashlib
import json
import random
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from mneme.cli import main
from mneme.constraint_preview import compare_decisions, preview_payload
from mneme.decision_retriever import DecisionRetriever
from mneme.enforcer import check_prompt
from mneme.numeric_rule import NumericContract
from mneme.protection import load_decisions
from mneme.schemas import Rule


def _decision(did, scope, constraints=(), **extra) -> dict:
    return {
        "id": did, "decision": f"Decision about {scope}", "rationale": "r",
        "scope": [scope], "constraints": list(constraints),
        "anti_patterns": [], "created_at": "2026-12-01", **extra,
    }


BASE = [
    _decision("creds", "config", ["no hardcoded secrets"]),
    _decision("perf", "audits", ["no cache flush was made", "Keep notes short"]),
    _decision("other", "docs", ["no redis"]),
]
FILES = {
    "config/app.yaml": "secrets: vault\n",
    "config/live.yaml": "key: inline-secret\n",
    "audits/post.md": "Post was trashed.\n",
    "docs/a.md": "redis\n",
}


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    for rel, body in FILES.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    _write(root / ".mneme" / "project_memory.json", BASE)
    return root


def _write(path: Path, decisions: list[dict]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "meta": {"name": "t", "description": "t"},
        "items": [], "examples": [], "decisions": decisions,
    }), encoding="utf-8")
    return path


def _edit(**changes) -> list[dict]:
    """BASE with fields replaced per decision id."""
    out = copy.deepcopy(BASE)
    for d in out:
        d.update(changes.get(d["id"], {}))
    return out


def _preview(repo: Path, tmp_path: Path, proposed: list[dict]) -> dict:
    out = tmp_path / "preview.json"
    rc = main(["protect", "preview",
               "--memory", str(repo / ".mneme" / "project_memory.json"),
               "--proposed-memory", str(_write(tmp_path / "new.json", proposed)),
               "--repo-root", str(repo), "--json", str(out)])
    assert rc == 0
    return json.loads(out.read_text(encoding="utf-8"))


def _rule(data: dict, text: str) -> dict:
    return next(r for r in data["rules"] if r["rule"] == text)


LITERAL = [{"type": "FORBID_LITERAL", "value": "inline-secret"}]


def test_replacing_a_loose_ban_with_an_exact_rule(repo, tmp_path):
    data = _preview(repo, tmp_path, _edit(
        creds={"constraints": [], "rules": LITERAL}))
    old, new = _rule(data, "no hardcoded secrets"), _rule(data, "inline-secret")
    assert (old["change"], old["no_longer_matched"]) == (
        "removed", ["config/app.yaml"])
    assert (new["change"], new["newly_matched"]) == (
        "added", ["config/live.yaml"])
    assert data["side_effects"] == []


def test_rewording_as_guidance_never_matches(repo, tmp_path):
    text = "Cache flush: none so far"
    data = _preview(repo, tmp_path, _edit(perf={"constraints": [text]}))
    assert _rule(data, "no cache flush was made")["no_longer_matched"] == [
        "audits/post.md"]
    new = _rule(data, text)
    assert (new["kind"], new["newly_matched"]) == ("guidance", [])


def test_changing_only_the_paths_replaces_the_rule(repo, tmp_path):
    wide = _edit(creds={"rules": LITERAL})
    _write(repo / ".mneme" / "project_memory.json", wide)
    narrow = copy.deepcopy(wide)
    narrow[0]["rules"] = [dict(LITERAL[0], include_paths=["docs/**"])]
    removed, added = _preview(repo, tmp_path, narrow)["rules"]
    assert (removed["change"], removed["include_paths"],
            removed["no_longer_matched"]) == (
        "removed", None, ["config/live.yaml"])
    assert (added["change"], added["include_paths"], added["newly_matched"]) == (
        "added", ["docs/**"], [])


def test_same_literal_with_two_path_scopes_stays_two_rules(repo, tmp_path):
    """Only the edited rule is reported; its twin is unchanged."""
    docs = dict(LITERAL[0], include_paths=["docs/**"])
    config = dict(LITERAL[0], include_paths=["config/**"])
    _write(repo / ".mneme" / "project_memory.json",
           _edit(creds={"rules": [docs]}))
    (rule,) = _preview(repo, tmp_path, _edit(creds={"rules": [docs, config]}))["rules"]
    assert (rule["change"], rule["include_paths"], rule["newly_matched"]) == (
        "added", ["config/**"], ["config/live.yaml"])


@pytest.mark.parametrize("current", [BASE, []])
def test_proposed_rules_keep_their_own_policy_files_exempt(repo, tmp_path, current):
    """The proposed file is judged as if it already sat at the current path."""
    _write(repo / ".mneme" / "project_memory.json", current)
    adr = repo / "docs" / "adr" / "creds-rule.md"
    adr.parent.mkdir()
    adr.write_text("Never write inline-secret.\n", encoding="utf-8")
    sourced = _edit(creds={
        "rules": LITERAL,
        "source": {"type": "adr", "path": "../docs/adr/creds-rule.md"}})
    rules = _preview(repo, tmp_path / "elsewhere", sourced)["rules"]
    rule = next(r for r in rules if r["rule"] == "inline-secret")
    assert rule["newly_matched"] == ["config/live.yaml"]


@pytest.mark.parametrize("target", ["memory", "proposed"])
def test_json_never_overwrites_an_input(repo, tmp_path, capsys, target):
    files = {"memory": repo / ".mneme" / "project_memory.json",
             "proposed": _write(tmp_path / "new.json", BASE)}
    before = files[target].read_bytes()
    assert main(["protect", "preview", "--memory", str(files["memory"]),
                 "--proposed-memory", str(files["proposed"]),
                 "--repo-root", str(repo), "--json", str(files[target])]) == 2
    assert files[target].read_bytes() == before
    assert "already exists" in capsys.readouterr().err


def test_unedited_rule_that_changes_result_is_a_side_effect(repo, tmp_path):
    """Three decisions newly about "config" push the unedited ban out of the
    retrieved top three."""
    crowd = [_decision(f"c{i}", "config config/app.yaml yaml app")
             for i in range(3)]
    data = _preview(repo, tmp_path, crowd + _edit())
    assert data["side_effects"] == [{
        "decision_id": "creds", "kind": "constraint",
        "rule": "no hardcoded secrets", "newly_matched": [],
        "no_longer_matched": ["config/app.yaml"],
    }]


def test_numeric_rules_are_reported_as_not_previewed(repo, tmp_path):
    contract = NumericContract(max="5", unit="seconds", symbol="DEADLINE_S")
    numeric = Rule(type="FORBID_NUMERIC_ABOVE", include_paths=("src/**",),
                   value=contract.canonical_value())
    current = load_decisions(repo / ".mneme" / "project_memory.json")
    proposed = [replace(current[0], rules=[numeric]), *current[1:]]
    data = preview_payload(compare_decisions(current, proposed, repo))
    rule = next(r for r in data["rules"] if r["kind"] == "typed_rule")
    assert rule["rule_type"] == "FORBID_NUMERIC_ABOVE"
    assert rule["previewed"] is False and rule["newly_matched"] is None


WORDS = ["config", "audits", "docs", "app", "yaml", "post", "secrets", "was"]


def _random_decision(rng, did) -> dict:
    return _decision(
        did, rng.choice(WORDS),
        [f"no {rng.choice(WORDS)} {rng.choice(WORDS)}", f"no {rng.choice(WORDS)}"],
        anti_patterns=[rng.choice(WORDS)],
        rationale=" ".join(rng.sample(WORDS, 2)),
    )


def _full_check(decisions, repo) -> set:
    """Oracle: every decision and file through ``check_prompt``."""
    retriever = DecisionRetriever(decisions)
    return {
        (v.decision_id, v.kind, v.rule, rel)
        for rel, text in FILES.items()
        for v in check_prompt(text, retriever.retrieve(f"edit to {rel}"),
                              input_path=repo / rel).violations
    }


def _previewed(rules, attribute) -> set:
    return {(*r.key[:3], f) for r in rules for f in getattr(r, attribute) if f in FILES}


@pytest.mark.parametrize("seed", range(25))
def test_matches_the_real_check_on_random_edits(repo, tmp_path, seed):
    rng = random.Random(seed)
    before = [_random_decision(rng, f"d{i}") for i in range(6)]
    after = copy.deepcopy(before)
    after[rng.randrange(6)] = _random_decision(rng, "d9")
    after[rng.randrange(6)]["rationale"] = rng.choice(WORDS)
    current = load_decisions(_write(repo / ".mneme/project_memory.json", before))
    proposed = load_decisions(_write(tmp_path / "new.json", after))
    rules = compare_decisions(current, proposed, repo).rules
    old, new = _full_check(current, repo), _full_check(proposed, repo)
    assert _previewed(rules, "newly_matched") == new - old
    assert _previewed(rules, "no_longer_matched") == old - new


def test_proposed_copy_inside_the_repository_is_not_scanned(repo, tmp_path):
    inside = _write(repo / "proposed.json", _edit(
        creds={"constraints": [], "rules": LITERAL}))
    out = tmp_path / "o.json"
    main(["protect", "preview",
          "--memory", str(repo / ".mneme/project_memory.json"),
          "--proposed-memory", str(inside), "--repo-root", str(repo),
          "--json", str(out)])
    data = json.loads(out.read_text(encoding="utf-8"))
    assert _rule(data, "inline-secret")["newly_matched"] == ["config/live.yaml"]


def test_text_output_is_read_only_and_warns(repo, tmp_path, capsys):
    crowd = [_decision(f"c{i}", "config config/app.yaml yaml app")
             for i in range(3)]
    new = _write(tmp_path / "new.json", crowd + _edit(perf={"constraints": []}))
    memory = repo / ".mneme" / "project_memory.json"

    def state():
        return {str(p): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in [new, *repo.rglob("*")] if p.is_file()}

    before = state()
    rc = main(["protect", "preview", "--memory", str(memory),
               "--proposed-memory", str(new), "--repo-root", str(repo)])
    out = capsys.readouterr().out
    assert rc == 0 and state() == before
    assert "rules you did not edit" in out
    assert "no cache flush was made" in out and "audits/post.md" in out
    assert "Nothing was changed" in out


def test_identical_files_report_no_change(repo, tmp_path, capsys):
    new = _write(tmp_path / "new.json", BASE)
    assert main(["protect", "preview",
                 "--memory", str(repo / ".mneme" / "project_memory.json"),
                 "--proposed-memory", str(new), "--repo-root", str(repo)]) == 0
    out = capsys.readouterr().out
    assert "No rule changes" in out and "Files evaluated: 5" in out


@pytest.mark.parametrize("bad", ["memory", "proposed", "invalid", "root"])
def test_operational_errors_exit_2(repo, tmp_path, capsys, bad):
    invalid = tmp_path / "invalid.json"
    invalid.write_text("{", encoding="utf-8")
    good = str(repo / ".mneme" / "project_memory.json")
    args = {"--memory": good, "--proposed-memory": good, "--repo-root": str(repo)}
    args.update({
        "memory": {"--memory": "nope.json"},
        "proposed": {"--proposed-memory": "nope.json"},
        "invalid": {"--proposed-memory": str(invalid)},
        "root": {"--repo-root": str(tmp_path / "nope")},
    }[bad])
    assert main(["protect", "preview", *[x for kv in args.items() for x in kv]]) == 2
    assert capsys.readouterr().err
