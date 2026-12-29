"""OT2 regression runner.

The runner validates the frozen 33 IDs, exact mandatory variants and per-variant
fault evidence. It derives each case outcome from its variant outcomes using
Phase 0 aggregation semantics; it does not accept a case-level boolean.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from adapter_ot.phase0_reuse import phase0_adapter, phase0_primitives

OT_ROOT = Path(__file__).resolve().parent
REGRESSIONS = OT_ROOT / "REGRESSIONS-OT.json"
EXPECTED_IDS = (
    "OT-R1.1", "OT-R1.2", "OT-R1.3",
    "OT-R2.1", "OT-R2.2", "OT-R2.3", "OT-R2.4", "OT-R2.5", "OT-R2.6",
    "OT-R3.1", "OT-R3.2", "OT-R3.3", "OT-R3.4", "OT-R3.5", "OT-R3.6", "OT-R3.7",
    "OT-R4.1", "OT-R4.2", "OT-R4.3", "OT-R4.4", "OT-R4.5", "OT-R4.6",
    "OT-R5.1", "OT-R5.2", "OT-R5.3", "OT-R5.4", "OT-R5.5",
    "OT-R6.1", "OT-R6.2", "OT-R6.3", "OT-R6.4", "OT-R6.5", "OT-R6.6",
)
MANDATORY_VARIANTS = {
    "OT-R1.1": ("genuine_opentofu_envelope",),
    "OT-R1.2": ("missing_profile", "unrecognized_profile"),
    "OT-R1.3": ("applyable", "complete", "deferred_changes"),
    "OT-R2.1": ("terraform_plan_opentofu_profile",),
    "OT-R2.2": ("opentofu_plan_terraform_profile",),
    "OT-R2.3": ("phase0_evidence_to_ot_verifier",),
    "OT-R2.4": ("foreign_provenance", "foreign_execution_evidence", "fresh_execution_observation"),
    "OT-R2.5": ("phase0_approval_to_ot_final",),
    "OT-R2.6": ("ot_approval_to_phase0_final",),
    "OT-R3.1": ("forget",),
    "OT-R3.2": ("forget_create",),
    "OT-R3.3": ("ephemeral_null_after",),
    "OT-R3.4": ("data_not_excluded",),
    "OT-R3.5": ("data_on_exclusion_list",),
    "OT-R3.6": ("mode_absent", "mode_null", "mode_non_string", "mode_unknown"),
    "OT-R3.7": ("enabled_false", "removed_block"),
    "OT-R4.1": ("errored_true",),
    "OT-R4.2": ("resource_changes_missing", "resource_changes_not_list"),
    "OT-R4.3": ("resource_drift_non_empty",),
    "OT-R4.4": ("binary_plan_digest_mismatch",),
    "OT-R4.5": ("show_json_bytes_mismatch",),
    "OT-R4.6": ("timestamp_outside_window", "generation_missing"),
    "OT-R5.1": ("format_major_unsupported",),
    "OT-R5.2": ("format_minor_unknown",),
    "OT-R5.3": ("format_missing", "format_non_string"),
    "OT-R5.4": ("relevant_attribute_missing", "relevant_attribute_null_after"),
    "OT-R5.5": ("after_unknown_relevant_field",),
    "OT-R6.1": ("provider_host_not_registry",),
    "OT-R6.2": ("provider_version_not_6_74_0",),
    "OT-R6.3": ("provider_archive_digest_mismatch",),
    "OT-R6.4": ("lock_changed_or_mutated_by_init",),
    "OT-R6.5": ("dev_overrides", "plugin_cache", "implied_mirror", "direct_installation"),
    "OT-R6.6": ("provider_package_missing", "network_attempt_uninstrumented"),
}
VALID = frozenset({"PASS", "BLOCK", "UNEVALUATED", "NO_VERIFIED_PASS", "REJECT_EVIDENCE"})


def load_regressions(path: Path = REGRESSIONS) -> dict[str, Any]:
    document = phase0_primitives.load_json(path)
    cases = document.get("cases")
    if not isinstance(cases, list):
        raise TypeError("regression cases is missing or not a list")
    return document


def check_regressions(document: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    cases = document.get("cases") or []
    ids = [case.get("id") for case in cases if isinstance(case, dict)]
    if tuple(ids) != EXPECTED_IDS:
        problems.append("regression IDs or order do not match the frozen 33")
    if len(set(ids)) != len(ids):
        problems.append("regression IDs are not unique")
    by_id = {case.get("id"): case for case in cases if isinstance(case, dict)}
    for case_id, variants in MANDATORY_VARIANTS.items():
        case = by_id.get(case_id)
        if not isinstance(case, dict):
            problems.append(f"missing regression {case_id}")
            continue
        declared = case.get("variants")
        if declared != list(variants):
            problems.append(f"{case_id} mandatory variants do not match the freeze")
        if not case.get("expected"):
            problems.append(f"{case_id} lacks an expected outcome")
    for case_id in by_id:
        if case_id not in MANDATORY_VARIANTS:
            problems.append(f"unknown regression {case_id}")
    return problems


def _normalize_expected(case_id: str, text: str) -> str | None:
    if text == "normal classification":
        return None
    if text == "reject":
        return "REJECT_EVIDENCE"
    if text in {"config_integrity_failure", "failure", "failure_before_opa", "failure_no_evidence"}:
        return "NON_PASS"
    if text == "UNEVALUATED_no_observation":
        return "UNEVALUATED_OR_REJECT"
    if text in {"non_managed_mode_UNEVALUATED", "invalid_mode", "UNEVALUATED_no_disappearance"}:
        return "UNEVALUATED"
    if text == "explicitly_excluded":
        return None
    return text


def _derive_variant(variant: str, evidence: Any) -> str:
    if not isinstance(evidence, dict):
        raise TypeError(f"variant {variant} lacks evidence")
    production_path = evidence.get("production_path")
    if not isinstance(production_path, str) or not production_path:
        raise ValueError(f"variant {variant} lacks a production path")
    checks = evidence.get("checks")
    if not isinstance(checks, dict):
        raise TypeError(f"variant {variant} lacks production checks")
    if checks.get("config_integrity") is False:
        return "UNEVALUATED"
    recognition = checks.get("recognition_state")
    if recognition in {"missing", "unrecognized"}:
        return "UNEVALUATED"
    if recognition == "mismatch":
        return "REJECT_EVIDENCE"
    envelope = checks.get("envelope_classification")
    if envelope in {"UNEVALUATED", "REJECT_EVIDENCE"}:
        return envelope
    if checks.get("schema_valid") is False:
        return "UNEVALUATED"
    if checks.get("subject_status") == "mismatch":
        return "REJECT_EVIDENCE"
    binding_status = checks.get("binding_status")
    if binding_status not in (None, "valid"):
        return "NO_VERIFIED_PASS"
    if checks.get("execution_verified") is not True:
        return "UNEVALUATED"
    policy_status = checks.get("policy_status")
    if policy_status in VALID:
        return policy_status
    if checks.get("inventory_status") == "explicitly_excluded":
        return "PASS"
    raise ValueError(f"variant {variant} has no derivable production outcome")


def _validate_result(case_id: str, result: Any) -> tuple[bool, str]:
    if not isinstance(result, dict):
        return False, f"{case_id}: result is not an object"
    if result.get("id") != case_id:
        return False, f"{case_id}: result id mismatch"
    variants = result.get("variants")
    if not isinstance(variants, dict):
        return False, f"{case_id}: variants are missing"
    required = MANDATORY_VARIANTS[case_id]
    if set(variants) != set(required):
        missing = sorted(set(required) - set(variants))
        extra = sorted(set(variants) - set(required))
        return False, f"{case_id}: variant mismatch missing={missing} extra={extra}"
    derived = []
    for variant in required:
        try:
            evidence = variants[variant].get("evidence")
            if case_id == "OT-R3.5" and evidence.get("inventory_status") != "explicitly_excluded":
                return False, f"{case_id}: variant {variant} does not prove explicit exclusion"
            derived.append(_derive_variant(variant, evidence))
        except (AttributeError, TypeError, ValueError) as exc:
            return False, f"{case_id}: {exc}"
    aggregate = phase0_adapter.aggregate_case_classification(derived)
    expected = _normalize_expected(case_id, str(result.get("expected", "")))
    if expected is None:
        ok = aggregate in VALID
    elif expected == "NON_PASS":
        ok = aggregate != "PASS"
    elif expected == "UNEVALUATED_OR_REJECT":
        ok = aggregate in {"UNEVALUATED", "REJECT_EVIDENCE"}
    else:
        ok = aggregate == expected
    return ok, aggregate


def validate_results(document: dict[str, Any], results: Any) -> tuple[bool, list[str], dict[str, str]]:
    problems: list[str] = []
    if not isinstance(results, list):
        return False, ["prepared results is not a list"], {}
    ids = [result.get("id") for result in results if isinstance(result, dict)]
    if len(ids) != 33:
        problems.append(f"expected 33 regression results, found {len(ids)}")
    duplicates = sorted({case_id for case_id in ids if ids.count(case_id) > 1})
    if duplicates:
        problems.append(f"duplicate regression results: {duplicates}")
    missing = sorted(set(EXPECTED_IDS) - set(ids))
    if missing:
        problems.append(f"missing regression results: {missing}")
    unknown = sorted(set(ids) - set(EXPECTED_IDS))
    if unknown:
        problems.append(f"unknown regression results: {unknown}")
    derived: dict[str, str] = {}
    for result in results:
        if not isinstance(result, dict):
            problems.append("result is not an object")
            continue
        case_id = result.get("id")
        if case_id not in MANDATORY_VARIANTS:
            continue
        ok, detail = _validate_result(case_id, result)
        derived[case_id] = detail
        if not ok:
            problems.append(f"{case_id}: derived outcome did not satisfy the freeze ({detail})")
    by_id = {case["id"]: case for case in document["cases"]}
    for case_id, detail in derived.items():
        expected = _normalize_expected(case_id, str(by_id[case_id]["expected"]))
        if expected and expected not in {"NON_PASS", "UNEVALUATED_OR_REJECT"} and detail != expected:
            problems.append(f"{case_id}: derived {detail} does not match frozen {expected}")
    return not problems, problems, derived


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--prepared", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    document = load_regressions()
    problems = check_regressions(document)
    if problems:
        print(json.dumps({"valid": False, "problems": problems}, indent=2))
        return 1
    if args.prepared is None:
        print(json.dumps({
            "valid": True,
            "mode": "check_only",
            "regressions": len(document["cases"]),
            "note": "OT2.2 orchestration results are required to execute.",
        }, indent=2))
        return 0
    prepared = phase0_primitives.load_json(args.prepared)
    results = prepared.get("results")
    ok, problems, derived = validate_results(document, results)
    summary = {
        "schema": "mneme.inf-e1.opentofu.regression-summary/v0",
        "regressions": len(results) if isinstance(results, list) else 0,
        "derived": derived,
        "problems": problems,
        "closure": ok,
    }
    if args.out is not None:
        phase0_primitives.write_json(args.out, summary)
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
