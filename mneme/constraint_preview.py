"""Read-only preview of an edited decision file (ADR-036 §2).

Runs the current and the proposed decisions over a repository with Mneme's
own retrieval and matching, and reports which files each rule starts or
stops matching. It defines no rule semantics, grants no authority and writes
nothing.

Retrieval reads decision wording, so an edit can also change which *other*
decisions are checked for a file. Those changes are reported separately.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Optional

from mneme.context_builder import DEFAULT_MAX_DECISIONS
from mneme.decision_retriever import DecisionRetriever, ScoredDecision
from mneme.enforcer import _top_nonzero, check_prompt
from mneme.legacy_constraints import repository_texts
from mneme.schemas import Decision

PREVIEW_SCHEMA = "mneme.constraint_preview/v1"
_FILES_SHOWN = 5
_NUMERIC = "FORBID_NUMERIC_ABOVE"

# (decision id, kind, rule text); the kinds are ``Violation.kind`` plus
# "guidance" for constraint text that never produces a match.
RuleKey = tuple[str, str, str]


@dataclass
class RuleChange:
    """One rule's result under the proposed file compared with the current."""

    key: RuleKey
    change: str  # "added", "removed", "edited" or "unedited"
    rule_type: Optional[str] = None
    newly_matched: list[str] = field(default_factory=list)
    no_longer_matched: list[str] = field(default_factory=list)

    @property
    def previewed(self) -> bool:
        """Numeric rules need a complete-source audit, not a text check."""
        return self.rule_type != _NUMERIC

    @property
    def is_side_effect(self) -> bool:
        return self.change == "unedited"


@dataclass
class Preview:
    rules: list[RuleChange]
    evaluated: int
    skipped: list[str]


def _constraint_kind(text: str) -> str:
    is_ban = text.strip().lower().split(maxsplit=1)[:1] == ["no"]
    return "constraint" if is_ban else "guidance"


def _rule_definitions(decision: Decision) -> dict[RuleKey, list]:
    """Every rule line of a decision, with what defines its behaviour."""
    definitions: dict[RuleKey, list] = {}
    for c in decision.constraints:
        definitions.setdefault((decision.id, _constraint_kind(c), c), []).append(None)
    for a in decision.anti_patterns:
        definitions.setdefault((decision.id, "anti_pattern", a), []).append(None)
    for r in decision.rules:
        definitions.setdefault((decision.id, "typed_rule", r.value), []).append(r)
    return definitions


def _all_definitions(decisions: list[Decision]) -> dict[RuleKey, list]:
    return {k: v for d in decisions for k, v in _rule_definitions(d).items()}


def _change_kind(before: Optional[list], after: Optional[list]) -> str:
    if before is None:
        return "added"
    if after is None:
        return "removed"
    return "unedited" if before == after else "edited"


class _Side:
    """One decision file's view of a repository file."""

    def __init__(self, decisions: list[Decision]) -> None:
        self.decisions = {d.id: d for d in decisions}
        self.definitions = {d.id: _rule_definitions(d) for d in decisions}
        self._retriever = DecisionRetriever(decisions)

    def gated_ids(self, rel: str) -> set[str]:
        """Decisions whose multi-word rules are checked for this file."""
        scored = self._retriever.retrieve(f"edit to {rel}")
        return {s.decision.id for s in _top_nonzero(scored, DEFAULT_MAX_DECISIONS)}

    def matches(self, ids: set[str], gated: set[str], text: str, path: Path) -> set[RuleKey]:
        """Real matches for ``ids``, each kept in its own retrieval tier."""
        scored = [
            ScoredDecision(decision=self.decisions[i], score=float(i in gated), matches={})
            for i in ids
            if i in self.decisions
        ]
        result = check_prompt(text, scored, top=DEFAULT_MAX_DECISIONS, input_path=path)
        return {(v.decision_id, v.kind, v.rule) for v in result.violations}


def _edited_ids(before: _Side, after: _Side) -> set[str]:
    return {
        i
        for i in before.definitions.keys() | after.definitions.keys()
        if before.definitions.get(i) != after.definitions.get(i)
    }


def _as_stored_at(decisions: list[Decision], like: list[Decision]) -> list[Decision]:
    """Treat proposed decisions as stored where the current ones are.

    The checker exempts a policy's own file from its typed rules, and the
    proposed file will replace the current one.
    """
    stored_at = next((d.memory_path for d in like), None)
    if stored_at is None:
        return decisions
    return [replace(d, memory_path=stored_at) for d in decisions]


