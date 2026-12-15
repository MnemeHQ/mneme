"""Read-only reuse shim for the frozen INF-E1 Phase 0 implementation.

The Phase 0 tree is imported, never modified. Every imported file is pinned by
SHA-256 in ``experiment.lock.json`` and re-verified before an OT2 experiment
run. This module exists so the OpenTofu adapter reuses the canonical identity,
binding, revision, isolation, policy-validation and coverage functions instead
of reimplementing them.
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path
from typing import Any

OT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = OT_ROOT.parents[2]
PHASE0_ROOT = REPO_ROOT / "validation" / "inf-e1" / "phase0"

if str(PHASE0_ROOT) not in sys.path:
    sys.path.append(str(PHASE0_ROOT))

from adapter import adapter as phase0_adapter
from adapter import binding as phase0_binding
from adapter import integrity as phase0_integrity
from adapter import isolation as phase0_isolation
from adapter import primitives as phase0_primitives
from adapter import revision as phase0_revision

# Files whose bytes are relied on. Keep this list explicit; do not glob test or
# cache files.
PHASE0_REUSE_FILES = (
    "adapter/__init__.py",
    "adapter/adapter.py",
    "adapter/binding.py",
    "adapter/integrity.py",
    "adapter/isolation.py",
    "adapter/primitives.py",
    "adapter/revision.py",
    "harness/__init__.py",
    "harness/netprobe.py",
    "harness/run_opa.py",
    "policy/admin_ingress.rego",
    "policy/database_ingress.rego",
    "policy/inf_e1.rego",
    "policy/unrestricted_egress.rego",
    "policy/policy-manifest.json",
    "policy/capabilities.json",
    "fixtures/EXCLUSIONS.json",
    "fixture-memory/project_memory.json",
)


def phase0_file_manifest(root: Path | None = None) -> dict[str, str]:
    """Return relative path -> SHA-256 for every reused Phase 0 file."""
    base = PHASE0_ROOT if root is None else Path(root)
    manifest: dict[str, str] = {}
    for relative in PHASE0_REUSE_FILES:
        path = base / relative
        manifest[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
    return manifest


def phase0_manifest_sha256(root: Path | None = None) -> str:
    """Canonical digest of the reuse manifest (sorted path + exact bytes)."""
    manifest = phase0_file_manifest(root)
    digest = hashlib.sha256()
    for relative in sorted(manifest):
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(manifest[relative].encode("ascii"))
        digest.update(b"\0")
    return digest.hexdigest()


def verify_phase0_reuse(expected: dict[str, Any]) -> tuple[bool, tuple[str, ...]]:
    """Compare the live Phase 0 files with a pinned manifest.

    ``expected`` is the ``phase0_reuse`` block from the OT config lock:
    ``{"manifest_sha256": "...", "files": {"adapter/adapter.py": "..."}}``.
    """
    problems: list[str] = []
    if not isinstance(expected, dict):
        return False, ("phase0_reuse block is missing",)
    actual = phase0_file_manifest()
    pinned = expected.get("files")
    if not isinstance(pinned, dict) or not pinned:
        problems.append("phase0_reuse files manifest is missing")
    else:
        missing = set(pinned) - set(actual)
        extra = set(actual) - set(pinned)
        if missing:
            problems.append(f"phase0 reuse manifest names missing files: {sorted(missing)}")
        if extra:
            problems.append(f"phase0 reuse manifest omits files: {sorted(extra)}")
        for relative in sorted(set(pinned) & set(actual)):
            if pinned[relative] != actual[relative]:
                problems.append(f"phase0 file changed: {relative}")
    live_digest = phase0_manifest_sha256()
    if expected.get("manifest_sha256") != live_digest:
        problems.append("phase0 reuse manifest digest does not match the live tree")
    return not problems, tuple(problems)


__all__ = [
    "OT_ROOT",
    "PHASE0_REUSE_FILES",
    "PHASE0_ROOT",
    "REPO_ROOT",
    "phase0_adapter",
    "phase0_binding",
    "phase0_file_manifest",
    "phase0_integrity",
    "phase0_isolation",
    "phase0_manifest_sha256",
    "phase0_primitives",
    "phase0_revision",
    "verify_phase0_reuse",
]
