from __future__ import annotations

from run_regressions_ot import (
    EXPECTED_IDS,
    MANDATORY_VARIANTS,
    check_regressions,
    load_regressions,
    validate_results,
)


def _result(case_id: str, variants=None):
    required = MANDATORY_VARIANTS[case_id]
    if variants is None:
        variants = {
            variant: {
                "evidence": {
                    "production_path": "test",
                    "fault_applied": True,
                    "production_classification": "UNEVALUATED",
                }
            }
            for variant in required
        }
    return {"id": case_id, "variants": variants}


def test_regression_ids_are_frozen():
    assert check_regressions(load_regressions()) == []


def test_repeated_ids_cannot_satisfy_33():
    results = [_result("OT-R1.1") for _ in range(33)]
    ok, problems, _derived = validate_results(load_regressions(), results)
    assert ok is False
    assert any("duplicate" in problem for problem in problems)
    assert any("missing" in problem for problem in problems)


def test_missing_mandatory_variant_cannot_satisfy_closure():
    results = []
    for case_id in EXPECTED_IDS:
        required = MANDATORY_VARIANTS[case_id]
        variants = {
            required[0]: {
                "evidence": {
                    "production_path": "test",
                    "fault_applied": True,
                    "production_classification": "UNEVALUATED",
                }
            }
        }
        results.append({"id": case_id, "variants": variants})
    ok, problems, _derived = validate_results(load_regressions(), results)
    assert ok is False
    assert any("variant mismatch" in problem for problem in problems)


def test_unknown_result_id_is_rejected():
    results = [_result(case_id) for case_id in EXPECTED_IDS]
    results.append({"id": "OT-R9.9", "variants": {}})
    ok, problems, _derived = validate_results(load_regressions(), results)
    assert ok is False
    assert any("unknown" in problem for problem in problems)


def test_missing_result_is_rejected():
    results = [_result(case_id) for case_id in EXPECTED_IDS[:-1]]
    ok, problems, _derived = validate_results(load_regressions(), results)
    assert ok is False
    assert any("missing" in problem for problem in problems)


def test_variant_evidence_must_attest_the_fault():
    results = [_result(case_id) for case_id in EXPECTED_IDS]
    results[0]["variants"]["genuine_opentofu_envelope"]["evidence"]["fault_applied"] = False
    ok, problems, _derived = validate_results(load_regressions(), results)
    assert ok is False
    assert any("does not attest" in problem for problem in problems)
