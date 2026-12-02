"""Shared deterministic primitives for the INF-E1 Phase 0 evaluator.

Standard library only. These helpers define the canonical JSON and digest
conventions used by the harness, adapter, binding validator and matrix runner.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

DIGEST_RE = re.compile(r"^[0-9a-f]{64}$")


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(Path(path).read_bytes())


def sha256_json(value: Any) -> str:
    return sha256_bytes(canonical_json(value).encode("utf-8"))


def is_digest(value: Any) -> bool:
    """Return True only for a real-looking SHA-256 hex digest.

    A placeholder such as ``0`` repeated 64 times, ``x`` repeated 64 times or
    any non-lowercase value is rejected. This is used by the fail-closed
    execution verifier and by every integrity check.
    """
    if not isinstance(value, str) or not DIGEST_RE.fullmatch(value):
        return False
    return len(set(value)) > 1


def load_json(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path: Path, value: Any) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def policy_bundle_digest(policy_dir: Path) -> str:
    """SHA-256 over sorted relative paths and exact ``.rego`` source bytes."""
    digest = hashlib.sha256()
    paths = sorted(
        p for p in Path(policy_dir).rglob("*") if p.is_file() and p.suffix == ".rego"
    )
    for path in paths:
        rel = path.relative_to(policy_dir).as_posix()
        digest.update(rel.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()
