# tests/test_adr_import.py
"""Tests for the ADR import flow (graph projection, conflicts, persistence)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from mneme.adr_import import DecisionNode, project_decision_graph
from mneme.adr_parser import parse_adr_directory
from tests.canonical_fixtures import migrate_memory_fixture

FIXTURES = Path(__file__).parent / "fixtures"


def test_project_decision_graph_returns_active_superseded_deprecated():
    adrs = parse_adr_directory(FIXTURES / "adrs_import_basic")
    nodes = project_decision_graph(adrs)
    by_id = {n.id: n for n in nodes}

    # ADR-101 is accepted and not superseded -> "active"
    assert by_id["ADR-101"].status == "active"
    assert by_id["ADR-101"].supersedes == []
    assert by_id["ADR-101"].superseded_by is None

    # ADR-102 is accepted and not superseded -> "active"
    assert by_id["ADR-102"].status == "active"

    # ADR-103 has status=superseded in its frontmatter -> "superseded"
    assert by_id["ADR-103"].status == "superseded"


def test_project_decision_graph_derives_superseded_by_from_supersedes():
    adrs = parse_adr_directory(FIXTURES / "adrs_e2e_clean")
    nodes = project_decision_graph(adrs)
    by_id = {n.id: n for n in nodes}

    # ADR-012 supersedes ADR-011 -> ADR-011.superseded_by == "ADR-012",
    # and ADR-011 status flips to "superseded" even though its frontmatter
    # says "accepted" (the active-set semantics dominate).
    assert by_id["ADR-011"].superseded_by == "ADR-012"
    assert by_id["ADR-011"].status == "superseded"
    assert by_id["ADR-012"].supersedes == ["ADR-011"]
    assert by_id["ADR-012"].status == "active"


def test_project_decision_graph_proposed_status_marked_inactive():
    """ADR-013 in adrs_e2e_clean is status=proposed -> not active."""
    adrs = parse_adr_directory(FIXTURES / "adrs_e2e_clean")
    nodes = project_decision_graph(adrs)
    by_id = {n.id: n for n in nodes}
    # We render proposed as "inactive" to keep the graph status enum to
    # exactly {active, superseded, deprecated, inactive}. The user's spec
    # named three; "inactive" carries the proposed/draft case.
    assert by_id["ADR-013"].status == "inactive"


def test_detect_collisions_same_id_in_decisions():
    from mneme.adr_import import detect_collisions, DecisionNode

    target_memory = json.loads(
        (FIXTURES / "memory_for_import_collision.json").read_text(encoding="utf-8")
    )
    incoming = [DecisionNode(id="ADR-101", status="active")]

    collisions = detect_collisions(incoming, target_memory)
    assert len(collisions) == 1
    assert collisions[0].kind == "same_id"
    assert collisions[0].adr_id == "ADR-101"
    assert collisions[0].existing_in == "decisions"


def test_detect_collisions_same_id_in_items():
    from mneme.adr_import import detect_collisions, DecisionNode

    target_memory = {
        "meta": {"name": "x", "description": "x", "version": "1.0.0", "owner": "x", "created": "2026-01-01"},
        "items": [{"id": "ADR-555", "type": "rule", "title": "manual rule", "content": "x", "tags": [], "priority": "medium"}],
        "examples": [],
        "decisions": [],
    }
    incoming = [DecisionNode(id="ADR-555", status="active")]

    collisions = detect_collisions(incoming, target_memory)
    assert collisions[0].existing_in == "items"


def test_detect_collisions_returns_empty_when_no_overlap():
    from mneme.adr_import import detect_collisions, DecisionNode

    target_memory = json.loads(
        (FIXTURES / "memory_for_import_collision.json").read_text(encoding="utf-8")
    )
    incoming = [DecisionNode(id="ADR-999", status="active")]
    assert detect_collisions(incoming, target_memory) == []


def test_compile_for_import_surfaces_precedence_ambiguity_as_diagnostic():
    """Active-active scope tie should be a loud diagnostic, not a raise."""
    from mneme.adr_import import compile_for_import

    report = compile_for_import(FIXTURES / "adrs_import_with_conflicts")
    # The compile completes (no raise), but a diagnostic is recorded.
    assert any(d.kind == "active_active_contradiction" for d in report.diagnostics)
    # The fixture has only the conflicting scope, so the active set is
    # empty: the tied scope is skipped and we don't silently pick a winner.
    assert report.active_nodes == []


def test_compile_for_import_clean_corpus_has_no_diagnostics():
    from mneme.adr_import import compile_for_import

    report = compile_for_import(FIXTURES / "adrs_literal")
    assert report.diagnostics == []
    active_ids = {n.id for n in report.active_nodes}
    assert active_ids == {"ADR-201"}


def test_compile_for_import_warns_when_active_adr_is_retrieval_only():
    from mneme.adr_import import compile_for_import

    report = compile_for_import(FIXTURES / "adrs_import_basic")
    warnings = [
        d for d in report.diagnostics
        if d.kind == "no_enforceable_rules"
    ]
    assert [d.adr_id for d in warnings] == ["ADR-102"]
    assert "0 mechanically enforceable rules" in warnings[0].message


def test_format_preview_lists_active_nodes_and_constraints():
    from mneme.adr_import import compile_for_import, format_preview

    report = compile_for_import(FIXTURES / "adrs_import_basic")
    out = format_preview(report, collisions=[])

    # Header
    assert "ADR import preview" in out
    # Active set
    assert "ADR-101" in out
    assert "ADR-102" in out
    # Status projection (not the raw "accepted")
    assert "active" in out
    # The "no mongodb" constraint (FORBID_DEPENDENCY bridge)
    assert "no mongodb" in out
    # ADR-103 is superseded -> shown but flagged
    assert "ADR-103" in out
    assert "superseded" in out
    assert "Retrieval-only ADR warnings" in out
    assert "ADR-102" in out


def test_format_preview_lists_typed_rules():
    from mneme.adr_import import compile_for_import, format_preview

    report = compile_for_import(FIXTURES / "adrs_literal")
    out = format_preview(report, collisions=[])
    assert "rule: FORBID_LITERAL pip install mneme" in out


def test_format_preview_includes_collision_diagnostics():
    from mneme.adr_import import (
        compile_for_import,
        detect_collisions,
        format_preview,
    )

    report = compile_for_import(FIXTURES / "adrs_import_basic")
    target = json.loads(
        (FIXTURES / "memory_for_import_collision.json").read_text(encoding="utf-8")
    )
    collisions = detect_collisions(report.active_nodes, target)

    out = format_preview(report, collisions=collisions)
    assert "Conflicts" in out
    assert "ADR-101" in out
    assert "--update-existing" in out


def test_format_preview_shows_active_active_contradiction_block():
    from mneme.adr_import import compile_for_import, format_preview

    report = compile_for_import(FIXTURES / "adrs_import_with_conflicts")
    out = format_preview(report, collisions=[])
    assert "Active-active contradiction" in out
    assert "--approve-conflicts" in out


def test_apply_import_appends_decisions_to_target_memory(tmp_path):
    """Persistence path: clean corpus + clean target -> appended decisions[]."""
    from mneme.adr_import import apply_import, compile_for_import

    # Set up an empty target
    target = tmp_path / "project_memory.json"
    target.write_text(json.dumps({
        "meta": {"name": "test", "description": "test", "version": "1.0.0", "owner": "test", "created": "2026-01-01"},
        "items": [], "examples": [], "decisions": [],
    }), encoding="utf-8")

    migrate_memory_fixture(target)  # ADR-030 §1: no implicit migration
    report = compile_for_import(FIXTURES / "adrs_import_basic")
    written_ids = apply_import(report, target_path=target, allow_update=False)

    assert written_ids == ["ADR-101", "ADR-102"]
    persisted = json.loads(target.read_text(encoding="utf-8"))
    persisted_ids = [d["id"] for d in persisted["decisions"]]
    assert persisted_ids == ["ADR-101", "ADR-102"]
    # Constraints make the round-trip
    by_id = {d["id"]: d for d in persisted["decisions"]}
    assert "no mongodb" in by_id["ADR-101"]["constraints"]


def test_apply_import_writes_source_provenance_block(tmp_path):
    """Each imported decision must carry a `source` block with type/path/sha256
    so `mneme.adr_freshness.check_freshness` can detect drift later.
    """
    import hashlib
    from mneme.adr_import import apply_import, compile_for_import

    target = tmp_path / "project_memory.json"
    target.write_text(json.dumps({
        "meta": {"name": "test", "description": "test"},
        "items": [], "examples": [], "decisions": [],
    }), encoding="utf-8")

    migrate_memory_fixture(target)  # ADR-030 §1: no implicit migration
    report = compile_for_import(FIXTURES / "adrs_import_basic")
    apply_import(report, target_path=target, allow_update=False)

    persisted = json.loads(target.read_text(encoding="utf-8"))
    by_id = {d["id"]: d for d in persisted["decisions"]}

    for adr_id in ("ADR-101", "ADR-102"):
        source = by_id[adr_id].get("source")
        assert source is not None, f"{adr_id} missing source block"
        assert source["type"] == "adr"
        assert source["path"].endswith(".md")
        assert len(source["sha256"]) == 64  # SHA-256 hex digest

        # Hash must match the bytes the importer actually read from disk.
        resolved = (target.parent / source["path"]).resolve()
        expected = hashlib.sha256(resolved.read_bytes()).hexdigest()
        assert source["sha256"] == expected


def test_apply_import_persists_typed_rules(tmp_path):
    from mneme.adr_import import apply_import, compile_for_import

    target = tmp_path / "project_memory.json"
    target.write_text(json.dumps({
        "meta": {"name": "test", "description": "test"},
        "items": [], "examples": [], "decisions": [],
    }), encoding="utf-8")

    migrate_memory_fixture(target)  # ADR-030 §1: no implicit migration
    report = compile_for_import(FIXTURES / "adrs_literal")
    apply_import(report, target_path=target)

    persisted = json.loads(target.read_text(encoding="utf-8"))
    assert persisted["decisions"][0]["rules"] == [{
        "type": "FORBID_LITERAL",
        "value": "pip install mneme",
    }]


def test_apply_import_persists_typed_rule_path_selectors(tmp_path):
    from mneme.adr_import import apply_import, compile_for_import

    adr_dir = tmp_path / "adrs"
    adr_dir.mkdir()
    (adr_dir / "ADR-020.md").write_text(
        "---\n"
        "id: ADR-020\n"
        "title: Scope the rule\n"
        "status: accepted\n"
        "priority: normal\n"
        "date: 2026-04-15\n"
        "scope: enforcement\n"
        "---\n\n"
        "## Constraints\n"
        "- FORBID_LITERAL:\n"
        "    value: install legacy-client\n"
        "    include_paths:\n"
        "      - docs/**\n"
        "    exclude_paths:\n"
        "      - docs/generated/**\n",
        encoding="utf-8",
    )
    target = tmp_path / "project_memory.json"
    target.write_text(json.dumps({
        "meta": {"name": "test", "description": "test"},
        "items": [], "examples": [], "decisions": [],
    }), encoding="utf-8")

    migrate_memory_fixture(target)  # ADR-030 §1: no implicit migration
    apply_import(compile_for_import(adr_dir), target_path=target)
    persisted = json.loads(target.read_text(encoding="utf-8"))
    assert persisted["decisions"][0]["rules"] == [{
        "type": "FORBID_LITERAL",
        "value": "install legacy-client",
        "include_paths": ["docs/**"],
        "exclude_paths": ["docs/generated/**"],
    }]


def test_d1d_apply_refuses_manual_report_without_validated_adr_provenance(
    tmp_path,
):
    from mneme.adr_import import ImportReport, apply_import
    from mneme.schemas import Decision

    target = tmp_path / "project_memory.json"
    _seed_empty_memory(target)
    before = target.read_bytes()
    node = DecisionNode(id="ADR-999", status="active")
    report = ImportReport(
        active_nodes=[node],
        all_nodes=[node],
        decisions=[Decision(id="ADR-999", decision="Unverified")],
        diagnostics=[],
    )

    with pytest.raises(
        RuntimeError,
        match="requires an ImportReport produced by compile_for_import",
    ):
        apply_import(report, target_path=target)
    assert target.read_bytes() == before


def test_apply_import_refuses_overwrite_without_allow_update(tmp_path):
    """Same-id collision must block apply unless allow_update=True."""
    from mneme.adr_import import apply_import, compile_for_import

    target = tmp_path / "project_memory.json"
    # seed with a collision against ADR-101
    target.write_text((FIXTURES / "memory_for_import_collision.json").read_text(encoding="utf-8"), encoding="utf-8")

    migrate_memory_fixture(target)  # ADR-030 §1: no implicit migration
    report = compile_for_import(FIXTURES / "adrs_import_basic")
    with pytest.raises(RuntimeError, match="ADR-101.*--update-existing"):
        apply_import(report, target_path=target, allow_update=False)


def test_apply_import_overwrites_with_allow_update(tmp_path):
    """allow_update=True overwrites the colliding decisions[] entry in place."""
    from mneme.adr_import import apply_import, compile_for_import

    target = tmp_path / "project_memory.json"
    target.write_text((FIXTURES / "memory_for_import_collision.json").read_text(encoding="utf-8"), encoding="utf-8")

    migrate_memory_fixture(target)  # ADR-030 §1: no implicit migration
    report = compile_for_import(FIXTURES / "adrs_import_basic")
    written_ids = apply_import(report, target_path=target, allow_update=True)
    assert "ADR-101" in written_ids

    persisted = json.loads(target.read_text(encoding="utf-8"))
    by_id = {d["id"]: d for d in persisted["decisions"]}
    # ADR-101 was overwritten — the imported title wins
    assert by_id["ADR-101"]["decision"] == "No MongoDB"
    # No duplicate entry was created
    assert sum(1 for d in persisted["decisions"] if d["id"] == "ADR-101") == 1


def test_apply_import_refuses_when_unresolved_active_active(tmp_path):
    """If the corpus has an active-active contradiction, apply must refuse."""
    from mneme.adr_import import apply_import, compile_for_import

    target = tmp_path / "project_memory.json"
    target.write_text(json.dumps({
        "meta": {"name": "x", "description": "x", "version": "1.0.0", "owner": "x", "created": "2026-01-01"},
        "items": [], "examples": [], "decisions": [],
    }), encoding="utf-8")

    report = compile_for_import(FIXTURES / "adrs_import_with_conflicts")
    with pytest.raises(RuntimeError, match="active-active"):
        apply_import(report, target_path=target, allow_update=False, approve_conflicts=False)



# ── D1D canonical versioning and supersession ────────────────────────────────


def test_d1d_first_import_retains_nonactive_lineage_canonically(tmp_path):
    from mneme.adr_import import apply_import, compile_for_import
    from mneme.decision_index_persistence import load_persisted_decision_index

    target = tmp_path / "project_memory.json"
    _seed_empty_memory(target)
    report = compile_for_import(FIXTURES / "adrs_import_basic")

    apply_import(report, target_path=target)

    raw = json.loads(target.read_text(encoding="utf-8"))
    index = load_persisted_decision_index(raw["decision_index"])
    by_id = {record.decision_id: record for record in index.records}
    assert set(by_id) == {"ADR-101", "ADR-102", "ADR-103"}
    assert by_id["ADR-101"].lifecycle_status == "active"
    assert by_id["ADR-102"].lifecycle_status == "active"
    assert by_id["ADR-103"].lifecycle_status == "superseded"
    assert [row["id"] for row in raw["decisions"]] == ["ADR-101", "ADR-102"]


def test_d1d_reimport_creates_immutable_version_and_retry_is_byte_idempotent(tmp_path):
    from mneme.adr_import import apply_import, compile_for_import
    from mneme.decision_index_persistence import load_persisted_decision_index

    adr_dir = tmp_path / "adrs"
    adr_dir.mkdir()
    _write_adr(
        adr_dir,
        "ADR-501",
        "storage",
        body="## Constraints\n\n- FORBID_LITERAL: mongodb\n",
    )
    target = tmp_path / "project_memory.json"
    _seed_empty_memory(target)

    apply_import(compile_for_import(adr_dir), target_path=target)
    first = json.loads(target.read_text(encoding="utf-8"))
    first_index = load_persisted_decision_index(first["decision_index"])
    first_record = first_index.records[0]

    _write_adr(
        adr_dir,
        "ADR-501",
        "storage",
        body="## Constraints\n\n- FORBID_LITERAL: cassandra\n",
    )
    report = compile_for_import(adr_dir)
    apply_import(report, target_path=target, allow_update=True)

    second = json.loads(target.read_text(encoding="utf-8"))
    second_index = load_persisted_decision_index(second["decision_index"])
    second_record = second_index.records[0]
    versions = [
        row for row in second["decision_index"]["versions"]
        if row["decision_id"] == "ADR-501"
    ]
    assert len(versions) == 2
    assert second_record.version_id != first_record.version_id
    active_version = next(
        row for row in versions if row["version_id"] == second_record.version_id
    )
    assert active_version["supersedes_version_id"] == first_record.version_id
    assert any(
        row["version_id"] == first_record.version_id
        and "mongodb" in row["rationale"]
        for row in versions
    )
    assert second["decisions"][0]["rules"][0]["value"] == "cassandra"

    before_retry = target.read_bytes()
    apply_import(report, target_path=target, allow_update=True)
    assert target.read_bytes() == before_retry
    retry = json.loads(target.read_text(encoding="utf-8"))
    assert len([
        row for row in retry["decision_index"]["versions"]
        if row["decision_id"] == "ADR-501"
    ]) == 2


def test_g11_late_adr_import_retry_reuses_original_predecessor(tmp_path):
    from mneme.adr_import import apply_import, compile_for_import
    from mneme.decision_index_persistence import load_persisted_decision_index

    adr_dir = tmp_path / "adrs"
    adr_dir.mkdir()
    adr_path = adr_dir / "ADR-520.md"
    _write_adr(
        adr_dir,
        "ADR-520",
        "storage",
        body="## Constraints\n\n- FORBID_LITERAL: alpha\n",
    )
    a_bytes = adr_path.read_bytes()
    target = tmp_path / "project_memory.json"
    _seed_empty_memory(target)

    apply_import(compile_for_import(adr_dir), target_path=target)
    raw_a1 = json.loads(target.read_text(encoding="utf-8"))
    a1_id = raw_a1["decision_index"]["decisions"][0]["active_version_id"]

    _write_adr(
        adr_dir,
        "ADR-520",
        "storage",
        body="## Constraints\n\n- FORBID_LITERAL: beta\n",
    )
    apply_import(
        compile_for_import(adr_dir),
        target_path=target,
        allow_update=True,
    )
    raw_b = json.loads(target.read_text(encoding="utf-8"))
    b_id = raw_b["decision_index"]["decisions"][0]["active_version_id"]

    adr_path.write_bytes(a_bytes)
    report_a2 = compile_for_import(adr_dir)
    apply_import(report_a2, target_path=target, allow_update=True)
    raw_a2 = json.loads(target.read_text(encoding="utf-8"))
    a2_id = raw_a2["decision_index"]["decisions"][0]["active_version_id"]
    assert a2_id not in {a1_id, b_id}

    _write_adr(
        adr_dir,
        "ADR-520",
        "storage",
        body="## Constraints\n\n- FORBID_LITERAL: gamma\n",
    )
    apply_import(
        compile_for_import(adr_dir),
        target_path=target,
        allow_update=True,
    )
    raw_c = json.loads(target.read_text(encoding="utf-8"))
    c_id = raw_c["decision_index"]["decisions"][0]["active_version_id"]

    before_retry = target.read_bytes()
    apply_import(
        report_a2,
        target_path=target,
        allow_update=True,
        expected_predecessor_version_ids={"ADR-520": b_id},
    )
    after_retry = json.loads(target.read_text(encoding="utf-8"))
    index = load_persisted_decision_index(after_retry["decision_index"])
    assert index.records[0].version_id == c_id
    assert target.read_bytes() == before_retry
    versions = [
        row for row in after_retry["decision_index"]["versions"]
        if row["decision_id"] == "ADR-520"
    ]
    assert len(versions) == 4
    assert {row["version_id"] for row in versions} == {
        a1_id, b_id, a2_id, c_id
    }


def test_d1d_reimport_does_not_silently_carry_removed_rules(tmp_path):
    from mneme.adr_import import apply_import, compile_for_import
    from mneme.decision_index_persistence import load_persisted_decision_index

    adr_dir = tmp_path / "adrs"
    adr_dir.mkdir()
    _write_adr(adr_dir, "ADR-510", "storage")
    target = tmp_path / "project_memory.json"
    _seed_empty_memory(target)
    apply_import(compile_for_import(adr_dir), target_path=target)

    raw_before = json.loads(target.read_text(encoding="utf-8"))
    old_version = raw_before["decision_index"]["decisions"][0]["active_version_id"]
    old_binding_ids = {
        row["rule_id"]
        for row in raw_before["decision_index"]["rules"]
        if row["decision_version_id"] == old_version
    }
    assert old_binding_ids

    _write_adr(
        adr_dir,
        "ADR-510",
        "storage",
        body="Decision remains retrieval-only.\n",
    )
    apply_import(
        compile_for_import(adr_dir),
        target_path=target,
        allow_update=True,
    )

    raw_after = json.loads(target.read_text(encoding="utf-8"))
    index = load_persisted_decision_index(raw_after["decision_index"])
    record = index.records[0]
    assert index.rules_for_decision("ADR-510") == ()
    assert any(
        row["rule_id"] in old_binding_ids
        and row["decision_version_id"] == old_version
        for row in raw_after["decision_index"]["rules"]
    )
    assert raw_after["decisions"][0]["rules"] == []
    assert record.version_id != old_version


def test_g14_adr_supersedes_persists_relationship_and_deactivates_target(tmp_path):
    from mneme.adr_import import apply_import, compile_for_import
    from mneme.decision_index_persistence import load_persisted_decision_index

    adr_dir = tmp_path / "adrs"
    adr_dir.mkdir()
    _write_adr(adr_dir, "ADR-601", "storage")
    target = tmp_path / "project_memory.json"
    _seed_empty_memory(target)
    apply_import(compile_for_import(adr_dir), target_path=target)

    first = json.loads(target.read_text(encoding="utf-8"))
    first_index = load_persisted_decision_index(first["decision_index"])
    old_target_version = first_index.records[0].version_id

    _write_adr(
        adr_dir,
        "ADR-602",
        "storage",
        body="## Constraints\n\n- FORBID_LITERAL: cassandra\n",
        supersedes=["ADR-601"],
    )
    apply_import(compile_for_import(adr_dir), target_path=target)

    raw = json.loads(target.read_text(encoding="utf-8"))
    index = load_persisted_decision_index(raw["decision_index"])
    by_id = {record.decision_id: record for record in index.records}
    assert by_id["ADR-601"].lifecycle_status == "superseded"
    assert by_id["ADR-601"].version_id == old_target_version
    assert by_id["ADR-602"].relationships == (("supersedes", "ADR-601"),)
    assert [row["id"] for row in raw["decisions"]] == ["ADR-602"]


def test_d1d_reimport_refuses_general_lifecycle_change_without_supersedes(
    tmp_path,
):
    from mneme.adr_import import apply_import, compile_for_import

    adr_dir = tmp_path / "adrs"
    adr_dir.mkdir()
    _write_adr(adr_dir, "ADR-650", "storage")
    target = tmp_path / "project_memory.json"
    _seed_empty_memory(target)
    apply_import(compile_for_import(adr_dir), target_path=target)
    before = target.read_bytes()

    _write_adr(
        adr_dir,
        "ADR-650",
        "storage",
        status="deprecated",
    )
    with pytest.raises(RuntimeError, match="General lifecycle editing is D1E"):
        apply_import(
            compile_for_import(adr_dir),
            target_path=target,
            allow_update=True,
        )
    assert target.read_bytes() == before


# ── Partial import under --approve-conflicts ────────────────────────────────


def _write_adr(
    adr_dir: Path,
    adr_id: str,
    scope: str,
    *,
    date: str = "2026-04-15",
    priority: str = "normal",
    body: str = "## Constraints\n\n- FORBID_LITERAL: mongodb\n",
    supersedes: list[str] | None = None,
    status: str = "accepted",
) -> None:
    supersedes_block = ""
    if supersedes:
        supersedes_block = "supersedes:\n" + "".join(
            f"  - {target}\n" for target in supersedes
        )
    (adr_dir / f"{adr_id}.md").write_text(
        "---\n"
        f"id: {adr_id}\n"
        f"title: {adr_id} title\n"
        f"status: {status}\n"
        f"priority: {priority}\n"
        f"date: {date}\n"
        f"scope: {json.dumps(scope)}\n"
        f"{supersedes_block}"
        "---\n\n"
        f"{body}",
        encoding="utf-8",
    )


def _seed_empty_memory(path: Path) -> None:
    path.write_text(json.dumps({
        "meta": {"name": "x", "description": "x", "version": "1.0.0", "owner": "x", "created": "2026-01-01"},
        "items": [], "examples": [], "decisions": [],
    }), encoding="utf-8")
    migrate_memory_fixture(path)  # ADR-030 §1: no implicit migration


def _one_conflict_one_clean(tmp_path: Path) -> Path:
    adr_dir = tmp_path / "adrs"
    adr_dir.mkdir()
    _write_adr(adr_dir, "ADR-301", "api")
    _write_adr(adr_dir, "ADR-302", "api")
    # Loser in the conflicting scope: lower priority. The whole scope is
    # skipped, so it must not leak into the active set either.
    _write_adr(adr_dir, "ADR-303", "api", priority="exception")
    _write_adr(adr_dir, "ADR-310", "storage")
    return adr_dir


def test_partial_report_cannot_be_applied_even_with_overrides(tmp_path):
    from mneme.adr_import import apply_import, compile_for_import, format_preview

    adr_dir = _one_conflict_one_clean(tmp_path)
    bad = adr_dir / "ADR-305.md"
    bad.write_text("broken", encoding="utf-8")
    target = tmp_path / "memory.json"
    _seed_empty_memory(target)
    before = target.read_bytes()

    report = compile_for_import(adr_dir)
    assert [failure.path for failure in report.parse_failures] == [bad]
    assert [d.id for d in report.decisions] == ["ADR-310"]
    assert report.skipped_scopes == {"api": ["ADR-301", "ADR-302"]}
    assert "ADR-305.md" in format_preview(report, collisions=[])

    with pytest.raises(RuntimeError, match="parse errors"):
        apply_import(report, target, allow_update=True, approve_conflicts=True)
    assert target.read_bytes() == before


def test_compile_for_import_keeps_clean_scopes_when_one_scope_conflicts(tmp_path):
    from mneme.adr_import import compile_for_import

    report = compile_for_import(_one_conflict_one_clean(tmp_path))

    contradictions = [
        d for d in report.diagnostics if d.kind == "active_active_contradiction"
    ]
    assert [d.adr_id for d in contradictions] == ["ADR-301,ADR-302"]
    assert {n.id for n in report.active_nodes} == {"ADR-310"}
    assert [d.id for d in report.decisions] == ["ADR-310"]
    assert set(report.adr_sources_by_id) == {"ADR-310"}


def test_apply_import_with_approval_writes_only_clean_scope(tmp_path):
    from mneme.adr_import import apply_import, compile_for_import

    target = tmp_path / "project_memory.json"
    _seed_empty_memory(target)
    report = compile_for_import(_one_conflict_one_clean(tmp_path))

    written = apply_import(report, target_path=target, approve_conflicts=True)

    assert written == ["ADR-310"]
    persisted = json.loads(target.read_text(encoding="utf-8"))
    assert [d["id"] for d in persisted["decisions"]] == ["ADR-310"]


def test_apply_import_without_approval_still_refuses_partial_corpus(tmp_path):
    from mneme.adr_import import apply_import, compile_for_import

    target = tmp_path / "project_memory.json"
    _seed_empty_memory(target)
    before = target.read_text(encoding="utf-8")
    report = compile_for_import(_one_conflict_one_clean(tmp_path))

    with pytest.raises(RuntimeError, match="active-active"):
        apply_import(report, target_path=target, approve_conflicts=False)
    assert target.read_text(encoding="utf-8") == before


def test_compile_for_import_reports_and_skips_every_conflicting_scope(tmp_path):
    from mneme.adr_import import apply_import, compile_for_import

    adr_dir = tmp_path / "adrs"
    adr_dir.mkdir()
    _write_adr(adr_dir, "ADR-401", "api")
    _write_adr(adr_dir, "ADR-402", "api")
    _write_adr(adr_dir, "ADR-411", "storage.cache")
    _write_adr(adr_dir, "ADR-412", "storage.cache")
    _write_adr(adr_dir, "ADR-413", "storage.cache")
    _write_adr(adr_dir, "ADR-420", "billing")
    _write_adr(adr_dir, "ADR-430", "")

    report = compile_for_import(adr_dir)

    contradictions = [
        d for d in report.diagnostics if d.kind == "active_active_contradiction"
    ]
    assert sorted(d.adr_id for d in contradictions) == [
        "ADR-401,ADR-402",
        "ADR-411,ADR-412,ADR-413",
    ]
    assert any("'api'" in d.message for d in contradictions)
    assert any("'storage.cache'" in d.message for d in contradictions)
    assert {n.id for n in report.active_nodes} == {"ADR-420", "ADR-430"}

    target = tmp_path / "project_memory.json"
    _seed_empty_memory(target)
    written = apply_import(report, target_path=target, approve_conflicts=True)
    assert sorted(written) == ["ADR-420", "ADR-430"]


def test_resolve_precedence_still_raises_on_first_ambiguous_scope(tmp_path):
    """compile_adrs / resolve_precedence stay strict; only import is partial."""
    from mneme.adr_compiler import resolve_precedence
    from mneme.adr_schema import ADRPrecedenceError

    adrs = parse_adr_directory(_one_conflict_one_clean(tmp_path))
    with pytest.raises(ADRPrecedenceError) as excinfo:
        resolve_precedence(adrs)
    assert excinfo.value.scope == "api"


def test_r5_source_revision_binds_to_parsed_bytes_not_disk_at_apply(tmp_path):
    """ADR-030 §10: an edit between compile and apply cannot re-pin provenance."""
    import hashlib

    from mneme.adr_import import apply_import, compile_for_import

    adr_dir = tmp_path / "adrs"
    adr_dir.mkdir()
    _write_adr(
        adr_dir,
        "ADR-530",
        "storage",
        body="## Constraints\n\n- FORBID_LITERAL: alpha\n",
    )
    adr_path = adr_dir / "ADR-530.md"
    parsed_bytes = adr_path.read_bytes()
    target = tmp_path / "project_memory.json"
    _seed_empty_memory(target)

    report = compile_for_import(adr_dir)
    _write_adr(
        adr_dir,
        "ADR-530",
        "storage",
        body="## Constraints\n\n- FORBID_LITERAL: beta\n",
    )
    assert adr_path.read_bytes() != parsed_bytes

    apply_import(report, target_path=target)

    raw = json.loads(target.read_text(encoding="utf-8"))
    (version,) = [
        row for row in raw["decision_index"]["versions"]
        if row["decision_id"] == "ADR-530"
    ]
    parsed_revision = hashlib.sha256(parsed_bytes).hexdigest()
    assert version["source_evidence"][0]["source_revision"] == parsed_revision
    assert version["occurrence_source_identity"] == [
        "ADR-530", parsed_revision, "adr-import"
    ]
    (rule,) = [
        row for row in raw["decision_index"]["rules"]
        if row["decision_id"] == "ADR-530"
    ]
    assert rule["rule_payload"] == {"value": "alpha"}


# ── D1D canonical-writer contract (replaces #444's ADR-import containment) ───
#
# Since D1D, ADR import is a canonical authority writer, not a legacy
# decisions[] writer, so the #444 legacy-writer guard no longer applies to it.
# These tests pin the contract that replaced it (ADR-030 §1). Since D1E1 it
# never migrates: section-less targets refuse with
# DecisionIndexMigrationRequired, and only `mneme decision-index migrate`
# turns them canonical.

_NATIVE_DECISION = {
    "id": "D-NATIVE",
    "decision": "Keep the native decision",
    "rationale": "pre-existing",
    "scope": ["general"],
    "constraints": [],
    "anti_patterns": [],
    "rules": [{"type": "FORBID_LITERAL", "value": "native_literal"}],
    "created_at": "2026-01-01T00:00:00Z",
    "updated_at": "2026-01-01T00:00:00Z",
}


def _contract_memory(path: Path) -> Path:
    path.write_text(json.dumps({
        "meta": {"name": "x", "description": "x"},
        "items": [],
        "examples": [],
        "decisions": [dict(_NATIVE_DECISION)],
    }, indent=2) + "\n", encoding="utf-8")
    return path


def _contract_corpus(tmp_path: Path) -> Path:
    adr_dir = tmp_path / "adrs"
    adr_dir.mkdir()
    _write_adr(
        adr_dir,
        "ADR-540",
        "storage",
        body="## Constraints\n\n- FORBID_LITERAL: contract_literal\n",
    )
    return adr_dir


def _assert_snapshot_derived_from_canonical(path: Path) -> dict:
    from mneme.decision_index_persistence import (
        load_persisted_decision_index,
        verify_compatibility_snapshot,
    )
    from mneme.memory_store import MemoryStore

    raw = json.loads(path.read_text(encoding="utf-8"))
    index = load_persisted_decision_index(raw["decision_index"])
    projected = verify_compatibility_snapshot(raw, index, path)
    store = MemoryStore(path)
    store.load()
    assert [d.id for d in store.decisions()] == [d.id for d in projected]
    return raw


def test_d1d_canonical_target_import_writes_through_decision_index(tmp_path):
    from mneme.adr_import import apply_import, compile_for_import
    from mneme.decision_index_persistence import migrate_memory_file

    target = _contract_memory(tmp_path / "project_memory.json")
    assert migrate_memory_file(target) is True

    written = apply_import(compile_for_import(_contract_corpus(tmp_path)), target)

    assert written == ["ADR-540"]
    raw = _assert_snapshot_derived_from_canonical(target)
    canonical_ids = [
        row["decision_id"] for row in raw["decision_index"]["decisions"]
    ]
    assert canonical_ids == ["D-NATIVE", "ADR-540"]
    (version,) = [
        row for row in raw["decision_index"]["versions"]
        if row["decision_id"] == "ADR-540"
    ]
    assert version["source_evidence"][0]["source_type"] == "adr"
    assert [row["id"] for row in raw["decisions"]] == ["D-NATIVE", "ADR-540"]


def test_d1e1_sectionless_target_refuses_without_implicit_migration(tmp_path):
    """ADR-030 §1: ADR import never migrates; section-less memory refuses."""
    from mneme.adr_import import apply_import, compile_for_import
    from mneme.decision_index_persistence import DecisionIndexMigrationRequired

    target = _contract_memory(tmp_path / "project_memory.json")
    before = target.read_bytes()

    with pytest.raises(DecisionIndexMigrationRequired):
        apply_import(compile_for_import(_contract_corpus(tmp_path)), target)

    assert target.read_bytes() == before


def test_d1e1_import_cannot_bypass_lossless_migration(tmp_path):
    """Lossy section-less memory is refused, never implicitly canonicalized.

    Before D1E1, ADR import migrated this target implicitly and erased the
    EventCatalog decision's provenance and extra field.
    """
    from mneme.adr_import import apply_import, compile_for_import
    from mneme.decision_index_persistence import DecisionIndexMigrationRequired

    target = tmp_path / "project_memory.json"
    target.write_text(json.dumps({
        "meta": {"name": "x", "description": "x"},
        "items": [],
        "examples": [],
        "decisions": [{
            "id": "EC-1",
            "decision": "Payments own refunds",
            "source": {"type": "eventcatalog", "path": "d/r.md", "sha256": "ab" * 32},
            "notes": "owner: payments",
        }],
    }, indent=2) + "\n", encoding="utf-8")
    before = target.read_bytes()

    with pytest.raises(DecisionIndexMigrationRequired):
        apply_import(compile_for_import(_contract_corpus(tmp_path)), target)

    assert target.read_bytes() == before


def test_d1e1_explicitly_migrated_target_imports_deterministically(tmp_path):
    from mneme.adr_import import apply_import, compile_for_import

    corpus = _contract_corpus(tmp_path)
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    first = _contract_memory(tmp_path / "a" / "project_memory.json")
    second = _contract_memory(tmp_path / "b" / "project_memory.json")
    migrate_memory_fixture(first)
    migrate_memory_fixture(second)

    apply_import(compile_for_import(corpus), first)
    apply_import(compile_for_import(corpus), second)

    raw = _assert_snapshot_derived_from_canonical(first)
    assert raw["decision_index"]["schema"] == "mneme.decision-index/v2"
    assert [row["id"] for row in raw["decisions"]] == ["D-NATIVE", "ADR-540"]
    # Deterministic: identical inputs produce identical canonical bytes.
    assert first.read_bytes() == second.read_bytes()


@pytest.mark.parametrize("corruption", ["divergent_snapshot", "invalid_index"])
def test_d1d_invalid_or_divergent_canonical_target_fails_closed(
    tmp_path, corruption
):
    from mneme.adr_import import apply_import, compile_for_import
    from mneme.decision_index_persistence import migrate_memory_file

    target = _contract_memory(tmp_path / "project_memory.json")
    assert migrate_memory_file(target) is True
    raw = json.loads(target.read_text(encoding="utf-8"))
    if corruption == "divergent_snapshot":
        # A hand edit to the derived snapshot only.
        raw["decisions"][0]["rules"].append(
            {"type": "FORBID_LITERAL", "value": "snapshot_only"}
        )
    else:
        raw["decision_index"]["versions"][0]["statement"] = "tampered"
    target.write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")
    before = target.read_bytes()

    with pytest.raises(RuntimeError, match="not valid canonical state"):
        apply_import(compile_for_import(_contract_corpus(tmp_path)), target)

    assert target.read_bytes() == before
