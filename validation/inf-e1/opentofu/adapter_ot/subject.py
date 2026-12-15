"""Subject binding derived from bytes, provenance and revision records."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from adapter_ot.phase0_reuse import phase0_primitives, phase0_revision


@dataclass(frozen=True)
class SubjectStatus:
    status: str
    problems: tuple[str, ...]
    evidence: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "problems": list(self.problems),
            "evidence": dict(self.evidence),
        }


def derive_subject_status(
    *,
    plan_binary_path: Path,
    plan_json_path: Path,
    execution: dict[str, Any],
    provenance: dict[str, Any],
    revision_record: Any,
    expected_revision: str | None,
    snapshot_root: Path | None = None,
    require_revision: bool = True,
) -> SubjectStatus:
    """Bind binary plan, plan JSON and OPA input; then verify the revision record.

    A hash mismatch is ``mismatch``; a missing or unverifiable revision is
    ``unverified``; only a complete match is ``verified``.
    """
    problems: list[str] = []
    evidence: dict[str, Any] = {}
    if not Path(plan_binary_path).is_file():
        problems.append("binary plan is missing")
        binary_hash = None
    else:
        binary_hash = phase0_primitives.sha256_file(Path(plan_binary_path))
    if not Path(plan_json_path).is_file():
        problems.append("plan JSON is missing")
        json_hash = None
    else:
        json_hash = phase0_primitives.sha256_file(Path(plan_json_path))
    evidence.update(
        {
            "plan_binary_sha256": binary_hash,
            "plan_json_sha256": json_hash,
            "opa_input_sha256": execution.get("input_sha256_before"),
            "provenance_fixture_sha256": provenance.get("fixture_sha256"),
            "provenance_class": provenance.get("class"),
        }
    )
    if binary_hash is None or json_hash is None:
        return SubjectStatus("mismatch", tuple(problems), evidence)
    if provenance.get("fixture_sha256") not in {binary_hash, json_hash}:
        problems.append("provenance fixture hash matches neither plan file nor plan JSON")
    if execution.get("input_sha256_before") != json_hash:
        problems.append("OPA input hash is not the plan JSON")
    if provenance.get("class") != "toolchain_generated_opentofu":
        problems.append("provenance class is not toolchain_generated_opentofu")
    if problems:
        return SubjectStatus("mismatch", tuple(problems), evidence)

    if not require_revision:
        evidence["revision"] = "not_required"
        return SubjectStatus("verified", (), evidence)
    if revision_record is None:
        return SubjectStatus("unverified", ("revision record is missing",), evidence)
    if snapshot_root is None:
        return SubjectStatus("unverified", ("execution snapshot root is missing",), evidence)
    verification = phase0_revision.verify_revision_record(
        revision_record,
        expected_revision=expected_revision,
        snapshot_root=Path(snapshot_root),
        require_read_only=False,
    )
    evidence["revision"] = verification.as_dict()
    if verification.verified:
        return SubjectStatus("verified", (), evidence)
    bad = verification.status in {"mismatch", "dirty", "snapshot_mismatch", "invalid"}
    return SubjectStatus(
        "mismatch" if bad else "unverified",
        tuple(verification.problems),
        evidence,
    )
