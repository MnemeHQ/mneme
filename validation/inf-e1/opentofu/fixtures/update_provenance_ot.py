"""Fill OpenTofu fixture provenance from an OT2.2 generation manifest (not run in OT2.1)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from adapter_ot.phase0_reuse import phase0_primitives


def _entry_for(case_id: str, fixture: str) -> dict[str, Any]:
    return {
        "case_id": case_id,
        "fixture": fixture,
        "class": "toolchain_generated_opentofu",
        "genuine_opentofu_output": True,
        "fixture_sha256": None,
        "generated_plan_sha256": None,
        "base_plan_sha256": None,
        "mutation": None,
        "generation": None,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--generation-manifest", type=Path, required=True)
    parser.add_argument("--fixtures-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--tofu-lock", type=Path, required=True)
    parser.add_argument("--e4-mutation", type=Path, required=True)
    parser.add_argument("--overrides-dir", type=Path, required=True)
    args = parser.parse_args(argv)

    manifest = json.loads(args.generation_manifest.read_text(encoding="utf-8"))
    lock = json.loads(args.tofu_lock.read_text(encoding="utf-8"))
    provider = lock["aws_provider"]
    cases = manifest.get("cases", {})
    entries: list[dict[str, Any]] = []
    for case_id, record in sorted(cases.items()):
        fixture = f"fixtures/{record['fixture']}"
        path = args.fixtures_dir / record["fixture"]
        entry = _entry_for(case_id.upper() if case_id.startswith("e") else case_id, fixture)
        digest = phase0_primitives.sha256_file(path)
        entry["fixture_sha256"] = digest
        entry["generated_plan_sha256"] = digest
        override_name = "inline_versions_ot_override.tf" if case_id == "unsupported-inline-sg" else "versions_ot_override.tf"
        entry["generation"] = {
            "producer": "opentofu",
            "tofu_version": manifest.get("tofu_version"),
            "aws_provider_version": provider["version"],
            "provider_lock_sha256": provider["lock_file_sha256"],
            "plan_format_version": record.get("format_version"),
            "generator": "fixtures/generate_fixtures_ot.py",
            "source_module": "validation/inf-e1/phase0/terraform",
            "override": f"fixtures/overrides/{override_name}",
            "override_sha256": phase0_primitives.sha256_file(args.overrides_dir / override_name),
        }
        if "state_fixture" in record:
            entry["generation"]["state_fixture"] = record["state_fixture"]
        entries.append(entry)

    # E4-OT: synthetic errored mutation of the genuine P1 base.
    e4_record = json.loads(args.e4_mutation.read_text(encoding="utf-8"))
    entries.append(
        {
            "case_id": "E4-OT",
            "fixture": "fixtures/e4-ot-errored.plan.json",
            "class": "synthetic_fault_injection",
            "genuine_opentofu_output": False,
            "fixture_sha256": e4_record["mutated_plan_sha256"],
            "generated_plan_sha256": None,
            "base_plan_sha256": e4_record["base_plan_sha256"],
            "mutation": e4_record["mutation"],
            "generation": None,
        }
    )
    entries.append(
        {
            "case_id": "U6",
            "fixture": "fixtures/inline-sg-update.plan.json",
            "class": "synthetic_skeleton",
            "genuine_opentofu_output": False,
            "fixture_sha256": None,
            "generated_plan_sha256": None,
            "base_plan_sha256": None,
            "mutation": None,
            "generation": None,
        }
    )
    document = {
        "schema": "mneme.inf-e1.opentofu.plan-provenance/v0",
        "status": "generated",
        "fixtures": entries,
    }
    args.out.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
