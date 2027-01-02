"""Read-only report of legacy multi-word ``"no X"`` constraints (ADR-036 §2).

Lists the constraints covered by the interim exception ADR-035-IE-879 and,
given a repository, the files that would produce a blocking match once it
ends. It uses the same predicate, retrieval and matching as ``mneme check``;
it defines no rule semantics, grants no authority and writes nothing.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Iterator, Optional

from mneme.decision_retriever import DecisionRetriever, ScoredDecision
from mneme.context_builder import DEFAULT_MAX_DECISIONS
from mneme.enforcer import _top_nonzero, check_prompt
from mneme.interim_exceptions import (
    INTERIM_879_EXPIRES,
    INTERIM_879_ID,
    interim_879_active,
    is_multi_term_constraint,
    is_multi_term_no_constraint,
)
from mneme.schemas import Decision

LEGACY_REPORT_SCHEMA = "mneme.legacy_constraints/v1"
_FILES_SHOWN = 5

# Past-tense wording suggests a record of completed work, not a rule. This is
# a prompt to the decision owner, never a classification.
_HISTORY_RE = re.compile(
    r"\b(?:was|were|(?:has|have|had)\s+been|did\s+not|didn't)\b", re.IGNORECASE
)

ConstraintKey = tuple[str, str]


class RepositoryScanError(Exception):
    """The repository's files could not be listed."""


@dataclass(frozen=True)
class LegacyConstraint:
    decision_id: str
    constraint: str
    reads_as_history: bool

    @property
    def key(self) -> ConstraintKey:
        return (self.decision_id, self.constraint)


@dataclass
class RepositoryScan:
    """Files per constraint. ``skipped`` files were not evaluated."""

    evaluated: int = 0
    skipped: list[str] = field(default_factory=list)
    matches: dict[ConstraintKey, list[str]] = field(default_factory=dict)


def find_legacy_constraints(decisions: list[Decision]) -> list[LegacyConstraint]:
    """Every multi-word ``"no X"`` constraint, in decision order."""
    return [
        LegacyConstraint(d.id, c.strip(), bool(_HISTORY_RE.search(c)))
        for d in decisions
        for c in d.constraints
        if is_multi_term_no_constraint(c)
    ]


def _repository_texts(root: Path) -> Iterator[tuple[str, Optional[str]]]:
    """Yield each listed file with its text, or ``None`` when unreadable.

    The listing and size limit are the session-end check's own.
    """
    from mneme.integrations.claude_code.session_state import (
        MAX_FILE_BYTES,
        enumerate_repo_files,
    )

    files = enumerate_repo_files(root)
    if files is None:
        raise RepositoryScanError(
            f"{root} is not a git work tree, or git is unavailable"
        )
    for rel in files:
        path = root / rel
        try:
            if not path.is_file():
                continue
            oversized = path.stat().st_size > MAX_FILE_BYTES
            yield rel, None if oversized else path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            yield rel, None


def _covered_only(decisions: list[Decision]) -> dict[str, Decision]:
    """Decisions with covered constraints, stripped of every other rule."""
    covered = {}
    for d in decisions:
        constraints = [c for c in d.constraints if is_multi_term_no_constraint(c)]
        if constraints:
            covered[d.id] = replace(
                d, constraints=constraints, anti_patterns=[], rules=[]
            )
    return covered


def _covered_matches(
    text: str,
    scored: list[ScoredDecision],
    covered: dict[str, Decision],
    path: Path,
) -> set[ConstraintKey]:
    """Covered constraints that ``mneme check`` would match in ``text``."""
    relevant = [
        replace(s, decision=covered[s.decision.id])
        for s in _top_nonzero(scored, DEFAULT_MAX_DECISIONS)
        if s.decision.id in covered
    ]
    if not relevant:
        return set()
    return {
        (v.decision_id, v.rule)
        for v in check_prompt(text, relevant, input_path=path).violations
        if is_multi_term_constraint(v)
    }


