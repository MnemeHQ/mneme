"""Interim exception ADR-035-IE-879 at the ``mneme check`` surface.

Multi-term ``"no X"`` constraint WARNs are reported as advisories, not
violations, until 2027-02-28 (UTC) or an opt-out. Nothing else changes:
single-term constraints, anti-patterns, typed rules, completeness and
``check_prompt`` itself keep their behaviour.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from mneme import interim_exceptions as ie
from mneme.cli import main
from mneme.decision_retriever import DecisionRetriever
from mneme.enforcer import Severity, Violation, check_prompt
from mneme.memory_store import MemoryStore
from mneme.numeric_rule import NumericContract
from mneme.schemas import Rule
from tests.canonical_fixtures import canonical_document

# The #879 reproduction: a multi-term "no X" constraint whose any-word
# matcher fires on "was".
CONSTRAINT_879 = (
    "No blanket Guest Mode switch, CSS/JS unloading or cache-warmer "
    "deployment was made; changes stay per post"
)
BENIGN = "Post 440192 was trashed."


@pytest.fixture(autouse=True)
def _active(monkeypatch):
    """Pin the clock inside the window and clear the opt-out."""
    monkeypatch.delenv(ie.OPT_OUT_ENV_VAR, raising=False)
    monkeypatch.setattr(ie, "_utc_today", lambda: date(2026, 12, 20))


def _decision(did, *, constraints=(), anti_patterns=(), rules=None):
    d = {
        "id": did,
        "decision": f"Decision {did}",
        "rationale": "r",
        "scope": ["posts"],
        "constraints": list(constraints),
        "anti_patterns": list(anti_patterns),
        "created_at": "2026-12-20T00:00:00Z",
        "updated_at": "2026-12-20T00:00:00Z",
    }
    if rules is not None:
        d["rules"] = rules
    return d


def _write_memory(tmp_path: Path, decisions, *, canonical=False) -> Path:
    doc = {"meta": {"name": "t", "description": "t"}, "items": [],
           "decisions": decisions}
    if canonical:
        doc = canonical_document(doc)
    mem = tmp_path / "project_memory.json"
    mem.write_text(json.dumps(doc), encoding="utf-8")
    return mem


def _check(tmp_path, mem, text, **opts):
    """Run ``mneme check``; opts: mode="strict", json_out=True, extra=()."""
    inp = tmp_path / "input.txt"
    inp.write_text(text, encoding="utf-8")
    argv = ["check", "--memory", str(mem), "--input", str(inp),
            "--query", "edit to posts_report.md",
            "--mode", opts.get("mode", "strict"), *opts.get("extra", ())]
    if opts.get("json_out", True):
        argv.append("--json")
    return main(argv)


def _run_json(capsys, mem, text, **opts):
    code = _check(mem.parent, mem, text, **opts)
    return code, json.loads(capsys.readouterr().out)


# ── predicate ────────────────────────────────────────────────────────────────

def _warn(rule, kind="constraint", severity=Severity.WARN):
    return Violation("d", "t", severity, rule, "x", kind=kind)


@pytest.mark.parametrize("rule,covered", [
    (CONSTRAINT_879, True),
    ("no external database", True),
    ("no postgres", False),
    ("no embeddings in v1", False),  # one significant term after filtering
    ("prefer no postgres", False),   # not a "no X" constraint
])
def test_predicate_boundary(rule, covered):
    assert ie.is_multi_term_constraint(_warn(rule)) is covered


def test_predicate_excludes_anti_patterns_and_typed_rules():
    assert not ie.is_multi_term_constraint(
        _warn("no external database", kind="anti_pattern", severity=Severity.FAIL))
    assert not ie.is_multi_term_constraint(
        _warn("no external database", kind="typed_rule", severity=Severity.FAIL))


# ── runtime expiry and opt-out ───────────────────────────────────────────────

@pytest.mark.parametrize("today,active", [
    (date(2026, 12, 20), True),
    (date(2027, 2, 28), True),    # last day in force
    (date(2027, 3, 1), False),    # legacy blocking resumes automatically
    (date(2030, 1, 1), False),
])
def test_expiry_boundary(today, active):
    assert ie.interim_879_active(today=today, environ={}) is active


def test_expiry_constant_is_owner_approved_date():
    assert ie.INTERIM_879_EXPIRES == date(2027, 2, 28)
    assert ie.INTERIM_879_ID == "ADR-035-IE-879"


@pytest.mark.parametrize("value", ["off", "OFF", " off ", "0", "false", "no", "disabled"])
def test_opt_out_values(value):
    assert not ie.interim_879_active(
        today=date(2026, 12, 20), environ={ie.OPT_OUT_ENV_VAR: value})


@pytest.mark.parametrize("value", ["", "on", "1", "yes"])
def test_other_env_values_keep_exception(value):
    assert ie.interim_879_active(
        today=date(2026, 12, 20), environ={ie.OPT_OUT_ENV_VAR: value})


def test_injected_clock_decides_expiry():
    assert ie.interim_879_active(environ={}, clock=lambda: date(2027, 2, 28))
    assert not ie.interim_879_active(environ={}, clock=lambda: date(2027, 3, 1))


def test_after_expiry_cli_blocks_again(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(ie, "_utc_today", lambda: date(2027, 3, 1))
    mem = _write_memory(tmp_path, [_decision("D879", constraints=[CONSTRAINT_879])])
    code, payload = _run_json(capsys, mem, BENIGN)
    assert code == 1
    assert payload["verdict"] == "WARN"
    assert "advisories" not in payload


def test_on_last_day_cli_still_downgrades(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(ie, "_utc_today", lambda: date(2027, 2, 28))
    mem = _write_memory(tmp_path, [_decision("D879", constraints=[CONSTRAINT_879])])
    code, payload = _run_json(capsys, mem, BENIGN)
    assert (code, payload["verdict"]) == (0, "PASS")


def test_opt_out_restores_legacy_blocking(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv(ie.OPT_OUT_ENV_VAR, "off")
    mem = _write_memory(tmp_path, [_decision("D879", constraints=[CONSTRAINT_879])])
    code, payload = _run_json(capsys, mem, BENIGN)
    assert code == 1
    assert payload["verdict"] == "WARN"
    assert payload["violations"][0]["trigger"] == "was"
    assert "advisories" not in payload


# ── 1. benign multi-term file: advisory, not blocking ────────────────────────

def test_benign_multi_term_match_is_advisory(tmp_path, capsys):
    mem = _write_memory(tmp_path, [_decision("D879", constraints=[CONSTRAINT_879])])
    code, payload = _run_json(capsys, mem, BENIGN)
    assert code == 0
    assert payload["schema"] == "mneme.check/v1"
    assert payload["verdict"] == "PASS"
    assert payload["violations"] == []
    [adv] = payload["advisories"]
    assert adv["interim_exception"] == "ADR-035-IE-879"
    assert adv["interim_exception_expires"] == "2027-02-28"
    assert adv["downgraded_from_blocking"] is True
    assert adv["severity"] == "WARN"  # original enforcer severity
    assert adv["kind"] == "constraint"
    assert adv["trigger"] == "was"
    assert adv["rule"] == CONSTRAINT_879


def test_check_prompt_itself_still_warns(tmp_path):
    """The exception is CLI post-processing; the enforcer is untouched."""
    mem = _write_memory(tmp_path, [_decision("D879", constraints=[CONSTRAINT_879])])
    store = MemoryStore(str(mem))
    store.load()
    scored = DecisionRetriever(store.decisions()).retrieve("edit to posts_report.md")
    result = check_prompt(BENIGN, scored)
    assert result.verdict == Severity.WARN
    assert [v.trigger for v in result.violations] == ["was"]


# ── 2. literal violations still block ────────────────────────────────────────

def test_typed_literal_still_blocks_next_to_advisory(tmp_path, capsys):
    mem = _write_memory(tmp_path, [
        _decision("D879", constraints=[CONSTRAINT_879]),
        _decision("LIT", rules=[{"type": "FORBID_LITERAL", "value": "psycopg2"}]),
    ], canonical=True)
    code, payload = _run_json(capsys, mem, BENIGN + "\nimport psycopg2\n")
    assert code == 2
    assert payload["verdict"] == "FAIL"
    assert [v["kind"] for v in payload["violations"]] == ["typed_rule"]
    assert [a["decision_id"] for a in payload["advisories"]] == ["D879"]


def test_single_term_anti_pattern_still_blocks(tmp_path, capsys):
    mem = _write_memory(tmp_path, [
        _decision("D879", constraints=[CONSTRAINT_879], anti_patterns=["psycopg2"]),
    ])
    code, payload = _run_json(capsys, mem, BENIGN + " import psycopg2")
    assert code == 2
    assert payload["verdict"] == "FAIL"
    assert [v["kind"] for v in payload["violations"]] == ["anti_pattern"]
    assert len(payload["advisories"]) == 1


def test_multi_term_anti_pattern_unchanged(tmp_path, capsys):
    mem = _write_memory(tmp_path, [_decision("AP", anti_patterns=["introduce ORM layer"])])
    code, payload = _run_json(capsys, mem, "We introduce ORM layer here.")
    assert code == 2
    assert payload["verdict"] == "FAIL"
    assert "advisories" not in payload


# ── 3. single-term constraints unchanged ─────────────────────────────────────

def test_single_term_constraint_unchanged(tmp_path, capsys):
    mem = _write_memory(tmp_path, [_decision("PG", constraints=["no postgres"])])
    code, payload = _run_json(capsys, mem, "use postgres")
    assert code == 1
    assert payload["verdict"] == "WARN"
    assert "advisories" not in payload


def test_one_term_after_filtering_stays_blocking(tmp_path, capsys):
    mem = _write_memory(tmp_path, [_decision("EMB", constraints=["no embeddings in v1"])])
    code, payload = _run_json(capsys, mem, "add embeddings")
    assert (code, payload["verdict"]) == (1, "WARN")
    assert "advisories" not in payload


# ── 4. mixed WARNs ───────────────────────────────────────────────────────────

def test_mixed_single_and_multi_term_warns(tmp_path, capsys):
    mem = _write_memory(tmp_path, [
        _decision("PG", constraints=["no postgres"]),
        _decision("DB", constraints=["no external database"]),
    ])
    code, payload = _run_json(capsys, mem, "use postgres as an external store")
    assert code == 1
    assert payload["verdict"] == "WARN"
    assert [v["decision_id"] for v in payload["violations"]] == ["PG"]
    assert [a["decision_id"] for a in payload["advisories"]] == ["DB"]


# ── warn mode ────────────────────────────────────────────────────────────────

def test_warn_mode_reports_advisory(tmp_path, capsys):
    mem = _write_memory(tmp_path, [_decision("D879", constraints=[CONSTRAINT_879])])
    code, payload = _run_json(capsys, mem, BENIGN, mode="warn")
    assert code == 0
    assert payload["mode"] == "warn"
    assert payload["verdict"] == "PASS"
    assert len(payload["advisories"]) == 1


# ── incomplete evaluation ────────────────────────────────────────────────────

_NUMERIC = Rule(
    type="FORBID_NUMERIC_ABOVE",
    value=NumericContract(
        max="5", unit="seconds", symbol="ROUTER_DEADLINE_S",
        call_function="classify", call_position=1,
    ).canonical_value(),
    include_paths=("src/**",),
)


def test_incomplete_evaluation_keeps_exit_2_and_advisory(tmp_path, capsys):
    mem = _write_memory(tmp_path, [
        _decision("D879", constraints=[CONSTRAINT_879]),
        _decision("NUM", rules=[{"type": _NUMERIC.type, "value": _NUMERIC.value,
                                 "include_paths": ["src/**"]}]),
    ], canonical=True)
    code, payload = _run_json(capsys, mem, BENIGN,
                              extra=("--target-path", "src/router.py"))
    assert code == 2
    assert payload["evaluation_complete"] is False
    assert payload["verdict"] == "PASS"
    assert payload["violations"] == []
    assert len(payload["advisories"]) == 1


# ── human output: an advisory never reads as "no match" ──────────────────────

def test_human_output_states_advisory(tmp_path, capsys):
    mem = _write_memory(tmp_path, [_decision("D879", constraints=[CONSTRAINT_879])])
    code = _check(tmp_path, mem, BENIGN, json_out=False)
    out = capsys.readouterr().out
    assert code == 0
    assert "ADVISORY [D879]" in out
    assert "ADR-035-IE-879" in out and "2027-02-28" in out
    assert "not a pass" in out
    assert ("Result: PASS (1 advisory match(es) under interim exception "
            "ADR-035-IE-879; not blocking)") in out


def test_payload_without_advisory_is_unchanged(tmp_path, capsys):
    mem = _write_memory(tmp_path, [_decision("D879", constraints=[CONSTRAINT_879])])
    code, payload = _run_json(capsys, mem, "Nothing relevant here.")
    assert (code, payload["verdict"]) == (0, "PASS")
    assert "advisories" not in payload
