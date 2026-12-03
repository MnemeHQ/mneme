"""Create an OT2 implementation freeze manifest and external receipt (no execution)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from adapter_ot.phase0_reuse import phase0_primitives

EXCLUDED_DIRS = {"__pycache__", ".pytest_cache", "prepared", "output"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo"}


def collect_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if any(part in EXCLUDED_DIRS for part in path.parts):
            continue
        if path.suffix in EXCLUDED_SUFFIXES:
            continue
        files.append(path)
    return files


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--config-lock", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    args = parser.parse_args(argv)

    root = args.root.resolve()
    files = []
    for path in collect_files(root):
        files.append({
            "path": path.relative_to(root).as_posix(),
            "bytes": path.stat().st_size,
            "sha256": phase0_primitives.sha256_file(path),
        })
    manifest = {
        "schema": "mneme.inf-e1.opentofu.freeze-manifest/v0",
        "experiment_id": "OT2",
        "implementation_revision": args.revision,
        "config_lock_sha256": phase0_primitives.sha256_file(args.config_lock),
        "files": files,
        "circular_hashing_avoided": True,
    }
    phase0_primitives.write_json(args.manifest, manifest)
    receipt = {
        "schema": "mneme.inf-e1.opentofu.freeze-receipt/v0",
        "manifest_path": str(args.manifest.resolve()),
        "manifest_sha256": phase0_primitives.sha256_file(args.manifest),
        "manifest_canonical_sha256": phase0_primitives.sha256_json(manifest),
        "implementation_revision": args.revision,
    }
    phase0_primitives.write_json(args.receipt, receipt)
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