def scan_repository(decisions: list[Decision], root: Path) -> RepositoryScan:
    """Check every file's current content against the covered constraints.

    The query uses the repository-relative path, as the session-end check
    does. The pre-write hook can send an absolute path (#902), so its
    retrieval, and therefore its matches, can differ.

    Multi-word rules apply only to the retrieved top decisions (ADR-017).
    Retrieval sees the full decisions; matching then sees only their covered
    constraints, because no other rule can produce a covered match.
    """
    if not root.is_dir():
        raise RepositoryScanError(f"repo root {root} does not exist")
    scan = RepositoryScan()
    covered = _covered_only(decisions)
    if not covered:
        return scan
    retriever = DecisionRetriever(decisions)
    for rel, text in _repository_texts(root):
        if text is None:
            scan.skipped.append(rel)
            continue
        scan.evaluated += 1
        for key in _covered_matches(text, retriever.retrieve(f"edit to {rel}"),
                                    covered, root / rel):
            scan.matches.setdefault(key, []).append(rel)
    return scan


def _matched_files(
    item: LegacyConstraint, scan: Optional[RepositoryScan]
) -> Optional[list[str]]:
    return None if scan is None else scan.matches.get(item.key, [])


def report_payload(
    found: list[LegacyConstraint], scan: Optional[RepositoryScan]
) -> dict:
    """The JSON report. ``None`` means "not scanned", never "no match"."""
    return {
        "schema": LEGACY_REPORT_SCHEMA,
        "interim_exception": {
            "id": INTERIM_879_ID,
            "active": interim_879_active(),
            "expires": INTERIM_879_EXPIRES.isoformat(),
        },
        "scan": None if scan is None else {
            "evaluated": scan.evaluated, "skipped": scan.skipped,
        },
        "constraints": [
            {
                "decision_id": item.decision_id,
                "constraint": item.constraint,
                "reads_as_history": item.reads_as_history,
                "matched_files": _matched_files(item, scan),
            }
            for item in found
        ],
    }


def _status_line() -> str:
    if interim_879_active():
        return (
            f"Advisory through {INTERIM_879_EXPIRES.isoformat()} (UTC) under "
            f"{INTERIM_879_ID}. After that they block in strict mode again."
        )
    return f"These constraints block in strict mode now ({INTERIM_879_ID} is off)."


def _item_lines(
    number: int, item: LegacyConstraint, scan: Optional[RepositoryScan]
) -> list[str]:
    lines = [f"[{number}] {item.decision_id}", f"    \"{item.constraint}\""]
    if item.reads_as_history:
        lines.append("    Reads like a historical note. Is it a rule?")
    files = _matched_files(item, scan)
    if files is not None:
        lines.append(f"    would block: {len(files)} file(s)")
        lines.extend(f"      {rel}" for rel in files[:_FILES_SHOWN])
        if len(files) > _FILES_SHOWN:
            lines.append(f"      (+{len(files) - _FILES_SHOWN} more; use --json)")
    return lines


def _scan_lines(scan: Optional[RepositoryScan]) -> list[str]:
    if scan is None:
        return ["Add --repo-root DIR to see which files they match."]
    return [
        f"Files evaluated: {scan.evaluated}. Not evaluated (binary, unreadable "
        f"or over the size limit): {len(scan.skipped)}.",
        "Counts use each file's whole current content. An edit is checked only "
        "on the lines it adds.",
    ]


def render_report(
    found: list[LegacyConstraint], scan: Optional[RepositoryScan]
) -> str:
    if not found:
        return "No multi-word \"no X\" constraints found."
    lines = [
        f"Legacy multi-word \"no X\" constraints: {len(found)}",
        "Each one matches a file that contains any single word of it.",
        _status_line(),
        "",
    ]
    for number, item in enumerate(found, start=1):
        lines.extend(_item_lines(number, item, scan))
    lines += [
        "",
        *_scan_lines(scan),
        "",
        "The decision owner chooses, for each one (ADR-036):",
        "  - replace it with an exact typed rule, which blocks;",
        "  - reword it as guidance or move it to the rationale, which never blocks;",
        "  - leave it unchanged.",
        "Nothing was changed.",
    ]
    return "\n".join(lines)