def compare_decisions(
    current: list[Decision],
    proposed: list[Decision],
    root: Path,
    exclude: Optional[Path] = None,
) -> Preview:
    """Compare both decision sets on every file's whole current content.

    A decision whose rules and retrieval tier are the same on both sides
    gives the same result, so only the others are checked. ``exclude`` is the
    proposed file itself, when it sits inside the repository.
    """
    before, after = _Side(current), _Side(_as_stored_at(proposed, current))
    definitions = (_all_definitions(current), _all_definitions(proposed))
    changes = _declared_changes(*definitions)
    edited = _edited_ids(before, after)
    evaluated, skipped = 0, []
    for rel, text in repository_texts(root):
        path = root / rel
        if exclude is not None and path.resolve() == exclude.resolve():
            continue
        if text is None:
            skipped.append(rel)
            continue
        evaluated += 1
        gated = (before.gated_ids(rel), after.gated_ids(rel))
        ids = edited | (gated[0] ^ gated[1])
        old = before.matches(ids, gated[0], text, path)
        new = after.matches(ids, gated[1], text, path)
        for key in old ^ new:
            change = changes.setdefault(key, RuleChange(key, "unedited"))
            (change.newly_matched if key in new else change.no_longer_matched).append(rel)
    return Preview(list(changes.values()), evaluated, skipped)


def _declared_changes(
    before: dict[RuleKey, list], after: dict[RuleKey, list]
) -> dict[RuleKey, RuleChange]:
    """Every rule the owner added, removed or edited, in file order."""
    changes = {}
    for key in [*before, *(k for k in after if k not in before)]:
        kind = _change_kind(before.get(key), after.get(key))
        if kind != "unedited":
            rule = (after.get(key) or before[key])[0]
            changes[key] = RuleChange(key, kind, getattr(rule, "type", None))
    return changes


def _side_effects(preview: Preview) -> list[RuleChange]:
    return [r for r in preview.rules if r.is_side_effect]


def _declared(preview: Preview) -> list[RuleChange]:
    return [r for r in preview.rules if not r.is_side_effect]


def _identity(rule: RuleChange) -> dict:
    decision_id, kind, text = rule.key
    return {"decision_id": decision_id, "kind": kind, "rule": text}


def preview_payload(preview: Preview) -> dict:
    """The JSON preview. ``None`` files mean "not previewed", never "none"."""
    return {
        "schema": PREVIEW_SCHEMA,
        "scan": {"evaluated": preview.evaluated, "skipped": preview.skipped},
        "rules": [
            {
                **_identity(r),
                "rule_type": r.rule_type,
                "change": r.change,
                "previewed": r.previewed,
                "newly_matched": r.newly_matched if r.previewed else None,
                "no_longer_matched": r.no_longer_matched if r.previewed else None,
            }
            for r in _declared(preview)
        ],
        "side_effects": [
            {
                **_identity(r),
                "newly_matched": r.newly_matched,
                "no_longer_matched": r.no_longer_matched,
            }
            for r in _side_effects(preview)
        ],
    }


def _file_lines(label: str, files: list[str]) -> list[str]:
    if not files:
        return []
    lines = [f"    {label}: {len(files)} file(s)"]
    lines += [f"      {rel}" for rel in files[:_FILES_SHOWN]]
    if len(files) > _FILES_SHOWN:
        lines.append(f"      (+{len(files) - _FILES_SHOWN} more; use --json)")
    return lines


def _rule_lines(rule: RuleChange) -> list[str]:
    decision_id, kind, text = rule.key
    lines = [f"  {rule.change}: {decision_id} ({kind})", f"    \"{text}\""]
    if not rule.previewed:
        return lines + ["    Numeric rule: not previewed. Use mneme check --source-file."]
    if kind == "guidance":
        return lines + ["    Guidance: never blocks."]
    files = _file_lines("newly matches", rule.newly_matched) + _file_lines(
        "no longer matches", rule.no_longer_matched
    )
    return lines + (files or ["    No file changes result."])


def render_preview(preview: Preview) -> str:
    if not preview.rules:
        return "No rule changes, and no file changes result."
    lines = ["Rules you changed:"]
    for rule in _declared(preview):
        lines += _rule_lines(rule)
    side_effects = _side_effects(preview)
    if side_effects:
        lines += [
            "",
            f"WARNING: {len(side_effects)} rules you did not edit change result.",
            "Your wording changed which decisions are checked for these files.",
        ]
        for rule in side_effects:
            lines += _rule_lines(rule)
    lines += [
        "",
        f"Files evaluated: {preview.evaluated}. Not evaluated (binary, unreadable "
        f"or over the size limit): {len(preview.skipped)}.",
        "This compares each file's whole current content. An edit is checked only "
        "on the lines it adds.",
        "Nothing was changed.",
    ]
    return "\n".join(lines)
