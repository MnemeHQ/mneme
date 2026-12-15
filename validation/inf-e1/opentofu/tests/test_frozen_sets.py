from __future__ import annotations

import json
from pathlib import Path

from adapter_ot.phase0_reuse import phase0_manifest_sha256
from fixtures.mutate_e4_ot import mutate_errored
from run_matrix_ot import check_expectations, load_expectations
from run_regressions_ot import check_regressions, load_regressions


def test_all_23_acceptance_rows_are_present():
    document = load_expectations()
    problems, _warnings = check_expectations(document)
    assert problems == []
    assert len(document["cases"]) == 23


def test_e4_ot_is_frozen_as_errored_mutation():
    case = next(case for case in load_expectations()["cases"] if case["id"] == "E4-OT")
    assert case["expected_classification"] == "UNEVALUATED"
    assert case["provenance_class"] == "synthetic_fault_injection"
    assert "errored" in case["note"]


def test_e2_e3_are_generated():
    cases = {case["id"]: case for case in load_expectations()["cases"]}
    assert cases["E2"]["provenance_class"] == "toolchain_generated_opentofu"
    assert cases["E3"]["provenance_class"] == "toolchain_generated_opentofu"


def test_all_33_regressions_are_present():
    document = load_regressions()
    assert check_regressions(document) == []
    assert len(document["cases"]) == 33


def test_mandatory_regression_variants_are_present():
    cases = {case["id"]: case for case in load_regressions()["cases"]}
    assert len(cases["OT-R3.6"]["variants"]) == 4
    assert len(cases["OT-R3.7"]["variants"]) == 2
    assert len(cases["OT-R6.5"]["variants"]) == 4
    assert len(cases["OT-R6.6"]["variants"]) == 2
    assert len(cases["OT-R2.4"]["variants"]) == 3


def test_errored_mutation_changes_only_errored():
    base = {"format_version": "1.2", "errored": False, "resource_changes": []}
    mutated, mutation = mutate_errored(base)
    assert mutated["errored"] is True
    assert mutated["format_version"] == "1.2"
    assert base["errored"] is False
    assert mutation["path"] == "errored"


def test_errored_mutation_rejects_non_false_base():
    try:
        mutate_errored({"errored": True})
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError")


def test_phase0_reuse_digest_is_stable(ot_root: Path):
    lock = json.loads((ot_root / "experiment.lock.json").read_text(encoding="utf-8"))
    assert lock["phase0_reuse"]["manifest_sha256"] == phase0_manifest_sha256()
