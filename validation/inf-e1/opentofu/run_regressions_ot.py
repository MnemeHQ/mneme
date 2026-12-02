"""OT2 regression runner scaffold.

Validates the frozen 33 regression IDs and mandatory variants. OT2.1 does not
execute regressions. OT2.2 produces a prepared result manifest; this runner
compares it against the frozen expectations.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from adapter_ot.phase0_reuse import phase0_primitives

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
    "OT-R1.2": 2,
    "OT-R1.3": 3,
    "OT-R3.6": 4,
    "OT-R3.7": 2,
    "OT-R4.2": 2,
    "OT-R4.6": 2,
    "OT-R5.3": 2,
    "OT-R5.4": 2,
    "OT-R6.5": 4,
    "OT-R6.6": 2,
    "OT-R2.4": 3,
}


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
    for case_id, minimum in MANDATORY_VARIANTS.items():
        case = by_id.get(case_id)
        variants = case.get("variants") if isinstance(case, dict) else None
        if not isinstance(variants, list) or len(variants) < minimum:
            problems.append(f"{case_id} lacks its mandatory variants (need {minimum})")
    for case_id in EXPECTED_IDS:
        case = by_id.get(case_id)
        if not isinstance(case, dict):
            problems.append(f"missing regression {case_id}")
        elif not case.get("expected"):
            problems.append(f"{case_id} lacks an expected outcome")
    return problems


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
            "note": "OT2.2 prepared regression results are required to execute.",
        }, indent=2))
        return 0
    prepared = phase0_primitives.load_json(args.prepared)
    results = prepared.get("results")
    if not isinstance(results, list):
        print(json.dumps({"valid": False, "problems": ["prepared results is not a list"]}, indent=2))
        return 1
    by_id = {case["id"]: case for case in document["cases"]}
    mismatches = []
    for result in results:
        case_id = result.get("id")
        expected = by_id.get(case_id, {}).get("expected")
        if expected != result.get("observed"):
            mismatches.append({"id": case_id, "expected": expected, "observed": result.get("observed")})
    summary = {
        "schema": "mneme.inf-e1.opentofu.regression-summary/v0",
        "regressions": len(results),
        "mismatches": mismatches,
    }
    if args.out is not None:
        phase0_primitives.write_json(args.out, summary)
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if not mismatches and len(results) == 33 else 1


if __name__ == "__main__":
    sys.exit(main())
