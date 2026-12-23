"""Create the frozen E4-OT synthetic fault from a genuine OpenTofu base plan.

E4-OT is exactly ``errored: true`` on an otherwise unchanged base plan. It is
synthetic fault evidence, never genuine output, and never eligible for PASS.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from adapter_ot.phase0_reuse import phase0_primitives


def mutate_errored(base_plan: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    if not isinstance(base_plan, dict):
        raise TypeError("base plan is not an object")
    if base_plan.get("errored") is not False:
        raise ValueError("base plan must have errored: false")
    mutated = json.loads(json.dumps(base_plan))
    mutated["errored"] = True
    mutation = {
        "path": "errored",
        "before": False,
        "after": True,
        "kind": "envelope_fault",
        "case_id": "E4-OT",
    }
    return mutated, mutation


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mutation-out", type=Path, required=True)
    args = parser.parse_args(argv)
    base_bytes = args.base.read_bytes()
    base = json.loads(base_bytes)
    mutated, mutation = mutate_errored(base)
    args.out.write_text(json.dumps(mutated, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    record = {
        "schema": "mneme.inf-e1.opentofu.e4-ot-mutation/v0",
        "base_plan": str(args.base),
        "base_plan_sha256": phase0_primitives.sha256_bytes(base_bytes),
        "mutated_plan": str(args.out),
        "mutated_plan_sha256": phase0_primitives.sha256_file(args.out),
        "mutation": mutation,
    }
    args.mutation_out.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
