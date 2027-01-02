"""
cli.py — Command-line interface for Mneme.

Subcommands
-----------
  init              Scaffold an empty project_memory.json.
  setup             Initialize Mneme project state in setup mode (no
                    enforcement). See docs/plans/m1-3-audit-to-setup-activation.md.
  add_decision      Add a new Decision to a project_memory.json file. On
                    canonical memory it creates a first occurrence with
                    identity ["cli-add", id] (ADR-030 §4); an exact retry
                    is a no-op and it never edits an existing decision.
  list_decisions    Print every Decision in the memory file.
  test_query        Run a query through the retriever and show scores + injected.
  cursor generate   Generate a Cursor .mdc rules file from retrieved decisions.
  audit             Run the P1.2 Architecture Protection Audit.
  protect           M1.4 per-decision protection activation:
                    list | status | validate | activate.
                    See docs/protect-activation.md.
  decision-mcp      Serve the Decision Index MCP tools over local stdio
                    (D2B, ADR-027). Six non-authoritative tools only.
  decision-index    Canonical Decision Index commands: migrate (ADR-030
                    §12; preview by default, --apply writes).
  decision          Decision proposal inspection and human authority:
                    proposals | show | accept | reject (D2C2, ADR-027).
                    A thin adapter over the Core DecisionAuthorityService.

Usage::

    mneme init
    mneme list_decisions --memory examples/project_memory.json
    mneme add_decision --memory examples/project_memory.json \\
        --id mneme_042 --decision "Use JSON" --scope storage \\
        --constraint "no postgres"
    mneme test_query --memory examples/project_memory.json \\
        --query "should I add postgres?"
    mneme cursor generate --memory examples/project_memory.json \\
        --query "working on storage layer" --output .cursor/rules/mneme.mdc

All writes go directly to the JSON file. The Pipeline runtime is never
mutated — add_decision is a file operation only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

from mneme.adr_diagnostics import collect_adr_diagnostics
from mneme.adr_freshness import FreshnessIssue
from mneme.adr_import import (
    apply_import,
    compile_for_import,
    detect_collisions,
    detect_continuity_effects,
    format_preview,
)
from mneme.adr_schema import ADRParseError, ADRValidationError
from mneme.context_builder import DEFAULT_MAX_DECISIONS, format_decisions
from mneme.decision_governance import (
    GovernanceContext,
    governed_runtime_decisions,
    resolve_effective,
)
from mneme.decision_index_persistence import (
    DecisionIndexMigrationRefused,
    DecisionIndexMigrationRequired,
    DecisionIndexPersistenceError,
    LegacyDecisionsWriteRefused,
    MemoryMigrationPlan,
    apply_memory_migration,
    load_decision_index_from_memory_file,
    plan_memory_migration,
    refuse_legacy_decisions_write,
)
from mneme.decision_retriever import DecisionRetriever
from mneme.enforcer import (
    INPUT_KIND_COMPLETE_SOURCE,
    INPUT_KIND_PROPOSED_NEW,
    EnforcementResult,
    Severity,
    SourceSubject,
    check_prompt,
    generate_protection_report,
)
from mneme.interim_exceptions import (
    INTERIM_879_EXPIRES,
    INTERIM_879_ID,
    advisory_note,
    apply_interim_879,
)
from mneme.memory_store import MemoryStore

if TYPE_CHECKING:
    # Annotation-only. Subcommand-only modules are imported inside their
    # command functions so `mneme check` (run by mneme-hook on every write)
    # does not pay for them; see tests/test_cli_import_budget.py.
    from mneme.decision_proposal_store import JsonFileDecisionProposalStore
    from mneme.setup import SetupOutcome


def _utc_now() -> str:
    return datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _error_exit(message: str) -> int:
    """Report a pre-execution user-input error and return the usage exit code.

    Missing files and bad paths print ``ERROR: ...`` to stderr and exit 2
    with empty stdout, so machine consumers (``--json``, the Claude Code
    hook) see no verdict payload and fail open. Verdict exit codes 0/1/2
    are reserved for actual enforcement results.
    """
    print(f"ERROR: {message}", file=sys.stderr, flush=True)
    return 2


# ── Subcommand: init ─────────────────────────────────────────────────────────

DEFAULT_MEMORY_PATH = ".mneme/project_memory.json"


def _scaffold_memory() -> dict:
    """Return a valid, empty, neutral project_memory.json skeleton.

    No seeded decisions: every decision is enforceable, so sample content
    would create phantom rules. The empty arrays let MemoryStore.load()
    round-trip the file and let `mneme check` run cleanly (nothing to
    enforce). meta.name and meta.description are the only fields the loader
    requires; created_by is recorded for provenance.
    """
    from mneme.setup_state import scaffold_project_memory
    return scaffold_project_memory(created_by="mneme init")


def _cmd_init(args: argparse.Namespace) -> int:
    path = Path(args.path)
    if path.exists() and not args.force:
        print(
            f"ERROR: {path} already exists. Use --force to overwrite.",
            flush=True,
        )
        return 1

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(_scaffold_memory(), indent=2) + "\n", encoding="utf-8")

    print(f"Created {path}")
    print()
    print("Next steps:")
    print(f"  mneme add_decision --memory {path} \\")
    print('      --id my_001 --decision "..." --scope <area> --constraint "..."')
    print(f"  mneme check --memory {path} --input <file> --query <context>")
    return 0


# ── Subcommand: setup ────────────────────────────────────────────────────────

def _print_setup_summary(outcome: SetupOutcome) -> None:
    """Render the human-readable setup summary (ASCII, existing CLI style)."""
    from mneme.readiness import READINESS_LABELS, READINESS_ORDER
    print("Mneme setup")
    print()
    print("Repository")
    print(f"  OK {outcome.project_root.name} ({outcome.project_root})")
    print()
    print("Project memory")
    if outcome.created_memory:
        print(f"  Created {outcome.memory_path}")
    else:
        print(f"  Found {outcome.memory_path}")
    print()
    print("Architecture baseline")
    if outcome.baseline:
        repository = (
            outcome.baseline.get("repository")
            or outcome.baseline.get("repository_url")
            or "repository not identified"
        )
        print(f"  Connected: {outcome.baseline.get('project_name') or 'Audit project'} ({repository})")
        print(f"  Audit: {outcome.baseline.get('audit_id')}")
        print(f"  Commit: {outcome.baseline.get('commit_sha')}")
        print(
            f"  Mneme (audit): {outcome.baseline.get('mneme_version')}"
            f", schema {outcome.baseline.get('audit_schema')}"
        )
        completion = outcome.baseline.get("completion")
        if completion:
            print("  Setup recorded with the Audit service")
        else:
            print("  Setup recording pending (rerun `mneme setup` to retry)")
    elif outcome.audit_ref:
        print(f"  Audit reference recorded: {outcome.audit_ref}")
    else:
        print("  Not connected (no audit reference provided)")
    print()
    print("Integrations")
    if outcome.integrations:
        for item in outcome.integrations:
            surface = "native" if item.native else "rules export"
            print(f"  {item.label} detected ({item.evidence}, {surface})")
    else:
        print("  None detected")
    print()
    print("Protection readiness")
    for key in READINESS_ORDER:
        print(f"  {READINESS_LABELS[key]}: {outcome.readiness.get(key, 0)}")
    print()
    print("Enforcement")
    print("  Not enabled")
    print()
    print("Initial check")
    check_line = f"  OK ({outcome.decision_count} decisions)"
    if outcome.adr_diagnostics_present:
        check_line += (
            f" | ADR diagnostics: {outcome.adr_diagnostics} (warn-only)"
        )
    print(check_line)
    if outcome.warnings:
        print()
        for warning in outcome.warnings:
            print(f"WARN  {warning}")


def _cmd_setup(args: argparse.Namespace) -> int:
    from mneme.setup import SetupError, run_setup
    from mneme.setup_state import STATE_ACTIVE
    audit_ref = args.audit_ref if args.audit_ref is not None else ""
    if args.audit_ref is not None and not audit_ref.strip():
        return _error_exit("audit reference must not be empty")
    try:
        outcome = run_setup(
            memory=Path(args.memory) if args.memory else None,
            audit_ref=audit_ref.strip(),
        )
    except SetupError as exc:
        return _error_exit(str(exc))

    _print_setup_summary(outcome)
    print()
    if outcome.state == STATE_ACTIVE:
        print("Mneme remains in active mode (unchanged by setup).")
    elif outcome.rerun:
        print("Mneme is already in setup mode.")
    else:
        print("Mneme is installed in setup mode.")
    return 0


# ── Subcommand: list_decisions ───────────────────────────────────────────────

def _cmd_list(args: argparse.Namespace) -> int:
    memory_path = Path(args.memory)
    if not memory_path.exists():
        return _error_exit(f"memory file {memory_path} does not exist")
    store = MemoryStore(args.memory)
    store.load()
    decisions = store.decisions()
    if not decisions:
        print("(no decisions)")
        return 0
    for d in decisions:
        print(f"[{d.id}] {d.decision}")
        if d.scope:
            print(f"    scope: {', '.join(d.scope)}")
        if d.constraints:
            print(f"    constraints: {', '.join(d.constraints)}")
        if d.anti_patterns:
            print(f"    avoid: {', '.join(d.anti_patterns)}")
        if d.rules:
            for rule in d.rules:
                print(f"    rule: {rule.type} {rule.value}")
                if rule.include_paths is not None:
                    print(f"      applies to: {', '.join(rule.include_paths)}")
                if rule.exclude_paths:
                    print(f"      except: {', '.join(rule.exclude_paths)}")
    return 0


# ── Subcommand: add_decision ─────────────────────────────────────────────────

def _cmd_add(args: argparse.Namespace) -> int:
    from mneme.decision_add import AddDecisionError, add_canonical_decision
    path = Path(args.memory)
    if not path.exists():
        return _error_exit(f"memory file {path} does not exist")
    source_bytes = path.read_bytes()
    data = json.loads(source_bytes.decode("utf-8"))
    if isinstance(data, dict) and "decision_index" in data:
        try:
            created = add_canonical_decision(
                path,
                data,
                source_bytes,
                decision_id=args.id,
                statement=args.decision,
                rationale=args.rationale or "",
                scope=list(args.scope or []),
                constraints=list(args.constraint or []),
                anti_patterns=list(args.anti_pattern or []),
                now=_utc_now(),
            )
        except AddDecisionError as exc:
            return _error_exit(str(exc))
        if not created:
            print(
                f"Decision [{args.id}] already exists with identical content; "
                "nothing was written"
            )
            return 0
        print(f"Added decision [{args.id}]")
        return 0

    # Section-less memory keeps the legacy write until D1E5 (ADR-030 §1).
    try:
        refuse_legacy_decisions_write(data, operation="mneme add_decision")
    except LegacyDecisionsWriteRefused as exc:
        return _error_exit(str(exc))
    data.setdefault("decisions", [])

    now = _utc_now()
    new_entry = {
        "id": args.id,
        "decision": args.decision,
        "rationale": args.rationale or "",
        "scope": list(args.scope or []),
        "constraints": list(args.constraint or []),
        "anti_patterns": list(args.anti_pattern or []),
        "created_at": now,
        "updated_at": now,
    }
    if any(d.get("id") == args.id for d in data["decisions"]):
        print(f"ERROR: decision id '{args.id}' already exists", flush=True)
        return 2

    data["decisions"].append(new_entry)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(f"Added decision [{args.id}]")
    return 0


# ── Subcommand: test_query ───────────────────────────────────────────────────

def _cmd_test(args: argparse.Namespace) -> int:
    memory_path = Path(args.memory)
    if not memory_path.exists():
        return _error_exit(f"memory file {memory_path} does not exist")
    store = MemoryStore(args.memory)
    store.load()
    retriever = DecisionRetriever(store.decisions())
    scored = retriever.retrieve(args.query)

    print(f"Query: {args.query}")
    print()
    print("All decisions (ranked by score):")
    for s in scored:
        matched_fields = [f for f, n in s.matches.items() if n > 0]
        reason = ", ".join(matched_fields) if matched_fields else "(no match)"
        print(f"  [{s.decision.id}] score={s.score:.2f} matched={reason}")

    print()
    print(f"Injected (top {args.top}):")
    print(format_decisions(scored, max_items=args.top) or "(none)")
    return 0


# ── Subcommand: check ────────────────────────────────────────────────────────

_EXIT_CODES_BY_MODE: dict[str, dict[Severity, int]] = {
    "strict": {Severity.PASS: 0, Severity.WARN: 1, Severity.FAIL: 2},
    "warn":   {Severity.PASS: 0, Severity.WARN: 0, Severity.FAIL: 0},
}


CHECK_JSON_SCHEMA = "mneme.check/v1"


def _check_payload(
    result: EnforcementResult,
    freshness: list[FreshnessIssue],
    mode: str,
    advisories: list | None = None,
) -> dict:
    """Build the ``--json`` verdict payload.

    Consumers (notably the Claude Code hook) must be able to tell a policy
    verdict apart from a crash. Exit codes cannot carry that distinction --
    strict mode returns 1 for a WARN verdict and Python also returns 1 for an
    uncaught exception -- so the verdict is stated explicitly here, behind a
    versioned ``schema`` key. Anything a consumer cannot parse should be
    treated as "no verdict" and failed open.

    ADR-034 additions are strictly additive and appear only when a numeric
    rule or a ``--source-file`` audit is involved: the per-rule matcher
    record on each applied ``FORBID_NUMERIC_ABOVE`` trace, the numeric
    violation details, and a top-level ``subject`` record. Payloads with no
    numeric rule stay byte-identical.

    Interim exception ADR-035-IE-879 adds an optional top-level
    ``advisories`` list, present only when a match was downgraded. Payloads
    without one stay byte-identical.
    """
    payload: dict = {
        "schema": CHECK_JSON_SCHEMA,
        "verdict": result.verdict.value,
        "mode": mode,
        "evaluation_complete": result.evaluation_complete,
        "applicability": [
            _applicability_record(item) for item in result.applicability
        ],
        "violations": [_violation_record(v) for v in result.violations],
        "freshness": [
            {"code": i.code, "adr_id": i.adr_id, "message": i.message,
             "path": str(i.path) if i.path else None}
            for i in freshness
        ],
    }
    if advisories:
        payload["advisories"] = [_advisory_record(v) for v in advisories]
    subject = result.subject
    if subject is not None and (
        subject.input_kind == INPUT_KIND_COMPLETE_SOURCE
        or result.has_numeric_rules
    ):
        payload["subject"] = _subject_record(subject)
    return payload


def _applicability_record(item) -> dict:
    record = {
        "decision_id": item.decision_id,
        "rule_type": item.rule_type,
        "rule_value": item.rule_value,
        "rule_index": item.rule_index,
        "path_scoped": item.path_scoped,
        "input_path": item.input_path,
        "outcome": item.outcome.value,
        "selector": item.selector,
        "reason": item.reason,
        "rule_id": item.rule_id,
        "decision_version_id": item.decision_version_id,
    }
    if item.matcher_status is not None:
        record.update({
            "matcher_status": item.matcher_status,
            "matcher_outcome": item.matcher_outcome,
            "primary_reason": item.primary_reason,
            "unknown_sources": [u.as_dict() for u in item.unknown_sources],
            "subject_sha256": item.subject_sha256,
        })
    return record


def _violation_record(v) -> dict:
    record = {
        "decision_id": v.decision_id,
        "decision_text": v.decision_text,
        "severity": v.severity.value,
        "rule": v.rule,
        "trigger": v.trigger,
        "kind": v.kind,
        "rule_type": v.rule_type,
        "input_path": v.input_path,
        "selector": v.selector,
        "rule_id": v.rule_id,
        "decision_version_id": v.decision_version_id,
    }
    if v.details is not None:
        record["numeric"] = v.details
    return record


def _advisory_record(v) -> dict:
    """A downgraded match: the violation record plus the exception binding.

    ``severity`` keeps the original ``WARN`` so the record states what the
    enforcer reported; ``downgraded_from_blocking`` states what changed.
    """
    record = _violation_record(v)
    record.update({
        "interim_exception": INTERIM_879_ID,
        "interim_exception_expires": INTERIM_879_EXPIRES.isoformat(),
        "downgraded_from_blocking": True,
    })
    return record


def _print_advisories(advisories: list) -> None:
    for v in advisories:
        print(
            f"ADVISORY [{v.decision_id}] {v.kind} \"{v.rule}\" -- trigger: {v.trigger}"
        )
        print(f"      {v.decision_text}")
        print(f"      {advisory_note(v)}")
    print()


def _result_line(verdict: str, advisories: list) -> str:
    if not advisories:
        return f"Result: {verdict}"
    return (
        f"Result: {verdict} ({len(advisories)} advisory match(es) under "
        f"interim exception {INTERIM_879_ID}; not blocking)"
    )


def _subject_record(subject: SourceSubject) -> dict:
    from mneme import __version__
    from mneme.numeric_rule import runtime_label

    if subject.input_kind == INPUT_KIND_PROPOSED_NEW:
        # ADR-034 §7a / G2-1 charter §3.5: additive keys, this kind only.
        return {
            "input_kind": subject.input_kind,
            "subject_sha256": subject.sha256,
            "source_path": None,
            "target_path": subject.target_path,
            "memory_path": subject.memory_path,
            "governed_path": subject.governed_path,
            "absence_verified": True,
            "surface": "mneme check",
            "surface_version": __version__,
            "runtime": runtime_label(),
        }
    record = {
        "input_kind": subject.input_kind,
        "subject_sha256": subject.sha256,
        "source_path": subject.source_path,
        "memory_path": subject.memory_path,
        "governed_path": subject.governed_path,
        "surface": "mneme check",
        "surface_version": __version__,
        "runtime": runtime_label(),
    }
    if subject.input_kind != INPUT_KIND_COMPLETE_SOURCE:
        # F-1: consumers verify that an unverified input without a target
        # path carries a non-source matcher record on every numeric rule.
        record["target_path_declared"] = subject.target_path_declared
    return record


def _collect_adr_diagnostics(
    memory_path: str | Path,
    adr_dir: str | Path,
) -> list[FreshnessIssue]:
    """Collect ADR freshness issues and lifecycle findings (warn-only)."""
    return collect_adr_diagnostics(memory_path=memory_path, adr_dir=adr_dir)


def _print_applicability_preview(store: MemoryStore, labels: list[str]) -> None:
    """Report DG1F-C1a applicability without changing enforcement inputs.

    Labels are unauthenticated caller assertions. Use only the validated
    canonical index retained by MemoryStore.load (the exact snapshot projected
    into runtime Decisions); never perform a second file read. An invalid
    preview, including unresolved governance-integrity findings, is isolated
    from the ordinary check result and its exit code.
    """
    try:
        index = store.canonical_index
        if index is None:
            raise ValueError("no canonical decision_index section")
        resolution = resolve_effective(index, GovernanceContext(labels=tuple(labels)))
        if resolution.findings:
            raise ValueError("governance integrity findings prevent complete preview")
        lines = [
            "NON-AUTHORITATIVE applicability preview (caller-asserted labels; "
            "no effect on enforcement)",
            "  labels: " + json.dumps(list(resolution.context.labels), ensure_ascii=True),
        ]
        for decision in resolution.decisions:
            reason = decision.cause or "effective"
            lines.append(
                f"  [{decision.decision_id}] {decision.status} "
                f"(cause={reason}; version={decision.decision_version_id})"
            )
    except Exception:
        print(
            "NON-AUTHORITATIVE applicability preview: PREVIEW UNAVAILABLE",
            file=sys.stderr,
            flush=True,
        )
        return
    print("\n".join(lines), file=sys.stderr, flush=True)


class _SourceFileError(ValueError):
    """A ``--source-file`` request cannot be safely read or bound."""


def _read_source_file(source_file: str, memory: str) -> tuple[str, SourceSubject]:
    """Resolve, validate and snapshot one complete source file (charter §3).

    The only root is the ADR-020 policy root of the memory actually loaded.
    The file is read once; its exact bytes are hashed and are the snapshot
    the matcher evaluates. Nothing is imported or executed.
    """
    import hashlib
    import os
    import stat

    from mneme.path_selectors import normalize_input_path, policy_root

    requested = Path(source_file)
    if requested.is_symlink():
        raise _SourceFileError(f"source file {source_file} is a symlink")
    try:
        resolved = requested.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise _SourceFileError(
            f"source file {source_file} does not exist or cannot be resolved"
        ) from exc
    lexical = Path(os.path.abspath(requested))
    if os.path.normcase(str(lexical)) != os.path.normcase(str(resolved)):
        raise _SourceFileError(
            f"source file {source_file} resolves through a link"
        )
    try:
        mode = resolved.stat().st_mode
    except OSError as exc:
        raise _SourceFileError(f"source file {source_file} cannot be read") from exc
    if not stat.S_ISREG(mode):
        raise _SourceFileError(f"source file {source_file} is not a regular file")
    if resolved.suffix != ".py":
        raise _SourceFileError(
            f"source file {source_file} is not a Python (.py) source file"
        )
    root = policy_root(memory)
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise _SourceFileError(
            f"source file {source_file} is outside the policy root {root}"
        ) from exc
    try:
        governed = normalize_input_path(resolved, memory)
    except ValueError as exc:
        raise _SourceFileError(str(exc)) from exc
    try:
        data = resolved.read_bytes()
    except OSError as exc:
        raise _SourceFileError(f"source file {source_file} cannot be read") from exc
    try:
        text = data.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise _SourceFileError(
            f"source file {source_file} is not valid UTF-8"
        ) from exc
    return text, SourceSubject(
        input_kind=INPUT_KIND_COMPLETE_SOURCE,
        sha256=hashlib.sha256(data).hexdigest(),
        source=data,
        source_path=str(resolved),
        memory_path=str(Path(memory).resolve()),
        governed_path=governed,
    )


def _proposed_new_target(target_path: str, memory: str) -> tuple[str, str] | None:
    """Establish ADR-034 §6a preconditions 1-4 for ``--proposed-new-file``.

    Returns ``(resolved_target, governed_path)``, or ``None`` when any
    precondition fails; the caller then evaluates exactly as ``--input``
    would (G2-1 charter §3.3). Only the checker's own probe counts: whatever
    the caller observed about the target is never trusted (G2-O3).
    """
    import os
    import stat

    from mneme.path_selectors import normalize_input_path, policy_root

    # Lexical form keeps ``..`` components, so they can never pass the
    # link-component comparison below.
    lexical = Path(target_path).absolute()
    # 1. Verified absence: only "not found" is absence.
    try:
        os.lstat(lexical)
    except FileNotFoundError:
        pass
    except (OSError, ValueError):
        return None
    else:
        return None
    # 2. The parent directory resolves strictly, through no link.
    try:
        parent = lexical.parent.resolve(strict=True)
        parent_mode = os.stat(parent).st_mode
    except (OSError, RuntimeError, ValueError):
        return None
    if not stat.S_ISDIR(parent_mode) or (
        os.path.normcase(str(lexical.parent)) != os.path.normcase(str(parent))
    ):
        return None
    resolved = parent / lexical.name
    # 3. Inside the policy root of the memory actually loaded.
    try:
        resolved.relative_to(policy_root(memory))
        governed = normalize_input_path(resolved, memory)
    except ValueError:
        return None
    # 4. Python file kind, from the target path alone.
    if resolved.suffix != ".py":
        return None
    return str(resolved), governed


def _legacy_text(data: bytes) -> str:
    """Decode exactly as ``Path.read_text(encoding="utf-8")`` would."""
    import io

    return io.TextIOWrapper(io.BytesIO(data), encoding="utf-8").read()


def _cmd_check(args: argparse.Namespace) -> int:
    source_file = getattr(args, "source_file", None)
    proposed_file = getattr(args, "proposed_new_file", None)
    if source_file is not None and args.target_path is not None:
        return _error_exit("--source-file cannot be combined with --target-path")
    if proposed_file is not None and args.target_path is None:
        return _error_exit("--proposed-new-file requires --target-path")
    memory_path = Path(args.memory)
    if source_file is None:
        input_path = Path(args.input if proposed_file is None else proposed_file)
        if not input_path.exists():
            return _error_exit(f"input file {input_path} does not exist")
    if not memory_path.exists():
        return _error_exit(f"memory file {memory_path} does not exist")

    subject: SourceSubject | None = None
    proposed: SourceSubject | None = None
    if source_file is not None:
        try:
            input_text, subject = _read_source_file(source_file, args.memory)
        except _SourceFileError as exc:
            return _error_exit(str(exc))
        target_path = subject.source_path
    elif proposed_file is not None:
        # G2-1 charter §3.5: one byte read; both decodings derive from it.
        import hashlib

        try:
            data = input_path.read_bytes()
        except OSError:
            return _error_exit(f"input file {input_path} cannot be read")
        try:
            proposed_text = data.decode("utf-8", errors="strict")
        except UnicodeDecodeError:
            # Precondition 5 (G2C-O6): never a legacy fallback or PASS.
            return _error_exit(f"input file {input_path} is not valid UTF-8")
        input_text = _legacy_text(data)
        target_path = args.target_path
        established = _proposed_new_target(args.target_path, args.memory)
        if established is not None:
            resolved_target, governed = established
            proposed = SourceSubject(
                input_kind=INPUT_KIND_PROPOSED_NEW,
                sha256=hashlib.sha256(data).hexdigest(),
                source=data,
                memory_path=str(Path(args.memory).resolve()),
                governed_path=governed,
                target_path=resolved_target,
            )
    else:
        input_text = input_path.read_text(encoding="utf-8")
        target_path = args.target_path or args.input

    store = MemoryStore(args.memory)
    store.load()
    retriever = DecisionRetriever(store.decisions())
    scored = retriever.retrieve(args.query)

    result: EnforcementResult | None = None
    if proposed is not None:
        result = check_prompt(
            proposed_text,
            scored,
            top=args.top,
            input_path=proposed.target_path,
            subject=proposed,
        )
        # ADR-034 §6a target binding, owned by this input kind.
        mismatched = [
            item for item in result.applicability
            if item.input_path is not None
            and item.input_path != proposed.governed_path
        ]
        if mismatched:
            return _error_exit(
                "proposed new file applicability path does not match the "
                f"governed path {proposed.governed_path!r}"
            )
        if not any(
            item.rule_type == "FORBID_NUMERIC_ABOVE"
            and item.outcome.value == "APPLIED"
            for item in result.applicability
        ):
            # No numeric rule applied: exactly the legacy --input result.
            result = None

    if result is None:
        if subject is None and any(
            rule.type == "FORBID_NUMERIC_ABOVE"
            for decision in store.decisions()
            for rule in decision.rules
        ):
            # Bind what was actually checked. Never complete source: the
            # numeric rule stays MATCHER_UNEVALUATED / INCOMPLETE_SOURCE_INPUT.
            subject = SourceSubject.unverified(
                input_text.encode("utf-8"),
                target_path_declared=args.target_path is not None,
            )

        result = check_prompt(
            input_text,
            scored,
            top=args.top,
            input_path=target_path,
            subject=subject,
        )

    if source_file is not None:
        # The selector evaluator must have used exactly the governed path
        # that was hashed; any mismatch is operational, never a verdict.
        mismatched = [
            item for item in result.applicability
            if item.input_path is not None
            and item.input_path != subject.governed_path
        ]
        if mismatched:
            return _error_exit(
                "source file applicability path does not match the governed "
                f"path {subject.governed_path!r}"
            )

    # ADR-035-IE-879: post-processing only, after the final check_prompt
    # call. Covered multi-term "no X" WARNs become advisories; every other
    # violation, the applicability trace and completeness are unchanged.
    result, advisories = apply_interim_879(result)

    # DG1F-C1a: informational stderr-only side channel; never feed this
    # resolution to DecisionRetriever, check_prompt, stdout or JSON.
    preview_labels = getattr(args, "applicability_preview", None)
    if preview_labels is not None:
        try:
            _print_applicability_preview(store, preview_labels)
        except Exception:
            # Even a broken diagnostic output stream must not change the
            # enforcement result: this channel is strictly best effort.
            try:
                print(
                    "NON-AUTHORITATIVE applicability preview: PREVIEW UNAVAILABLE",
                    file=sys.stderr,
                    flush=True,
                )
            except Exception:
                pass

    if getattr(args, "json", False):
        # Machine-readable mode: the payload must be the only thing on stdout,
        # so the human-readable violation and freshness blocks are suppressed.
        diagnostics = _collect_adr_diagnostics(memory_path=args.memory, adr_dir=args.adr_dir)
        print(json.dumps(_check_payload(result, diagnostics, args.mode, advisories)))
        if not result.evaluation_complete:
            return 2
        return _EXIT_CODES_BY_MODE[args.mode][result.verdict]

    if result.violations:
        for v in result.violations:
            kind = v.rule_type or v.kind
            if v.details is not None:
                # ADR-034 P1 gate 6: render the contract in human terms.
                details = v.details
                print(
                    f"{v.severity.value:4}  [{v.decision_id}] {kind}: "
                    f"{details['contract']}"
                )
                print(
                    f"      line {details['source_line']} "
                    f"({details['source_kind']}): runtime value "
                    f"{details['value']} (exactly {details['value_exact']}) "
                    f"> max {details['max']} {details['unit']}"
                )
                print(f"      {details['comparison']}")
            else:
                print(
                    f"{v.severity.value:4}  [{v.decision_id}] "
                    f"{kind} \"{v.rule}\" -- trigger: {v.trigger}"
                )
            print(f"      {v.decision_text}")
            if v.input_path:
                selector = f" via {v.selector}" if v.selector else ""
                print(f"      path: {v.input_path}{selector}")
        print()

    if advisories:
        _print_advisories(advisories)

    matcher_traces = [
        item for item in result.applicability if item.matcher_status is not None
    ]
    if matcher_traces:
        for item in matcher_traces:
            reason = f" {item.primary_reason}" if item.primary_reason else ""
            print(
                f"MATCH {item.matcher_status:19} [{item.decision_id}] "
                f"{item.rule_type} -> {item.matcher_outcome}{reason}"
            )
            for unknown in item.unknown_sources:
                line = unknown.line if unknown.line is not None else "-"
                print(
                    f"      unknown {unknown.kind} source (line {line}): "
                    f"{unknown.reason}"
                )
        print()

    scoped_traces = [item for item in result.applicability if item.path_scoped]
    if scoped_traces:
        for item in scoped_traces:
            if item.outcome.value == "UNKNOWN":
                value = (
                    "(numeric contract)"
                    if item.rule_type == "FORBID_NUMERIC_ABOVE"
                    else repr(item.rule_value)
                )
                print(
                    f"ERROR PATH_APPLICABILITY_UNKNOWN [{item.decision_id}] "
                    f"{item.rule_type} {value} -- {item.reason}"
                )
                continue
            path = item.input_path or "(unknown)"
            selector = f" via {item.selector}" if item.selector else ""
            print(
                f"PATH  {item.outcome.value:8} [{item.decision_id}] "
                f"{path}{selector} -- {item.reason}"
            )
        print()

    # ADR freshness and lifecycle diagnostics are warn-only: they print to
    # stdout but never influence the exit code. Skipped silently when adr_dir
    # is absent so existing CLI output is unchanged for projects that do not
    # use ADRs.
    diagnostics = _collect_adr_diagnostics(memory_path=args.memory, adr_dir=args.adr_dir)
    if diagnostics:
        for issue in diagnostics:
            _print_freshness_issue(issue)
        print()

    if not result.evaluation_complete:
        if result.has_numeric_rules and result.verdict == Severity.FAIL:
            # M-a: a proved violation stays visible next to incompleteness.
            print(_result_line("FAIL (evaluation incomplete)", advisories))
            return 2
        print(_result_line("INCOMPLETE", advisories))
        return 2
    print(_result_line(result.verdict.value, advisories))
    return _EXIT_CODES_BY_MODE[args.mode][result.verdict]


def _print_freshness_issue(issue: FreshnessIssue) -> None:
    """Render one freshness diagnostic with a distinct ``ADR_*`` token.

    Format is intentionally different from enforcement violations so
    operators can grep ``mneme check`` output without ambiguity.
    """
    print(f"WARN  {issue.code:15}  [{issue.adr_id}] {issue.message}")
    if issue.path:
        print(f"      source: {issue.path}")


# ── Subcommand: audit (P1.2 Architecture Protection Audit) ───────────────────

def _audit_payload(report) -> dict:
    """Build the machine-readable mneme.audit/v1 report payload."""
    return {
        "schema": report.schema,
        "memory": report.memory_path,
        "summary": {
            "total_decisions": report.total_decisions,
            "protection_relevant": report.protection_relevant,
            "protected": report.protected,
            "mneme_ready": report.mneme_ready,
            "requires_modelling": report.requires_modelling,
            "guidance": report.guidance,
            "current_protection_pct": report.current_protection_pct,
            "identified_mneme_potential_pct": report.identified_mneme_potential_pct,
            "protection_gap_pct": report.protection_gap_pct,
        },
        "decisions": [
            {
                "id": d.id,
                "decision": d.decision,
                "status": d.status,
                "intent": d.intent,
                "protection_tier": d.protection_tier,
                "mneme_guardrail": d.mneme_guardrail,
                "evidence_confidence": d.evidence_confidence,
                "evidence_sources": list(d.evidence_sources),
            }
            for d in report.decisions
        ],
    }


def _cmd_audit(args: argparse.Namespace) -> int:
    """Run the P1.2 Architecture Protection Audit over a memory file.

    Exit codes:
        0 = report generated, no open warnings
        1 = candidate (unverified) enforcement evidence found — a CI file
            mentions a forbidden token without failing the build
        2 = usage error (missing memory file or repo root)
    """
    memory_path = Path(args.memory)
    if not memory_path.exists():
        return _error_exit(f"memory file {memory_path} does not exist")
    repo_root = Path(args.repo_root) if args.repo_root else None
    if repo_root is not None and not repo_root.exists():
        return _error_exit(f"repo root {repo_root} does not exist")
    # TODO(trust-boundary, ADR-024/025): before any trusted producer accepts
    # CI-claimed test evidence as "verified", the GitHub inputs (owner, repo,
    # base_url) must be explicitly pinned — owner/repo to the audited
    # repository and base_url to trusted hosts — so evidence cannot be
    # ingested from an attacker-chosen endpoint. Not implemented here; the
    # public paths never produce "verified" test evidence.

    store = MemoryStore(args.memory)
    store.load()
    # DG1F-C3a: the governed set comes from the resolver result (canonical
    # memory) or the C2 path (section-less memory).
    report = generate_protection_report(
        governed_runtime_decisions(store), repo_root=repo_root
    )

    if args.json:
        out = Path(args.json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            json.dumps(_audit_payload(report), indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"Audit report written: {out}")
    else:
        s = report
        print("Architecture Protection Audit")
        print("=" * 60)
        print(f"Decisions discovered:         {s.total_decisions}")
        print(f"Protection-relevant:          {s.protection_relevant}")
        print()
        # ADR-026: Identified Mneme Potential is numerically identical to
        # the Protection Gap and is NOT an independent second metric, so
        # the human-facing output presents Current Protection and
        # Protection Gap only. identified_mneme_potential_pct remains in
        # the JSON payload (mneme.audit/v1) for compatibility.
        print(f"Current Protection:           {s.current_protection_pct}%")
        print(f"Protection Gap:               {s.protection_gap_pct}%")
        print()
        print(f"Protected today:              {s.protected}")
        print(f"Mneme-ready:                  {s.mneme_ready}")
        print(f"Requires modelling:           {s.requires_modelling}")
        print(f"Guidance-only:                {s.guidance}")
        print()
        print("Per-decision breakdown:")
        for d in s.decisions:
            print(f"  [{d.protection_tier}] {d.id}: {d.decision}")
            if d.mneme_guardrail:
                print(f"      guardrail: {d.mneme_guardrail}")
            for src in d.evidence_sources:
                print(f"      evidence: {src}")
        print()

    if any(d.evidence_confidence == "candidate" for d in report.decisions):
        print(
            "WARN: candidate enforcement evidence found; "
            "the CI mention does not fail the build"
        )
        return 1
    return 0


# ── Subcommand: protect (M1.4 per-decision protection activation) ────────────

def _require_memory(
    memory: str,
    stored_at: str | None = None,
) -> tuple[Path, list] | None:
    """Load and validate project memory for a protect subcommand.

    Returns ``(memory_path, decisions)`` or ``None`` after printing the
    usage-style error. Callers MUST test the tuple for ``None`` before
    unpacking it::

        loaded = _require_memory(args.memory)
        if loaded is None:
            return 2
        memory_path, decisions = loaded
    """
    from mneme.protection import ProtectionError, load_decisions
    memory_path = Path(memory)
    if not memory_path.exists():
        _error_exit(f"memory file {memory_path} does not exist")
        return None
    try:
        decisions = load_decisions(memory_path, stored_at)
    except ProtectionError as exc:
        _error_exit(str(exc))
        return None
    return memory_path, decisions


def _require_governed_memory(
    memory: str,
) -> tuple[Path, list] | None:
    """``protect list`` loader (DG1F-C3a): like ``_require_memory``, but
    returns the resolver-governed decisions. ``_require_memory`` and
    ``protection.load_decisions`` stay unchanged for status/validate/activate.
    """
    from mneme.protection import ProtectionError, load_governed_decisions
    memory_path = Path(memory)
    if not memory_path.exists():
        _error_exit(f"memory file {memory_path} does not exist")
        return None
    try:
        decisions = load_governed_decisions(memory_path)
    except ProtectionError as exc:
        _error_exit(str(exc))
        return None
    return memory_path, decisions


def _cmd_protect_list(args: argparse.Namespace) -> int:
    from mneme.protection import ENFORCEMENT_BEHAVIOR, find_candidates
    loaded = _require_governed_memory(args.memory)
    if loaded is None:
        return 2
    memory_path, decisions = loaded
    repo_root = Path(args.repo_root) if args.repo_root else None
    if repo_root is not None and not repo_root.exists():
        return _error_exit(f"repo root {repo_root} does not exist")
    discovered = find_candidates(decisions, repo_root=repo_root)
    report = discovered.report

    print("Protection activation candidates")
    print("=" * 60)
    print(
        f"Protected: {report.protected}  Mneme-ready: {report.mneme_ready}  "
        f"Requires modelling: {report.requires_modelling}  "
        f"Guidance: {report.guidance}"
    )
    print(f"Candidates: {len(discovered.candidates)}")
    print()
    if not discovered.candidates:
        print("(no activation candidates)")
        return 0
    for i, candidate in enumerate(discovered.candidates, start=1):
        print(f"[{i}] {candidate.decision_id}: {candidate.decision_text}")
        if candidate.source_path:
            print(f"    source: {candidate.source_path}")
        print(f"    guardrail: {candidate.guardrail}")
        print(
            f"    rule to install: {candidate.proposal.type} "
            f"\"{candidate.proposal.value}\""
        )
        scope = (
            "global applicability (canonical policy sources exempt)"
            if candidate.proposal.include_paths is None
            else ", ".join(candidate.proposal.include_paths)
        )
        print(f"    applies to: {scope}")
        print(f"    enforcement: {ENFORCEMENT_BEHAVIOR}")
    print()
    print(
        "Validate before activating:  mneme protect validate <decision-id>"
    )
    print(
        "Activate (explicit):         mneme protect activate <decision-id>"
    )
    return 0


def _existing_report(file: str | None) -> int | None:
    """Refuse a ``--json`` path that exists: it could be a decision file."""
    if file and Path(file).exists():
        return _error_exit(f"--json file {file} already exists; choose a new file")
    return None


def _write_json_report(file: str, payload: dict) -> None:
    out = Path(file)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8") as f:
        f.write(json.dumps(payload, indent=2) + "\n")


def _cmd_protect_legacy(args: argparse.Namespace) -> int:
    from mneme.legacy_constraints import (
        RepositoryScanError,
        find_legacy_constraints,
        render_report,
        report_payload,
        scan_repository,
    )
    loaded = _require_memory(args.memory)
    if loaded is None or _existing_report(args.json):
        return 2
    _memory_path, decisions = loaded
    found = find_legacy_constraints(decisions)
    try:
        scan = scan_repository(decisions, Path(args.repo_root)) if args.repo_root else None
    except RepositoryScanError as exc:
        return _error_exit(str(exc))
    if args.json:
        _write_json_report(args.json, report_payload(found, scan))
        print(f"Legacy constraint report written: {args.json}")
    else:
        print(render_report(found, scan))
    return 0


def _cmd_protect_preview(args: argparse.Namespace) -> int:
    from mneme.constraint_preview import (
        compare_decisions,
        preview_payload,
        render_preview,
    )
    from mneme.legacy_constraints import RepositoryScanError

    current = _require_memory(args.memory)
    proposed = _require_memory(args.proposed_memory, stored_at=args.memory)
    if None in (current, proposed) or _existing_report(args.json):
        return 2
    try:
        preview = compare_decisions(
            current[1], proposed[1], Path(args.repo_root), exclude=proposed[0]
        )
    except RepositoryScanError as exc:
        return _error_exit(str(exc))
    if args.json:
        _write_json_report(args.json, preview_payload(preview))
        print(f"Constraint preview written: {args.json}")
    else:
        print(render_preview(preview))
    return 0


def _cmd_protect_status(args: argparse.Namespace) -> int:
    from mneme.protection import ProtectionError, protection_status
    loaded = _require_memory(args.memory)
    if loaded is None:
        return 2
    memory_path, _decisions = loaded
    repo_root = Path(args.repo_root) if args.repo_root else None
    if repo_root is not None and not repo_root.exists():
        return _error_exit(f"repo root {repo_root} does not exist")
    try:
        status = protection_status(
            args.decision_id, memory_path, repo_root=repo_root
        )
    except ProtectionError as exc:
        return _error_exit(str(exc))

    print(f"Decision [{status.decision_id}] {status.decision_text}")
    print(f"  lifecycle status: {status.lifecycle_status}")
    print(f"  protection tier:  {status.tier}")
    if status.guardrail:
        print(f"  guardrail:        {status.guardrail}")
    print(f"  evidence:         {status.evidence_confidence}")
    for src in status.evidence_sources:
        print(f"      {src}")
    print(f"  rule installed:   {'yes' if status.rule_installed else 'no'}")
    if status.proposal is not None:
        print(
            f"  proposal:         {status.proposal.type} "
            f"\"{status.proposal.value}\""
        )
    return 0


def _cmd_protect_validate(args: argparse.Namespace) -> int:
    from mneme.protection import activation_precheck, find_decision, validate_proposal
    loaded = _require_memory(args.memory)
    if loaded is None:
        return 2
    memory_path, decisions = loaded
    repo_root = Path(args.repo_root) if args.repo_root else None
    if repo_root is not None and not repo_root.exists():
        return _error_exit(f"repo root {repo_root} does not exist")
    decision = find_decision(decisions, args.decision_id)
    if decision is None:
        return _error_exit(f"decision {args.decision_id!r} not found")

    precheck = activation_precheck(decision, repo_root=repo_root)
    if not precheck.eligible:
        print(f"NOT ELIGIBLE: [{decision.id}] {precheck.reason}")
        print(
            "Protection was not validated and nothing was activated."
        )
        return 1

    result = validate_proposal(decision, precheck.proposal)
    print(f"Validating proposed protection for [{decision.id}]")
    print(f"  decision:  {decision.decision}")
    print(f"  proposal:  {result.proposal.type} \"{result.proposal.value}\"")
    print("  checks:")
    for check in result.checks:
        mark = "PASS" if check.passed else "FAIL"
        print(f"    {mark} {check.name}: {check.detail}")
    if result.status == "valid":
        print("Result: VALID")
        print("Validation never activates protection.")
        return 0
    print(f"Result: {result.status.upper()}")
    return 1


def _availability_is_interactive() -> bool:
    """Seam for tests; the authority commands need a human at a terminal."""
    return sys.stdin.isatty() and sys.stdout.isatty()


def _availability_prompt(text: str) -> str:
    return input(text)


def _availability_root(args: argparse.Namespace):
    from mneme.availability_authority import find_policy_root
    start = Path(args.repo_root) if args.repo_root else Path.cwd()
    if not start.exists():
        return None, _error_exit(f"repo root {start} does not exist")
    root = find_policy_root(start)
    if root is None:
        return None, _error_exit(f"no .mneme directory at or above {start}")
    return root, 0


def _print_verification(result) -> None:
    print(f"authorization: {result.authorization}"
          + (f" ({result.reason})" if result.reason else ""))
    if result.detail:
        print(f"  detail:   {result.detail}")
    if result.url:
        print(f"  remote:   {result.url}")
    if result.tip:
        print(f"  baseline: {result.branch} @ {result.tip}")


def _cmd_availability_status(args: argparse.Namespace) -> int:
    """Read-only (charter §6): never writes anything."""
    from mneme.availability_authority import (
        AUTHORIZED, DECLARATION_PATH, local_relation, verify,
    )
    root, rc = _availability_root(args)
    if root is None:
        return rc
    result = verify(root)
    print(f"policy root: {root}")
    _print_verification(result)
    if result.baseline is not None:
        last = result.baseline["authority"]["events"][-1]
        review = last["review"]
        print(f"  last event: #{last['seq']} {last['op']}, recorded by "
              f"{review['recorded_by']} (review attested, not verified)")
        print("  independent approver attested: "
              + ("yes" if review["independent_approver_attested"] else "no")
              + "; branch protection attested: "
              + ("yes" if review["baseline_protection_attested"] else "no"))
    path = root / DECLARATION_PATH
    if not path.exists():
        print("  local declaration: absent (no verification trigger)")
    elif result.authorization == AUTHORIZED and result.baseline is not None:
        try:
            data, problem = json.loads(path.read_text(encoding="utf-8")), ""
        except (OSError, UnicodeError, ValueError):
            data, problem = None, "unreadable"
        print(f"  local declaration: {local_relation(data, problem, result.baseline)}")
    else:
        print("  local declaration: present")
    return 0


def _cmd_availability_event(args: argparse.Namespace, op: str) -> int:
    from mneme.availability_authority import (
        Attestation, AuthorityRefused, prepare_event,
    )
    root, rc = _availability_root(args)
    if root is None:
        return rc
    if not _availability_is_interactive():
        return _error_exit(
            f"`mneme availability {op}` needs an interactive terminal; "
            "there is no non-interactive mode"
        )
    print(f"This prepares an availability {op} event for {root}.")
    print("It takes effect only after a reviewed merge to the baseline branch.")
    name = _availability_prompt("Your name (recorded as review.recorded_by): ").strip()
    if not name:
        return _error_exit("a name is required")
    independent = _availability_prompt(
        "Will an approver other than you review this change? [y/N]: "
    ).strip().lower() == "y"
    protected = _availability_prompt(
        "Is the baseline branch protected (PR-only merges)? [y/N]: "
    ).strip().lower() == "y"
    if _availability_prompt(f"Type {op.upper()} to confirm: ").strip() != op.upper():
        return _error_exit("not confirmed; nothing written")
    try:
        path, document, result = prepare_event(
            root, op, Attestation(name, independent, protected),
            replace_local=args.replace_local,
        )
    except AuthorityRefused as exc:
        return _error_exit(f"{op} refused: {exc}")
    event = document["authority"]["events"][-1]
    print(f"Wrote {path} (event #{event['seq']} {op}) against "
          f"{result.branch} @ {result.tip[:7]}.")
    print("Next: commit this file, open a PR, have it reviewed and merged. "
          "Nothing was committed, pushed or merged.")
    return 0


def _cmd_availability_authorize(args: argparse.Namespace) -> int:
    return _cmd_availability_event(args, "authorize")


def _cmd_availability_revoke(args: argparse.Namespace) -> int:
    return _cmd_availability_event(args, "revoke")


def _cmd_protect_activate(args: argparse.Namespace) -> int:
    from mneme.protection import ProtectionError, activate_protection
    loaded = _require_memory(args.memory)
    if loaded is None:
        return 2
    memory_path, _decisions = loaded
    repo_root = Path(args.repo_root) if args.repo_root else None
    if repo_root is not None and not repo_root.exists():
        return _error_exit(f"repo root {repo_root} does not exist")
    try:
        outcome = activate_protection(
            args.decision_id, memory_path, repo_root=repo_root
        )
    except ProtectionError as exc:
        return _error_exit(str(exc))

    if outcome.result == "verified":
        state = (
            "installed"
            if outcome.rule_installed
            else "already present"
        )
        print(
            f"Protection activated and verified: [{outcome.decision_id}] "
            f"(rule {state})"
        )
        if outcome.proposal is not None:
            print(
                f"  rule: {outcome.proposal.type} \"{outcome.proposal.value}\""
            )
        print(f"  verification: {outcome.detail}")
        print("Re-run `mneme audit` to observe the new Protected decision.")
        return 0
    if outcome.result == "already_protected":
        print(f"Already Protected: [{outcome.decision_id}]")
        print(f"  {outcome.detail}")
        print("  Nothing to activate.")
        return 0
    if outcome.result == "not_eligible":
        print(f"NOT ELIGIBLE: [{outcome.decision_id}] {outcome.detail}")
        return 1
    if outcome.result == "validation_failed":
        print(
            f"VALIDATION FAILED: [{outcome.decision_id}] {outcome.detail}"
        )
        if outcome.validation is not None:
            for check in outcome.validation.checks:
                if not check.passed:
                    print(f"    FAIL {check.name}: {check.detail}")
        print("Nothing was written.")
        return 1
    # verification_failed
    print(
        f"ERROR: activation artifact written for [{outcome.decision_id}], "
        "but canonical verification did not observe Protected — "
        "the decision remains NOT Protected."
    )
    print(f"  verification: {outcome.detail}")
    return 1


# ── Subcommand: cursor generate ──────────────────────────────────────────────

def _cmd_cursor_generate(args: argparse.Namespace) -> int:
    from mneme.cursor_generator import generate_mdc
    memory_path = Path(args.memory)
    if not memory_path.exists():
        return _error_exit(f"memory file {memory_path} does not exist")
    store = MemoryStore(args.memory)
    store.load()
    retriever = DecisionRetriever(store.decisions())
    scored = retriever.retrieve(args.query)

    mdc = generate_mdc(
        scored=scored,
        query=args.query,
        memory_path=args.memory,
        top=args.top,
        timestamp=_utc_now(),
    )

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(mdc, encoding="utf-8")
    print(f"Written: {output}")
    return 0


# ── Subcommand: benchmark ────────────────────────────────────────────────────

def _cmd_benchmark(args: argparse.Namespace) -> int:
    """Run all benchmark scenarios in a directory and report results."""
    from mneme.benchmark import BenchmarkRunner, ScenarioVerdict
    from mneme.benchmark_report import format_json, format_markdown, format_terminal
    import sys
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    benchmarks_dir = Path(args.benchmarks_dir)
    if not benchmarks_dir.is_dir():
        print(f"ERROR: {benchmarks_dir} is not a directory", flush=True)
        return 2

    store = MemoryStore(args.memory)
    store.load()
    runner = BenchmarkRunner(store)

    results = runner.run_suite(benchmarks_dir)
    if not results:
        print("No benchmark scenarios found.")
        return 0

    print(format_terminal(results))

    if args.json:
        out = Path(args.json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(format_json(results), encoding="utf-8")
        print(f"JSON report written: {args.json}")

    if args.markdown:
        out = Path(args.markdown)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(format_markdown(results), encoding="utf-8")
        print(f"Markdown report written: {args.markdown}")

    # FALSE_POSITIVE is a failing benchmark condition (charter 2026-08-24):
    # blocking benign content exits 1 just like a missed violation. MALFORMED
    # deliberately remains exit-0 (frozen five-verdict exit semantics); it is
    # surfaced through report output instead.
    has_failures = any(
        r.verdict in (ScenarioVerdict.FAIL, ScenarioVerdict.FALSE_POSITIVE)
        for r in results
    )
    return 1 if has_failures else 0


# ── Subcommand: adr import ───────────────────────────────────────────────────

_EXPECTED_PREDECESSOR_RE = re.compile(r"(ADR-\d+)=(dver-[0-9a-f]{32})")


def _cmd_adr_import(args: argparse.Namespace) -> int:
    """Import ADRs from a directory into target memory.

    Exit codes:
        0 = success (preview shown in dry-run, or write completed in apply)
        1 = diagnostics present (retrieval-only ADR, active-active
            contradiction, or collision) in dry-run mode
        2 = apply failed (refused due to unresolved diagnostics)
    """
    import sys
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    adr_dir = Path(args.adr_dir)
    if not adr_dir.is_dir():
        print(f"ERROR: {adr_dir} is not a directory", file=sys.stderr, flush=True)
        return 2

    target_path = Path(args.memory)
    if not target_path.exists():
        print(f"ERROR: memory file {target_path} does not exist", file=sys.stderr, flush=True)
        return 2

    expected_predecessors: dict[str, str] = {}
    for raw_pin in args.expected_predecessor or []:
        match = _EXPECTED_PREDECESSOR_RE.fullmatch(raw_pin)
        if match is None:
            return _error_exit(
                f"--expected-predecessor {raw_pin!r} must be "
                "ADR-ID=dver-<32 hex> (for example ADR-012=dver-0123...)"
            )
        decision_id, version_id = match.groups()
        if decision_id in expected_predecessors:
            return _error_exit(
                f"--expected-predecessor names {decision_id} more than once"
            )
        expected_predecessors[decision_id] = version_id
    if expected_predecessors and not (args.apply and args.update_existing):
        return _error_exit(
            "--expected-predecessor is valid only with --apply --update-existing"
        )

    # ADR-030 §9a: per-binding continuity requests.
    preserve = list(args.preserve_protection or [])
    release = list(args.release_protection or [])
    for flag, values in (
        ("--preserve-protection", preserve),
        ("--release-protection", release),
    ):
        duplicates = sorted({v for v in values if values.count(v) > 1})
        if duplicates:
            return _error_exit(f"{flag} names {duplicates} more than once")
    both = sorted(set(preserve) & set(release))
    if both:
        return _error_exit(
            f"{both} named by both --preserve-protection and "
            "--release-protection"
        )
    if (preserve or release) and not (args.apply and args.update_existing):
        return _error_exit(
            "--preserve-protection and --release-protection are valid only "
            "with --apply --update-existing"
        )

    try:
        report = compile_for_import(adr_dir)
    except (ADRParseError, ADRValidationError) as exc:
        return _error_exit(str(exc))

    target_memory = json.loads(target_path.read_text(encoding="utf-8"))
    collisions = detect_collisions(report.active_nodes, target_memory)
    continuity = detect_continuity_effects(report, target_memory)

    print(format_preview(report, collisions=collisions, continuity=continuity))

    if args.apply:
        try:
            written = apply_import(
                report,
                target_path=target_path,
                allow_update=args.update_existing,
                approve_conflicts=args.approve_conflicts,
                expected_predecessor_version_ids=expected_predecessors or None,
                preserve_protection=preserve,
                release_protection=release,
                preservation_validator=_preservation_validator(target_path),
            )
        except DecisionIndexMigrationRequired:
            return _error_exit(_migration_required_message(target_path))
        except RuntimeError as exc:
            print(f"ERROR: {exc}", file=sys.stderr, flush=True)
            return 2
        print(f"Wrote {len(written)} decisions to {target_path}")
        for scope, ids in report.skipped_scopes.items():
            print(f"Skipped conflicting scope {scope!r}: {', '.join(ids)}")
        return 0

    has_diags = bool(report.diagnostics) or bool(collisions) or bool(continuity)
    return 1 if has_diags else 0


def _preservation_validator(memory_path: Path):
    """ADR-030 §9a preserve revalidation: the mechanical protection check.

    Explicit ``--preserve-protection`` supplies the authority; this only
    checks that the exact, unchanged rule still enforces correctly against
    the new version. No prose inference and no ``activation_precheck``.
    Shapes the validator does not support (anything but a global
    ``FORBID_LITERAL``) cannot be preserved.
    """
    from mneme.protection import validate_proposal

    import dataclasses

    resolved_memory = str(Path(memory_path).resolve())

    def validate(decision, rule) -> None:
        # Validate B as runtime projection will load it: the memory file is
        # the decision's policy source, exactly as MemoryStore sets it.
        runtime = dataclasses.replace(decision, memory_path=resolved_memory)
        result = validate_proposal(runtime, rule, memory_path=resolved_memory)
        if result.status == "unsupported":
            raise ValueError(
                "preservation is supported only for a global FORBID_LITERAL "
                "rule; release it instead"
            )
        if result.status != "valid":
            failed = [check.name for check in result.checks if not check.passed]
            raise ValueError(
                "deterministic protection validation failed: "
                + ", ".join(failed)
            )

    return validate


def _cmd_eventcatalog_import(args: argparse.Namespace) -> int:
    """Import EventCatalog ADRs from an index into target memory."""
    from mneme.integrations.eventcatalog import (
        apply_import as ec_apply_import,
        compile_for_import as ec_compile_for_import,
        detect_collisions as ec_detect_collisions,
        format_preview as ec_format_preview,
        refuse_canonical_apply as ec_refuse_canonical_apply,
    )
    import sys
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    index_path = Path(args.index)
    catalog_root = Path(args.catalog_root)
    target_path = Path(args.memory)

    if not index_path.exists():
        print(f"ERROR: index file {index_path} does not exist", file=sys.stderr, flush=True)
        return 2
    if not catalog_root.is_dir():
        print(f"ERROR: catalog root {catalog_root} is not a directory", file=sys.stderr, flush=True)
        return 2
    if not target_path.exists():
        print(f"ERROR: memory file {target_path} does not exist", file=sys.stderr, flush=True)
        return 2

    target_memory = json.loads(target_path.read_text(encoding="utf-8"))
    canonical = isinstance(target_memory, dict) and "decision_index" in target_memory
    if canonical and args.apply:
        # Retired for D1 (ADR-030 §15, D1E4): refuse before compiling or
        # previewing anything.
        try:
            ec_refuse_canonical_apply(target_memory)
        except RuntimeError as exc:
            print(f"ERROR: {exc}", file=sys.stderr, flush=True)
            return 2

    report = ec_compile_for_import(index_path, catalog_root)
    collisions = ec_detect_collisions(report.nodes, target_memory)

    print(ec_format_preview(report, collisions=collisions, canonical=canonical))

    if args.apply:
        try:
            written = ec_apply_import(
                report,
                target_path=target_path,
                catalog_root=catalog_root,
                allow_update=args.update_existing,
            )
        except RuntimeError as exc:
            print(f"ERROR: {exc}", file=sys.stderr, flush=True)
            return 2
        print(f"Wrote {len(written)} decisions to {target_path}")
        return 0

    has_diags = bool(report.diagnostics) or bool(collisions)
    return 1 if has_diags else 0


# ── Subcommand: decision-mcp (D2B local MCP transport) ───────────────────────

DEFAULT_PROPOSALS_PATH = ".mneme/decision_proposals.json"
DEFAULT_DECISION_MEMORY_PATH = ".mneme/project_memory.json"


def _migration_required_message(memory: str | Path) -> str:
    return (
        f"project memory {memory} has no authoritative decision_index "
        "section.\n"
        f"  Preview the migration:  mneme decision-index migrate --memory {memory}\n"
        "  After reviewing it, apply: "
        f"mneme decision-index migrate --memory {memory} --apply"
    )


def _format_migration_preview(plan: MemoryMigrationPlan) -> str:
    """Render the user-visible ADR-030 consequences of a planned migration."""
    if plan.state == "already_canonical":
        return (
            f"Decision Index migration: {plan.path}\n"
            "  Already migrated: decision_index is authoritative and valid; "
            "nothing to do."
        )
    if plan.state == "upgrade_to_v2":
        return (
            f"Decision Index migration: {plan.path}\n"
            "  Canonical schema: mneme.decision-index/v1 -> "
            "mneme.decision-index/v2\n"
            "  Only the schema tag changes; no semantic features are declared, "
            "so every decision stays globally eligible.\n"
            "  Decisions, versions, rules, and the compatibility snapshot are "
            "unchanged."
        )
    native = len(plan.native_decision_ids)
    non_active = len(plan.non_active_decisions)
    items = len(plan.legacy_item_ids)
    lines = [
        f"Decision Index migration preview: {plan.path}",
        f"  Native decisions:                {native}",
        f"  Active after migration:          {native - non_active + items}",
        f"  Non-active leaving Layer 1:      {non_active}",
    ]
    lines.extend(
        f"    {decision_id} ({status})"
        for decision_id, status in plan.non_active_decisions
    )
    lines.append(f"  Legacy items becoming decisions: {items}")
    lines.extend(f"    {item_id}" for item_id in plan.legacy_item_ids)
    lines.append(
        f"  Migrated rule bindings:          {plan.migrated_rule_bindings}"
        + (" (binding authority: legacy_unknown)"
           if plan.migrated_rule_bindings else "")
    )
    lines.extend([
        "",
        "  After migration:",
        "    decision_index becomes the authoritative decision record",
        "    decisions[] becomes a derived compatibility snapshot",
        "    new rule/anti_pattern items no longer synthesize decisions",
    ])
    return "\n".join(lines)


def _cmd_decision_index_migrate(args: argparse.Namespace) -> int:
    """Preview (default) or apply the ADR-030 §12 canonical migration.

    Exit codes: 0 = previewed, applied, or already canonical; 2 = refused
    (lossy legacy state, invalid canonical state, concurrent change, or
    bad input). There is no force, repair, or loss-acknowledgment option.
    """
    memory = Path(args.memory)
    if not memory.is_file():
        return _error_exit(f"memory file {memory} does not exist")
    try:
        plan = plan_memory_migration(memory, to_v2=args.to_v2)
    except DecisionIndexMigrationRefused as exc:
        return _error_exit(f"migration refused: {exc}")
    except DecisionIndexPersistenceError as exc:
        return _error_exit(
            f"the canonical Decision Index in {memory} is invalid; migration "
            f"is not a repair path: {exc}"
        )

    print(_format_migration_preview(plan))
    if plan.state == "already_canonical":
        return 0
    if not args.apply:
        print(
            "\nPreview only; nothing was written. Re-run with --apply to "
            "write exactly this migration."
        )
        return 0
    try:
        apply_memory_migration(plan)
    except DecisionIndexMigrationRefused as exc:
        return _error_exit(f"migration refused: {exc}")
    print(f"\nMigrated {memory}: decision_index is now authoritative.")
    return 0


def _cmd_decision_mcp(args: argparse.Namespace) -> int:
    """Launch Decision MCP over the persisted canonical Decision Index."""
    try:
        from mneme.decision_mcp import serve_stdio
    except ImportError:
        print(
            "ERROR: the Decision MCP server requires the mcp extra: "
            "pip install 'mneme-hq[mcp]'",
            file=sys.stderr,
            flush=True,
        )
        return 2

    proposals_arg: str | None
    if args.proposals is None:
        proposals_arg = DEFAULT_PROPOSALS_PATH
    elif args.proposals == "":
        proposals_arg = None
    else:
        proposals_arg = args.proposals

    if not isinstance(args.memory, str) or not args.memory:
        return _error_exit("--memory requires a project_memory.json path")
    if not Path(args.memory).is_file():
        return _error_exit(f"memory file {args.memory} does not exist")
    memory_arg = args.memory

    adr_dir: str | None = None
    if args.adr_dir is not None:
        if args.adr_dir == "":
            return _error_exit(
                "--adr-dir requires a directory path; omit the option to "
                "start without ADR validation"
            )
        if not Path(args.adr_dir).is_dir():
            return _error_exit(f"ADR directory {args.adr_dir} does not exist")
        adr_dir = args.adr_dir

    # ADR-030 §12: a missing section is a migration prerequisite, reported
    # preview-first and never auto-migrated; an invalid existing section is
    # reported as invalid without suggesting migration as a repair.
    try:
        load_decision_index_from_memory_file(memory_arg)
    except DecisionIndexMigrationRequired:
        return _error_exit(_migration_required_message(memory_arg))
    except (DecisionIndexPersistenceError, ValueError, OSError) as exc:
        return _error_exit(
            f"the canonical Decision Index in {memory_arg} is invalid: {exc}"
        )

    serve_stdio(
        proposal_store_path=proposals_arg,
        memory_path=memory_arg,
        adr_dir=adr_dir,
    )
    return 0


# ── Subcommand: decision (D2C2 human authority surface, ADR-027) ─────────────
#
# A thin adapter over the Core authority layer: read-only inspection uses
# the durable JsonFileDecisionProposalStore read surface; accept/reject
# delegate to DecisionAuthorityService. Exit-code contract (presentation
# only; Core semantics untouched): 0 = success (fresh, idempotent, or
# recovered); 1 = Core authority refusal / fail-closed authority error
# (reported deterministically, no stack trace); 2 = CLI input error
# (missing/empty/corrupt proposal store, unknown id on a read-only
# command), following the existing _error_exit convention. Authority
# commands act only on an existing durable proposal store: they never
# switch to an in-memory store and never create the proposal file.

def _require_proposal_store(
    proposals: str | None,
) -> JsonFileDecisionProposalStore | None:
    """Open the durable proposal store for a decision CLI command.

    Fail-closed input validation only: the path must be a non-empty
    string pointing at an existing, readable decision-proposals
    document. Nothing is created implicitly and no in-memory fallback
    exists — human authority must act on an existing durable record.
    """
    from mneme.decision_proposal_store import JsonFileDecisionProposalStore
    if not proposals:
        _error_exit(
            "--proposals requires a path to an existing "
            f"decision-proposals file (default: {DEFAULT_PROPOSALS_PATH}); "
            "an authority command never switches to an in-memory store"
        )
        return None
    path = Path(proposals)
    if not path.exists():
        _error_exit(f"proposal store {path} does not exist")
        return None
    try:
        return JsonFileDecisionProposalStore(path)
    except (OSError, ValueError) as exc:
        _error_exit(f"proposal store {path} is unreadable or corrupt: {exc}")
        return None


def _authority_error_exit(exc: Exception) -> int:
    """Report a Core authority failure deterministically (exit 1).

    The Core error boundary (``DecisionAuthorityError``) is rendered
    verbatim with the existing ``ERROR:`` convention and no stack trace;
    a failed authority operation is never reported as success.
    """
    print(f"ERROR: {exc}", file=sys.stderr, flush=True)
    return 1


def _cmd_decision_proposals(args: argparse.Namespace) -> int:
    """List all proposals in deterministic store order (read-only).

    Pure inspection: no mutation, no authority service, no ranking,
    filtering, inference, classification, or Audit tier. Statuses are
    shown as stored (proposed/accepted/rejected).
    """
    store = _require_proposal_store(args.proposals)
    if store is None:
        return 2
    proposals = store.list_proposals()
    if not proposals:
        print("(no proposals)")
        return 0
    for proposal in proposals:
        print(
            f"[{proposal.status}] {proposal.proposal_id}  "
            f"{proposal.candidate.title}"
        )
        provenance = proposal.candidate.provenance
        if provenance is not None:
            print(
                f"    producer: {provenance.producer_name} "
                f"({provenance.producer_type})"
            )
            print(f"    source: {provenance.source_reference}")
        if proposal.accepted_decision_id is not None:
            print(f"    decision: {proposal.accepted_decision_id}")
    return 0


def _cmd_decision_show(args: argparse.Namespace) -> int:
    """Show one proposal's stored details for human review (read-only).

    Renders exactly what the store holds — including the full producer
    provenance, which stays informational and is never presented as
    trusted or verified evidence. No mutation, no inference.
    """
    store = _require_proposal_store(args.proposals)
    if store is None:
        return 2
    proposal = store.get(args.proposal_id)
    if proposal is None:
        return _error_exit(f"proposal {args.proposal_id!r} not found")
    candidate = proposal.candidate
    print(f"Proposal {proposal.proposal_id}")
    print(f"  status: {proposal.status}")
    print(f"  title: {candidate.title}")
    print(f"  statement: {candidate.statement}")
    print(f"  rationale: {candidate.rationale or '(none)'}")
    print(
        "  scope hints: "
        + (", ".join(candidate.scope_hints) if candidate.scope_hints else "(none)")
    )
    if candidate.architecture_context:
        print("  architecture context:")
        for key, value in candidate.architecture_context.items():
            print(f"    {key}: {value}")
    else:
        print("  architecture context: (none)")
    print(
        "  related decision ids: "
        + (
            ", ".join(candidate.related_decision_ids)
            if candidate.related_decision_ids
            else "(none)"
        )
    )
    print(f"  proposed at: {proposal.proposed_at}")
    provenance = candidate.provenance
    if provenance is None:
        print("  producer provenance: (not supplied)")
    else:
        print("  producer provenance (informational, as submitted):")
        print(f"    producer name: {provenance.producer_name}")
        print(f"    producer type: {provenance.producer_type}")
        print(f"    source reference: {provenance.source_reference}")
        print(
            f"    external source id: "
            f"{provenance.external_source_id or '(not supplied)'}"
        )
        print(
            f"    source version: "
            f"{provenance.source_version or '(not supplied)'}"
        )
        print(
            f"    repository locator: "
            f"{provenance.repository_locator or '(not supplied)'}"
        )
        print(f"    origin classification: {provenance.origin_classification}")
    if proposal.accepted_decision_id is not None:
        print(f"  accepted decision: {proposal.accepted_decision_id}")
    return 0


def _cmd_decision_accept(args: argparse.Namespace) -> int:
    """Accept a proposal through the Core authority service (D2C2).

    Thin adapter: construct the durable store, construct
    ``DecisionAuthorityService(store, memory_path)``, call ``accept``,
    and render the returned ``AcceptResult``. All lifecycle, identity,
    collision, materialization, recovery, and verification semantics
    live in Core; the CLI implements none of them and activates no
    protection and runs no Audit.
    """
    from mneme.decision_authority import DecisionAuthorityError, DecisionAuthorityService
    store = _require_proposal_store(args.proposals)
    if store is None:
        return 2
    service = DecisionAuthorityService(store, args.memory)
    try:
        result = service.accept(
            args.proposal_id, decision_id=args.decision_id
        )
    except DecisionIndexMigrationRequired:
        return _error_exit(_migration_required_message(args.memory))
    except DecisionAuthorityError as exc:
        return _authority_error_exit(exc)
    if result.recovered:
        print(f"Recovered accepted proposal: {result.proposal_id}")
    elif result.already_accepted:
        print(f"Already accepted: {result.proposal_id}")
    else:
        print(f"Accepted proposal {result.proposal_id}")
    print(f"Decision: {result.decision_id}")
    print(f"Materialized: {'yes' if result.materialized else 'no'}")
    print(f"Verified: {'yes' if result.verified else 'no'}")
    print()
    print(
        "Note: acceptance materializes an active decision; it does not "
        "activate protection or assign an Audit tier."
    )
    return 0


def _cmd_decision_reject(args: argparse.Namespace) -> int:
    """Reject a proposal through the Core authority service (D2C2).

    Thin adapter over ``reject``: Core owns transition legality. The
    configured memory path is passed to the existing Core constructor,
    which requires it; Core rejection performs no memory access, so no
    CLI memory precheck exists and no memory file is created or
    modified. Exit codes follow the decision-command contract.
    """
    from mneme.decision_authority import DecisionAuthorityError, DecisionAuthorityService
    store = _require_proposal_store(args.proposals)
    if store is None:
        return 2
    service = DecisionAuthorityService(store, args.memory)
    try:
        result = service.reject(args.proposal_id)
    except DecisionAuthorityError as exc:
        return _authority_error_exit(exc)
    if result.already_rejected:
        print(f"Already rejected: {result.proposal_id}")
    else:
        print(f"Rejected proposal {result.proposal_id}")
    return 0


# ── Subcommands: decision waive | revoke-waiver | waivers (DG1B2a) ──────────


def _waiver_payload(waiver) -> dict:
    from mneme.decision_index_persistence import waiver_row
    return waiver_row(waiver)


def _print_waiver(waiver) -> None:
    window = ""
    if waiver.valid_from or waiver.valid_until:
        window = f" window=[{waiver.valid_from or '-'}, {waiver.valid_until or '-'})"
    print(
        f"{waiver.waiver_id} {waiver.status} decision={waiver.target_decision_id} "
        f"version={waiver.target_decision_version_id} "
        f"labels={','.join(waiver.required_labels)}{window}"
    )
    print(f"  requester={waiver.requester} approver={waiver.approver}")
    print(f"  approval={waiver.approval_reference}")
    print(f"  reason={waiver.reason}")
    if waiver.status == "revoked":
        print(
            f"  revoked_by={waiver.revoked_by} "
            f"reference={waiver.revocation_reference} reason={waiver.revocation_reason}"
        )


_WAIVER_NOTE = (
    "Note: DG1B2a waivers are recorded and explained only. They do not "
    "change what mneme check, hooks, CI, MCP, Audit or protection enforce or "
    "report. Identities are recorded claims, not authenticated."
)


def _waiver_error_exit(exc: Exception, memory: str) -> int:
    from mneme.decision_index_persistence import DecisionWaiverRefused
    from mneme.decision_waiver_authority import WaiverAuthorityError
    if isinstance(exc, DecisionIndexMigrationRequired):
        return _error_exit(f"{exc} (memory: {memory})")
    if isinstance(exc, DecisionWaiverRefused):
        return _authority_error_exit(f"waiver refused: {exc}")
    if isinstance(exc, DecisionIndexPersistenceError):
        return _error_exit(
            f"the canonical Decision Index in {memory} is invalid; waiver "
            f"operations never repair it: {exc}"
        )
    if isinstance(exc, WaiverAuthorityError):
        return _authority_error_exit(exc)
    raise exc


def _cmd_decision_waive(args: argparse.Namespace) -> int:
    """Record a canonical waiver (explicit human authority action, §3.3)."""
    from mneme.decision_waiver_authority import waive
    try:
        result = waive(
            args.memory,
            target_decision_id=args.decision_id,
            required_labels=list(args.label or []),
            requester=args.requester,
            approver=args.approver,
            approval_reference=args.approval_reference,
            reason=args.reason,
            valid_from=args.valid_from,
            valid_until=args.valid_until,
            target_decision_version_id=args.version_id,
        )
    except Exception as exc:  # mapped deterministically; others re-raise
        return _waiver_error_exit(exc, args.memory)
    print(f"Waived: {result.waiver_id}")
    _print_waiver(result.waiver)
    print()
    print(_WAIVER_NOTE)
    return 0


def _cmd_decision_revoke_waiver(args: argparse.Namespace) -> int:
    """Revoke a canonical waiver; the record is retained (§3.3)."""
    from mneme.decision_waiver_authority import revoke_waiver
    try:
        result = revoke_waiver(
            args.memory,
            waiver_id=args.waiver_id,
            revoked_by=args.revoked_by,
            revocation_reference=args.revocation_reference,
            reason=args.reason,
        )
    except Exception as exc:
        return _waiver_error_exit(exc, args.memory)
    print(f"Revoked: {result.waiver_id}")
    _print_waiver(result.waiver)
    return 0


def _cmd_decision_waivers(args: argparse.Namespace) -> int:
    """List canonical waivers, active and revoked (read-only, §3.7)."""
    from mneme.decision_waiver_authority import list_waivers
    try:
        waivers = list_waivers(args.memory)
    except Exception as exc:
        return _waiver_error_exit(exc, args.memory)
    if args.json:
        print(json.dumps(
            {
                "schema": "mneme.decision-waivers/v1",
                "waivers": [_waiver_payload(w) for w in waivers],
            },
            indent=2,
            ensure_ascii=True,
        ))
        return 0
    if not waivers:
        print("No waivers recorded.")
        return 0
    for waiver in waivers:
        _print_waiver(waiver)
    return 0


# ── Subcommand: research open-architecture ───────────────────────────────────

def _cmd_research_o1a_validate(args: argparse.Namespace) -> int:
    from mneme.open_architecture.manifest import Manifest
    path = Path(args.manifest)
    if not path.is_file():
        return _error_exit(f"manifest file '{path}' does not exist")
    try:
        manifest = Manifest.load(path)
        manifest.validate_target_consistency()
        manifest.validate_no_duplicates()
    except Exception as exc:
        return _error_exit(f"manifest validation failed: {exc}")

    config_hash = manifest.configuration_hash()
    print("O1A Manifest Validation: OK")
    print(f"  Batch ID:           {manifest.batch_id}")
    print(f"  Status:             {manifest.status}")
    print(f"  Configuration Hash: {config_hash}")
    print(f"  Repositories:       {len(manifest.repositories)}")
    print(f"  Decisions Total:    {manifest.targets.decisions_total}")
    print(f"  Scenarios Total:    {manifest.targets.scenarios_total}")
    for repo in manifest.repositories:
        pinned = repo.commit_sha or "(unpinned - planned)"
        print(f"    - [{repo.id}] {repo.github} @ {pinned}")
    return 0


def _cmd_research_o1a_report(args: argparse.Namespace) -> int:
    bundle_dir = Path(args.bundle_dir)
    if not bundle_dir.is_dir():
        return _error_exit(f"bundle directory '{bundle_dir}' does not exist")

    report_json_path = bundle_dir / "report.json"
    report_md_path = bundle_dir / "report.md"

    if args.as_json:
        if report_json_path.is_file():
            print(report_json_path.read_text(encoding="utf-8").strip())
            return 0
        return _error_exit(f"report.json not found in {bundle_dir}")

    if report_md_path.is_file():
        print(report_md_path.read_text(encoding="utf-8").strip())
        return 0
    elif report_json_path.is_file():
        data = json.loads(report_json_path.read_text(encoding="utf-8"))
        print(json.dumps(data, indent=2))
        return 0
    return _error_exit(f"no report found in {bundle_dir}")


def _cmd_research_o1a_export(args: argparse.Namespace) -> int:
    bundle_dir = Path(args.bundle_dir)
    if not bundle_dir.is_dir():
        return _error_exit(f"bundle directory '{bundle_dir}' does not exist")
    bundle_json = bundle_dir / "bundle.json"
    if not bundle_json.is_file():
        return _error_exit(f"bundle.json not found in '{bundle_dir}'")
    data = json.loads(bundle_json.read_text(encoding="utf-8"))
    print("O1A Research Bundle:")
    print(f"  Bundle Content SHA256: {data.get('bundle_content_sha256')}")
    print(f"  Repository:            {data.get('repository_identifier')}")
    print(f"  Run Status:            {data.get('status')}")
    print(f"  Configuration Hash:    {data.get('configuration_hash')}")
    return 0


def _cmd_research_o1a_run(args: argparse.Namespace) -> int:
    from mneme.open_architecture.manifest import Manifest
    path = Path(args.manifest)
    if not path.is_file():
        return _error_exit(f"manifest file '{path}' does not exist")
    try:
        manifest = Manifest.load(path)
    except Exception as exc:
        return _error_exit(f"manifest load failed: {exc}")

    repo = next((r for r in manifest.repositories if r.id == args.repo_id), None)
    if repo is None:
        return _error_exit(f"repository '{args.repo_id}' not found in manifest")

    if args.dry_run:
        print(f"O1A Run Preflight: OK for repo '{repo.id}' ({repo.github})")
        print(f"  Commit SHA:         {repo.commit_sha or '(not set)'}")
        print(f"  Configuration Hash: {manifest.configuration_hash()}")
        print("  Dry run complete: no execution performed, no canonical state written.")
        return 0

    if not args.backend:
        print(
            "ERROR: No semantic classifier backend configured. "
            "O1A2 provides the execution framework; real model providers will be "
            "configured and frozen in O1A3. Pass --dry-run for preflight validation.",
            file=sys.stderr,
            flush=True,
        )
        return 2

    if args.backend == "reference":
        from mneme.open_architecture.candidates import HeuristicExtractor
        from mneme.open_architecture.classification import StaticClassifier
        from mneme.open_architecture.orchestrator import run_open_architecture_analysis
        result = run_open_architecture_analysis(
            repository_config=repo,
            manifest=manifest,
            extractor=HeuristicExtractor(),
            classifier=StaticClassifier(backend_id="reference-static"),
        )
        print(f"O1A Run Completed: {result.run_metadata.run_id}")
        print(f"  Discovered Documents: {len(result.discovered_documents)}")
        print(f"  Extracted Candidates: {len(result.extracted_candidates)}")
        print(f"  Composed Candidates:  {len(result.composed_candidates)}")
        return 0
    elif args.backend == "anthropic":
        from mneme.open_architecture.candidates import HeuristicExtractor
        from mneme.open_architecture.classifiers.anthropic import AnthropicClassifier
        from mneme.open_architecture.orchestrator import run_open_architecture_analysis
        result = run_open_architecture_analysis(
            repository_config=repo,
            manifest=manifest,
            extractor=HeuristicExtractor(),
            classifier=AnthropicClassifier(),
        )
        print(f"O1A Run Completed: {result.run_metadata.run_id}")
        print(f"  Discovered Documents: {len(result.discovered_documents)}")
        print(f"  Extracted Candidates: {len(result.extracted_candidates)}")
        print(f"  Composed Candidates:  {len(result.composed_candidates)}")
        return 0

    return _error_exit(f"unsupported classifier backend '{args.backend}'")


def _cmd_research_o1a_run_batch(args: argparse.Namespace) -> int:
    from mneme.open_architecture.harness import preflight_batch_01, run_frozen_batch_01
    from mneme.open_architecture.store import ResearchStore

    baseline_path = Path(args.baseline)
    manifest_path = Path(args.manifest)
    reference_corpus_dir = Path(args.reference_dir)
    scenarios_path = Path(args.scenarios)

    if not baseline_path.is_file():
        return _error_exit(f"baseline file '{baseline_path}' does not exist")
    if not manifest_path.is_file():
        return _error_exit(f"manifest file '{manifest_path}' does not exist")
    if not reference_corpus_dir.is_dir():
        return _error_exit(f"reference corpus directory '{reference_corpus_dir}' does not exist")
    if not scenarios_path.is_file():
        return _error_exit(f"scenarios file '{scenarios_path}' does not exist")

    stages_list = [s.strip().upper() for s in args.stages.split(",") if s.strip()]

    if args.dry_run:
        try:
            preflight = preflight_batch_01(
                baseline_path=baseline_path,
                manifest_path=manifest_path,
                reference_corpus_dir=reference_corpus_dir,
                scenarios_path=scenarios_path,
            )
            print("O1A Frozen Batch 01 Preflight: OK")
            print(f"  Baseline ID:              {preflight.baseline_id}")
            print(f"  Baseline Config Hash:     {preflight.baseline_configuration_hash}")
            print(f"  Manifest Config Hash:     {preflight.manifest_configuration_hash}")
            print(f"  Reference Corpus Hash:    {preflight.reference_corpus_hash}")
            print(f"  Scenario Corpus Hash:     {preflight.scenario_corpus_hash}")
            print(f"  Semantic Mneme SHA:       {preflight.semantic_mneme_sha}")
            print(f"  Repositories Verified:    {len(preflight.repositories_verified)}")
            print(f"  Selected Stages:          {stages_list}")
            print("  Dry run complete: no execution performed, no canonical state written.")
            return 0
        except Exception as exc:
            return _error_exit(f"preflight failed: {exc}")

    classifier = None
    if "B" in stages_list:
        if not args.backend:
            return _error_exit("Stage B selected but no --backend specified (e.g. 'reference', 'anthropic')")
        if args.backend == "reference":
            from mneme.open_architecture.classification import StaticClassifier
            classifier = StaticClassifier(
                backend_id="anthropic",
                classifier_version="0.1",
                model_identifier="claude-sonnet-4-6",
            )
        elif args.backend == "anthropic":
            from mneme.open_architecture.classifiers.anthropic import AnthropicClassifier
            classifier = AnthropicClassifier()
        else:
            return _error_exit(f"unsupported classifier backend '{args.backend}'")

    if not args.store:
        return _error_exit("--store <path-to-sqlite-db> is required for non-dry-run Batch 01 execution")
    if not args.output_dir:
        return _error_exit("--output-dir <path> is required for non-dry-run Batch 01 execution")

    store = ResearchStore(args.store)

    try:
        res = run_frozen_batch_01(
            baseline_path=baseline_path,
            manifest_path=manifest_path,
            reference_corpus_dir=reference_corpus_dir,
            scenarios_path=scenarios_path,
            stages=stages_list,
            classifier=classifier,
            research_store=store,
            output_dir=args.output_dir,
            workspace_dir=args.workspace_dir,
        )
        print(f"O1A Batch 01 Execution Completed: {res.batch_id}")
        print(f"  Stages Executed:  {list(res.stages)}")
        print(f"  Repositories:     {len(res.envelope.runs)}")
        if res.stage_a_results:
            a_recs = [r.recall for r in res.stage_a_results.values()]
            a_macro_rec = sum(a_recs) / len(a_recs)
            print(f"  Stage A Macro Recall: {a_macro_rec:.4f}")
        if res.stage_b_results:
            b_tasks = sum(r.task_count for r in res.stage_b_results.values())
            print(f"  Stage B Tasks:        {b_tasks}")
        if res.stage_c_results:
            all_c = []
            for r in res.stage_c_results.values():
                all_c.extend(r.scenario_results)
            from mneme.open_architecture.gds_evaluation import compute_suite_gds_metrics
            c_suite = compute_suite_gds_metrics(all_c)
            print(f"  Stage C Macro Recall: {c_suite.get('macro_recall', 0.0):.4f}")
            print(f"  Stage C Macro F1:     {c_suite.get('macro_f1', 0.0):.4f}")
        if res.output_dir:
            print(f"  Artifacts Written:    {res.output_dir}")
        return 0
    except Exception as exc:
        return _error_exit(f"batch execution failed: {exc}")


def _cmd_research_o1a_run_experiment(args: argparse.Namespace) -> int:
    from mneme.open_architecture.harness import (
        ClassifierExperimentProfile,
        execute_classifier_experiment,
    )
    from mneme.open_architecture.store import ResearchStore

    baseline_path = Path(args.baseline)
    manifest_path = Path(args.manifest)
    reference_corpus_dir = Path(args.reference_dir)

    if not baseline_path.is_file():
        return _error_exit(f"baseline file '{baseline_path}' does not exist")
    if not manifest_path.is_file():
        return _error_exit(f"manifest file '{manifest_path}' does not exist")
    if not reference_corpus_dir.is_dir():
        return _error_exit(f"reference corpus directory '{reference_corpus_dir}' does not exist")

    profile = ClassifierExperimentProfile.create(
        experiment_id=args.experiment_id,
        comparator_model_identifier=args.model,
    )

    if args.dry_run:
        print("O1A Model Comparison Experiment Dry Run: OK")
        print(f"  Experiment ID:          {profile.experiment_id}")
        print(f"  Comparator Model:       {profile.comparator_model_identifier}")
        print(f"  Baseline ID:            {profile.baseline_id}")
        print(f"  Experiment Profile Hash:{profile.experiment_profile_hash}")
        print("  Dry run complete: no execution performed, no canonical state written.")
        return 0

    if not args.store:
        return _error_exit("--store <path-to-sqlite-db> is required for model comparison experiment")
    if not args.output_dir:
        return _error_exit("--output-dir <path> is required for model comparison experiment")

    from mneme.open_architecture.classifiers.anthropic import AnthropicClassifier
    classifier = AnthropicClassifier(model_identifier=args.model)
    store = ResearchStore(args.store)

    try:
        res = execute_classifier_experiment(
            experiment_profile=profile,
            baseline_path=baseline_path,
            manifest_path=manifest_path,
            reference_corpus_dir=reference_corpus_dir,
            classifier=classifier,
            research_store=store,
            output_dir=args.output_dir,
        )
        print(f"O1A Experiment Completed: {res.experiment_id}")
        print(f"  Model:                {res.profile.comparator_model_identifier}")
        print(f"  Repositories:         {len(res.runs)}")
        tot_tasks = sum(r.task_count for r in res.results_by_repo.values())
        print(f"  Stage B Tasks:        {tot_tasks}")
        if res.output_dir:
            print(f"  Artifacts Written:    {res.output_dir}")
        return 0
    except Exception as exc:
        return _error_exit(f"experiment execution failed: {exc}")


# ── Entry point ──────────────────────────────────────────────────────────────

def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="mneme")
    sub = parser.add_subparsers(dest="cmd", required=True)

    # init
    p_init = sub.add_parser(
        "init", help="Scaffold an empty project_memory.json"
    )
    p_init.add_argument(
        "--path", default=DEFAULT_MEMORY_PATH,
        help=f"Output path (default: {DEFAULT_MEMORY_PATH})",
    )
    p_init.add_argument(
        "--force", action="store_true",
        help="Overwrite an existing file at --path",
    )
    p_init.set_defaults(func=_cmd_init)

    # setup
    p_setup = sub.add_parser(
        "setup",
        help=(
            "Initialize Mneme project state in setup mode "
            "(context and non-blocking checks only; never enforcement)"
        ),
    )
    p_setup.add_argument(
        "--memory", default=None,
        help=(
            "Path to project_memory.json "
            f"(default: <repo-root>/{DEFAULT_MEMORY_PATH})"
        ),
    )
    p_setup.add_argument(
        "--audit-ref", dest="audit_ref", default=None,
        help=(
            "Opaque Architecture Audit setup reference to record with this "
            "setup (recorded verbatim; resolved by Audit pairing)"
        ),
    )
    p_setup.set_defaults(func=_cmd_setup)

    # list_decisions
    p_list = sub.add_parser("list_decisions", help="List all decisions")
    p_list.add_argument("--memory", required=True, help="Path to project_memory.json")
    p_list.set_defaults(func=_cmd_list)

    # add_decision
    p_add = sub.add_parser("add_decision", help="Append a new decision")
    p_add.add_argument("--memory", required=True)
    p_add.add_argument("--id", required=True)
    p_add.add_argument("--decision", required=True)
    p_add.add_argument("--rationale", default="")
    p_add.add_argument("--scope", action="append", default=[])
    p_add.add_argument("--constraint", action="append", default=[])
    p_add.add_argument("--anti-pattern", dest="anti_pattern", action="append", default=[])
    p_add.set_defaults(func=_cmd_add)

    # test_query
    p_test = sub.add_parser("test_query", help="Run a query through the retriever")
    p_test.add_argument("--memory", required=True)
    p_test.add_argument("--query", required=True)
    p_test.add_argument("--top", type=int, default=DEFAULT_MAX_DECISIONS)
    p_test.set_defaults(func=_cmd_test)

    # check
    p_check = sub.add_parser("check", help="Enforce decisions against an input prompt")
    p_check.add_argument("--memory", required=True, help="Path to project_memory.json")
    check_input = p_check.add_mutually_exclusive_group(required=True)
    check_input.add_argument("--input", help="Path to input file to check")
    check_input.add_argument(
        "--source-file",
        dest="source_file",
        default=None,
        help=(
            "Whole-file audit (ADR-034 G1): a complete Python source file "
            "inside the memory's policy root. Read once, hashed, never "
            "executed; the only input that can decide FORBID_NUMERIC_ABOVE. "
            "Cannot be combined with --input or --target-path."
        ),
    )
    check_input.add_argument(
        "--proposed-new-file",
        dest="proposed_new_file",
        default=None,
        metavar="CARRIER",
        help=(
            "Pre-write check (ADR-034 G2-1): a text carrier holding the "
            "complete proposed source of a new file at --target-path "
            "(required). The checker verifies the target absent, link-free, "
            "inside the policy root and .py; otherwise the result is exactly "
            "the --input result. Invalid UTF-8 is an error."
        ),
    )
    p_check.add_argument(
        "--target-path",
        default=None,
        help=(
            "Artifact path used for typed-rule applicability when --input "
            "contains materialized or introduced content from another file"
        ),
    )
    p_check.add_argument("--query", required=True, help="Context query for retrieval")
    p_check.add_argument(
        "--applicability-preview", action="append", default=None, metavar="LABEL",
        help=(
            "NON-AUTHORITATIVE preview of canonical decision applicability "
            "for a caller-asserted label (repeatable). Reports only on stderr; "
            "does not change enforcement or JSON results."
        ),
    )
    p_check.add_argument(
        "--top", type=int, default=DEFAULT_MAX_DECISIONS,
        help=(
            "Size of the retrieval-gated tier. Bounds how many decisions have "
            "their multi-term rules applied; unambiguous literal rules are "
            "enforced across the whole corpus regardless (ADR-017)."
        ),
    )
    p_check.add_argument(
        "--mode", choices=["warn", "strict"], default="strict",
        help="warn: all verdicts exit 0; strict (default): WARN->1, FAIL->2",
    )
    p_check.add_argument(
        "--json", action="store_true",
        help=(
            "Emit a machine-readable verdict payload as the only stdout "
            "content. Exit codes are unchanged; consumers should trust the "
            "payload's verdict rather than the exit code, and fail open on "
            "anything they cannot parse."
        ),
    )
    p_check.add_argument(
        "--adr-dir", dest="adr_dir", default="docs/adr",
        help=(
            "Directory containing ADR markdown files to check for freshness "
            "drift and lifecycle consistency (warn-only; never affects exit code). "
            "Defaults to docs/adr; diagnostics are skipped silently if absent."
        ),
    )
    p_check.set_defaults(func=_cmd_check)

    # audit (P1.2 Architecture Protection Audit)
    p_audit = sub.add_parser(
        "audit",
        help="Run the P1.2 Architecture Protection Audit over project memory",
    )
    p_audit.add_argument("--memory", required=True, help="Path to project_memory.json")
    p_audit.add_argument(
        "--repo-root", dest="repo_root", default=None,
        help=(
            "Repository root to scan for external enforcement evidence "
            "(.github/workflows, .gitlab-ci.yml). Verified CI evidence "
            "upgrades a literalizable decision to protected; a bare token "
            "mention is candidate evidence and exits 1 as a warning."
        ),
    )
    p_audit.add_argument(
        "--json", metavar="FILE", default=None,
        help="Write the mneme.audit/v1 JSON report to FILE",
    )
    p_audit.set_defaults(func=_cmd_audit)

    # protect (M1.4 per-decision protection activation)
    p_protect = sub.add_parser(
        "protect",
        help=(
            "Per-decision protection activation: list Mneme-ready candidates, "
            "deterministically validate a proposed protection, explicitly "
            "activate it, and inspect its canonical status"
        ),
    )
    protect_sub = p_protect.add_subparsers(dest="protect_cmd", required=True)

    _REPO_ROOT_HELP = (
        "Repository root to scan for external enforcement evidence, exactly "
        "like `mneme audit --repo-root`; omitted means no CI-evidence scan"
    )

    p_protect_list = protect_sub.add_parser(
        "list",
        help="List Mneme-ready protection activation candidates",
    )
    p_protect_list.add_argument("--memory", required=True, help="Path to project_memory.json")
    p_protect_list.add_argument("--repo-root", dest="repo_root", default=None,
                                help=_REPO_ROOT_HELP)
    p_protect_list.set_defaults(func=_cmd_protect_list)

    p_protect_legacy = protect_sub.add_parser(
        "legacy",
        help=(
            "Read-only report of multi-word \"no X\" constraints, which match "
            "on any single word; never changes anything"
        ),
    )
    p_protect_legacy.add_argument("--memory", required=True, help="Path to project_memory.json")
    p_protect_legacy.add_argument(
        "--repo-root", dest="repo_root", default=None,
        help="Git repository to scan for files these constraints would block",
    )
    p_protect_legacy.add_argument(
        "--json", metavar="FILE", default=None,
        help="Write the mneme.legacy_constraints/v1 JSON report to FILE",
    )
    p_protect_legacy.set_defaults(func=_cmd_protect_legacy)

    p_protect_preview = protect_sub.add_parser(
        "preview",
        help=(
            "Read-only comparison of an edited decision file with the current "
            "one: which files each rule starts or stops matching"
        ),
    )
    p_protect_preview.add_argument("--memory", required=True, help="Current project_memory.json")
    p_protect_preview.add_argument(
        "--proposed-memory", dest="proposed_memory", required=True,
        help="Edited copy of the decision file",
    )
    p_protect_preview.add_argument(
        "--repo-root", dest="repo_root", required=True,
        help="Git repository to compare both files over",
    )
    p_protect_preview.add_argument(
        "--json", metavar="FILE", default=None,
        help="Write the mneme.constraint_preview/v1 JSON report to FILE",
    )
    p_protect_preview.set_defaults(func=_cmd_protect_preview)

    p_protect_status = protect_sub.add_parser(
        "status",
        help="Show the canonical protection status of one decision",
    )
    p_protect_status.add_argument("decision_id", help="Decision id, e.g. mneme_001")
    p_protect_status.add_argument("--memory", required=True, help="Path to project_memory.json")
    p_protect_status.add_argument("--repo-root", dest="repo_root", default=None,
                                  help=_REPO_ROOT_HELP)
    p_protect_status.set_defaults(func=_cmd_protect_status)

    p_protect_validate = protect_sub.add_parser(
        "validate",
        help=(
            "Deterministically validate a decision's proposed protection "
            "against the existing enforcement engine; never activates anything"
        ),
    )
    p_protect_validate.add_argument("decision_id", help="Decision id, e.g. mneme_001")
    p_protect_validate.add_argument("--memory", required=True, help="Path to project_memory.json")
    p_protect_validate.add_argument("--repo-root", dest="repo_root", default=None,
                                    help=_REPO_ROOT_HELP)
    p_protect_validate.set_defaults(func=_cmd_protect_validate)

    p_protect_activate = protect_sub.add_parser(
        "activate",
        help=(
            "Explicitly install the proposed typed rule for one decision, "
            "then verify via the canonical protection assessment"
        ),
    )
    p_protect_activate.add_argument("decision_id", help="Decision id, e.g. mneme_001")
    p_protect_activate.add_argument("--memory", required=True, help="Path to project_memory.json")
    p_protect_activate.add_argument("--repo-root", dest="repo_root", default=None,
                                    help=_REPO_ROOT_HELP)
    p_protect_activate.set_defaults(func=_cmd_protect_activate)

    # availability (ADR-033 C2b authority operations)
    p_availability = sub.add_parser(
        "availability",
        help=(
            "Opt-in fail-closed availability authorization (ADR-033 C2b): "
            "verify the baseline, or prepare a reviewed authorize/revoke event"
        ),
    )
    availability_sub = p_availability.add_subparsers(
        dest="availability_cmd", required=True,
    )
    _AVAILABILITY_ROOT_HELP = (
        "Directory inside the repository (default: current directory); the "
        "policy root is the first ancestor containing .mneme/"
    )
    p_availability_status = availability_sub.add_parser(
        "status",
        help="Read-only: verify the live baseline and compare the local declaration",
    )
    p_availability_status.add_argument("--repo-root", dest="repo_root", default=None,
                                       help=_AVAILABILITY_ROOT_HELP)
    p_availability_status.set_defaults(func=_cmd_availability_status)
    for _op, _func, _help in (
        ("authorize", _cmd_availability_authorize,
         "Write a reviewed-authorization event into .mneme/availability.json "
         "(interactive; never commits)"),
        ("revoke", _cmd_availability_revoke,
         "Write a reviewed-revocation event into .mneme/availability.json "
         "(interactive; never commits)"),
    ):
        _p = availability_sub.add_parser(_op, help=_help)
        _p.add_argument("--repo-root", dest="repo_root", default=None,
                        help=_AVAILABILITY_ROOT_HELP)
        _p.add_argument("--replace-local", dest="replace_local", action="store_true",
                        help="Overwrite a local declaration that differs from the baseline")
        _p.set_defaults(func=_func)

    # cursor (parent for cursor subcommands)
    p_cursor = sub.add_parser("cursor", help="Cursor.ai integration commands")
    cursor_sub = p_cursor.add_subparsers(dest="cursor_cmd", required=True)

    p_cursor_gen = cursor_sub.add_parser("generate", help="Generate Cursor rules file")
    p_cursor_gen.add_argument("--memory", required=True, help="Path to project_memory.json")
    p_cursor_gen.add_argument("--query", required=True, help="Context query for retrieval")
    p_cursor_gen.add_argument(
        "--output", default=".cursor/rules/mneme.mdc",
        help="Output path (default: .cursor/rules/mneme.mdc)",
    )
    p_cursor_gen.add_argument("--top", type=int, default=DEFAULT_MAX_DECISIONS)
    p_cursor_gen.set_defaults(func=_cmd_cursor_generate)

    # benchmark
    p_bench = sub.add_parser(
        "benchmark",
        help="Run benchmark scenarios and report violation detection results",
    )
    p_bench.add_argument(
        "benchmarks_dir",
        help="Path to directory containing benchmark scenario subdirectories",
    )
    p_bench.add_argument("--memory", required=True, help="Path to project_memory.json")
    p_bench.add_argument("--json", metavar="FILE", default=None,
                         help="Write JSON report to FILE")
    p_bench.add_argument("--markdown", metavar="FILE", default=None,
                         help="Write Markdown report to FILE")
    p_bench.set_defaults(func=_cmd_benchmark)

    # adr (parent for adr subcommands)
    p_adr = sub.add_parser("adr", help="ADR import and management commands")
    adr_sub = p_adr.add_subparsers(dest="adr_cmd", required=True)

    p_adr_import = adr_sub.add_parser(
        "import", help="Import ADRs from a directory into project memory"
    )
    p_adr_import.add_argument(
        "adr_dir", help="Path to a directory containing ADR markdown files"
    )
    p_adr_import.add_argument(
        "--memory", required=True, help="Path to target project_memory.json"
    )
    grp = p_adr_import.add_mutually_exclusive_group()
    grp.add_argument(
        "--dry-run", action="store_true",
        help="Print preview without writing (default)",
    )
    grp.add_argument(
        "--apply", action="store_true",
        help="Write imported decisions to --memory after preview",
    )
    p_adr_import.add_argument(
        "--update-existing", action="store_true",
        help="Create or reuse an immutable canonical version for a same-id decision",
    )
    p_adr_import.add_argument(
        "--preserve-protection", action="append", default=None,
        dest="preserve_protection", metavar="RULE_ID",
        help=(
            "Carry a protection/legacy_unknown rule binding the new ADR no "
            "longer derives into the new version, after deterministic "
            "revalidation (ADR-030 §9a). Repeatable. Requires --apply "
            "--update-existing."
        ),
    )
    p_adr_import.add_argument(
        "--release-protection", action="append", default=None,
        dest="release_protection", metavar="RULE_ID",
        help=(
            "Explicitly release a protection/legacy_unknown rule binding: "
            "omit it if the new ADR no longer derives it, or downgrade it to "
            "a version binding if it still does (ADR-030 §9a). Repeatable. "
            "Requires --apply --update-existing."
        ),
    )
    p_adr_import.add_argument(
        "--expected-predecessor", action="append", default=None,
        dest="expected_predecessor", metavar="ADR-ID=VERSION_ID",
        help=(
            "Retry an earlier --update-existing apply: pin the version_id that "
            "was active when it ran (shown as 'current predecessor' in the "
            "preview). Repeatable, once per ADR. Reuses the exact persisted "
            "occurrence if it exists, creates it if the pinned version is "
            "still active, and otherwise fails as stale. Requires --apply "
            "and --update-existing."
        ),
    )
    p_adr_import.add_argument(
        "--approve-conflicts", action="store_true",
        help=(
            "Proceed with apply despite active-active contradictions: import "
            "every non-conflicting scope and skip each conflicting scope"
        ),
    )
    p_adr_import.set_defaults(func=_cmd_adr_import)

    # eventcatalog (parent for eventcatalog subcommands)
    p_ec = sub.add_parser("eventcatalog", help="EventCatalog integration commands")
    ec_sub = p_ec.add_subparsers(dest="ec_cmd", required=True)

    p_ec_import = ec_sub.add_parser(
        "import", help=("Import retrieval-only ADRs from an EventCatalog index; "
                       "apply is retired for canonical decision_index memory "
                       "in D1 (preview remains available)")
    )
    p_ec_import.add_argument(
        "--index", required=True, help="Path to EventCatalog index JSON (from buildIndex)"
    )
    p_ec_import.add_argument(
        "--catalog-root", required=True, help="Root directory of the EventCatalog project"
    )
    p_ec_import.add_argument(
        "--memory", required=True, help="Path to target project_memory.json"
    )
    grp = p_ec_import.add_mutually_exclusive_group()
    grp.add_argument(
        "--dry-run", action="store_true",
        help="Print preview without writing (default)",
    )
    grp.add_argument(
        "--apply", action="store_true",
        help=(
            "Write imported decisions only when --memory is legacy sectionless "
            "memory; retired for canonical decision_index memory in D1"
        ),
    )
    p_ec_import.add_argument(
        "--update-existing", action="store_true",
        help=(
            "Allow same-id overwrite only in legacy sectionless decisions[]; "
            "apply is retired for canonical decision_index memory in D1"
        ),
    )
    p_ec_import.set_defaults(func=_cmd_eventcatalog_import)

    # decision-mcp (D2B local MCP transport over the Decision Index service)
    p_mcp = sub.add_parser(
        "decision-mcp",
        help=(
            "Serve the Decision Index MCP tools over local stdio "
            "(decision.propose / propose_batch / get / search / "
            "applicable_to / trace). Non-authoritative proposals only; "
            "acceptance is a separate Mneme authority surface."
        ),
    )
    p_mcp.add_argument(
        "--proposals",
        default=None,
        help=(
            "Path to the decision-proposals JSON file; defaults to "
            ".mneme/decision_proposals.json when absent, in-memory store "
            "when the argument is an empty string"
        ),
    )
    p_mcp.add_argument(
        "--memory",
        default=DEFAULT_DECISION_MEMORY_PATH,
        help=(
            "Path to project_memory.json containing the authoritative "
            "decision_index section "
            f"(default: {DEFAULT_DECISION_MEMORY_PATH})"
        ),
    )
    p_mcp.add_argument(
        "--adr-dir",
        dest="adr_dir",
        default=None,
        help=(
            "Optional ADR directory to validate through the strict Mneme "
            "compiler path before startup. ADRs are validation/import "
            "sources only; MCP canonical reads always come from --memory."
        ),
    )
    p_mcp.set_defaults(func=_cmd_decision_mcp)

    # decision-index (ADR-030 §12 canonical migration entry point, D1E1)
    p_di = sub.add_parser(
        "decision-index",
        help="Canonical Decision Index commands (ADR-030)",
    )
    di_sub = p_di.add_subparsers(dest="decision_index_cmd", required=True)
    p_di_migrate = di_sub.add_parser(
        "migrate",
        help=(
            "Preview (default) or apply the one-time migration of project "
            "memory to the authoritative decision_index section. Lossless or "
            "refused; no force or repair mode"
        ),
    )
    p_di_migrate.add_argument(
        "--memory",
        default=DEFAULT_DECISION_MEMORY_PATH,
        help=f"Path to project_memory.json (default: {DEFAULT_DECISION_MEMORY_PATH})",
    )
    p_di_migrate.add_argument(
        "--apply",
        action="store_true",
        help=(
            "Write exactly the previewed migration (refused if the file "
            "changed after it was read)"
        ),
    )
    p_di_migrate.add_argument(
        "--to-v2",
        action="store_true",
        help=(
            "Explicitly upgrade an already-canonical mneme.decision-index/v1 "
            "file to v2 (DG1B1, ADR-031 §8). No-op once the section is v2. "
            "Valid v1 files are never upgraded implicitly."
        ),
    )
    p_di_migrate.set_defaults(func=_cmd_decision_index_migrate)

    # decision (D2C2 human authority surface over DecisionAuthorityService)
    p_decision = sub.add_parser(
        "decision",
        help=(
            "Decision proposal inspection and human authority actions "
            "(proposals | show | accept | reject | waive | revoke-waiver | "
            "waivers). A thin adapter over the "
            "Core DecisionAuthorityService; accept/reject are explicit "
            "human authority actions, never producer/MCP capabilities."
        ),
    )
    decision_sub = p_decision.add_subparsers(dest="decision_cmd", required=True)

    p_decision_proposals = decision_sub.add_parser(
        "proposals",
        help="List all decision proposals in store order (read-only)",
    )
    p_decision_proposals.add_argument(
        "--proposals",
        default=DEFAULT_PROPOSALS_PATH,
        help=(
            "Path to the decision-proposals JSON file "
            f"(default: {DEFAULT_PROPOSALS_PATH}); must already exist"
        ),
    )
    p_decision_proposals.set_defaults(func=_cmd_decision_proposals)

    p_decision_show = decision_sub.add_parser(
        "show",
        help="Show one proposal's stored details for review (read-only)",
    )
    p_decision_show.add_argument("proposal_id", help="Proposal id, e.g. dprop-…")
    p_decision_show.add_argument(
        "--proposals",
        default=DEFAULT_PROPOSALS_PATH,
        help=(
            "Path to the decision-proposals JSON file "
            f"(default: {DEFAULT_PROPOSALS_PATH}); must already exist"
        ),
    )
    p_decision_show.set_defaults(func=_cmd_decision_show)

    p_decision_accept = decision_sub.add_parser(
        "accept",
        help=(
            "Accept a proposal through the Core authority service and "
            "materialize its canonical decision (explicit human authority "
            "action; does not activate protection or run the Audit)"
        ),
    )
    p_decision_accept.add_argument("proposal_id", help="Proposal id, e.g. dprop-…")
    p_decision_accept.add_argument(
        "--proposals",
        default=DEFAULT_PROPOSALS_PATH,
        help=(
            "Path to the decision-proposals JSON file "
            f"(default: {DEFAULT_PROPOSALS_PATH}); must already exist"
        ),
    )
    p_decision_accept.add_argument(
        "--memory",
        default=DEFAULT_MEMORY_PATH,
        help=f"Path to project_memory.json (default: {DEFAULT_MEMORY_PATH})",
    )
    p_decision_accept.add_argument(
        "--decision-id",
        dest="decision_id",
        default=None,
        help=(
            "Explicit canonical decision id to assign (optional; by "
            "default the Core service derives it deterministically from "
            "the proposal identity)"
        ),
    )
    p_decision_accept.set_defaults(func=_cmd_decision_accept)

    p_decision_reject = decision_sub.add_parser(
        "reject",
        help=(
            "Reject a proposal through the Core authority service "
            "(explicit human authority action; never touches "
            "project_memory.json)"
        ),
    )
    p_decision_reject.add_argument("proposal_id", help="Proposal id, e.g. dprop-…")
    p_decision_reject.add_argument(
        "--proposals",
        default=DEFAULT_PROPOSALS_PATH,
        help=(
            "Path to the decision-proposals JSON file "
            f"(default: {DEFAULT_PROPOSALS_PATH}); must already exist"
        ),
    )
    p_decision_reject.add_argument(
        "--memory",
        default=DEFAULT_MEMORY_PATH,
        help=(
            f"Path to project_memory.json (default: {DEFAULT_MEMORY_PATH}); "
            "passed to the Core service constructor, which requires it, "
            "but Core rejection performs no memory access"
        ),
    )
    p_decision_reject.set_defaults(func=_cmd_decision_reject)

    # DG1B2a canonical waivers (charter #784 §3.3; freeze amendment #785).
    # Explicit local human authority actions only; never MCP or producers.
    p_decision_waive = decision_sub.add_parser(
        "waive",
        help=(
            "Record a canonical, label-scoped waiver for an active decision "
            "version (explicit human authority action; recorded and "
            "explained only, never changes enforcement)"
        ),
    )
    p_decision_waive.add_argument("decision_id", help="Canonical decision id to waive")
    p_decision_waive.add_argument(
        "--label", action="append", required=True, metavar="LABEL",
        help="Required context label (repeatable; at least one)",
    )
    p_decision_waive.add_argument("--requester", required=True,
                                  help="Opaque identity claim of who asked")
    p_decision_waive.add_argument("--approver", required=True,
                                  help="Opaque identity claim of who authorized (must differ)")
    p_decision_waive.add_argument("--approval-reference", required=True,
                                  dest="approval_reference",
                                  help="Where the authorization is recorded")
    p_decision_waive.add_argument("--reason", required=True,
                                  help="Why the exception exists")
    p_decision_waive.add_argument("--valid-from", dest="valid_from", default=None,
                                  help="Optional RFC 3339 UTC start YYYY-MM-DDTHH:MM:SSZ")
    p_decision_waive.add_argument("--valid-until", dest="valid_until", default=None,
                                  help="Optional RFC 3339 UTC end (exclusive)")
    p_decision_waive.add_argument(
        "--version-id", dest="version_id", default=None,
        help="Bound decision version (default and only accepted: the active version)",
    )
    p_decision_waive.add_argument(
        "--memory", default=DEFAULT_MEMORY_PATH,
        help=f"Path to project_memory.json (default: {DEFAULT_MEMORY_PATH})",
    )
    p_decision_waive.set_defaults(func=_cmd_decision_waive)

    p_decision_revoke = decision_sub.add_parser(
        "revoke-waiver",
        help="Revoke a canonical waiver; the record is retained (explicit human authority action)",
    )
    p_decision_revoke.add_argument("waiver_id", help="Waiver id, e.g. wvr-…")
    p_decision_revoke.add_argument("--revoked-by", required=True, dest="revoked_by",
                                   help="Opaque identity claim of who revoked")
    p_decision_revoke.add_argument("--revocation-reference", required=True,
                                   dest="revocation_reference",
                                   help="Where the revocation is recorded")
    p_decision_revoke.add_argument("--reason", required=True,
                                   help="Why the waiver is revoked")
    p_decision_revoke.add_argument(
        "--memory", default=DEFAULT_MEMORY_PATH,
        help=f"Path to project_memory.json (default: {DEFAULT_MEMORY_PATH})",
    )
    p_decision_revoke.set_defaults(func=_cmd_decision_revoke_waiver)

    p_decision_waivers = decision_sub.add_parser(
        "waivers",
        help="List canonical waivers, active and revoked (read-only)",
    )
    p_decision_waivers.add_argument("--json", action="store_true",
                                    help="Emit mneme.decision-waivers/v1 JSON")
    p_decision_waivers.add_argument(
        "--memory", default=DEFAULT_MEMORY_PATH,
        help=f"Path to project_memory.json (default: {DEFAULT_MEMORY_PATH})",
    )
    p_decision_waivers.set_defaults(func=_cmd_decision_waivers)

    # research
    p_research = sub.add_parser(
        "research",
        help="Mneme research harnesses and experimental evaluations",
    )
    research_sub = p_research.add_subparsers(dest="research_cmd", required=True)

    # research open-architecture
    p_o1a = research_sub.add_parser(
        "open-architecture",
        help="Open Architecture (O1A) research benchmark harness",
    )
    o1a_sub = p_o1a.add_subparsers(dest="o1a_cmd", required=True)

    # research open-architecture validate
    p_o1a_validate = o1a_sub.add_parser(
        "validate",
        help="Validate an O1A batch manifest and preflight configuration",
    )
    p_o1a_validate.add_argument("--manifest", required=True, help="Path to manifest.yaml")
    p_o1a_validate.set_defaults(func=_cmd_research_o1a_validate)

    # research open-architecture run
    p_o1a_run = o1a_sub.add_parser(
        "run",
        help="Execute an O1A research analysis run over a repository",
    )
    p_o1a_run.add_argument("--manifest", required=True, help="Path to manifest.yaml")
    p_o1a_run.add_argument("--repo-id", required=True, help="Repository ID from manifest")
    p_o1a_run.add_argument("--dry-run", action="store_true", help="Perform preflight checks without execution")
    p_o1a_run.add_argument("--backend", default=None, help="Explicit classifier backend (e.g. 'reference')")
    p_o1a_run.set_defaults(func=_cmd_research_o1a_run)

    # research open-architecture run-batch
    p_o1a_batch = o1a_sub.add_parser(
        "run-batch",
        help="Execute the frozen O1A Batch 01 staged benchmark runner",
    )
    p_o1a_batch.add_argument(
        "--baseline",
        default="benchmarks/open_architecture/batch_01/baseline.yaml",
        help="Path to baseline.yaml",
    )
    p_o1a_batch.add_argument(
        "--manifest",
        default="benchmarks/open_architecture/batch_01/manifest.yaml",
        help="Path to manifest.yaml",
    )
    p_o1a_batch.add_argument(
        "--reference-dir",
        default="benchmarks/open_architecture/batch_01/reference_decisions",
        help="Path to reference decisions directory",
    )
    p_o1a_batch.add_argument(
        "--scenarios",
        default="benchmarks/open_architecture/batch_01/scenarios/scenarios.jsonl",
        help="Path to scenarios.jsonl",
    )
    p_o1a_batch.add_argument(
        "--stages",
        default="A,C",
        help="Comma-separated stages to execute (e.g. 'A,C' or 'A,B,C')",
    )
    p_o1a_batch.add_argument(
        "--backend",
        default=None,
        help="Classifier backend for Stage B (e.g. 'reference', 'anthropic')",
    )
    p_o1a_batch.add_argument(
        "--store",
        default=None,
        help="Optional SQLite database path for ResearchStore",
    )
    p_o1a_batch.add_argument(
        "--output-dir",
        default=None,
        help="Optional output directory for deterministic benchmark artifacts",
    )
    p_o1a_batch.add_argument(
        "--workspace-dir",
        default=None,
        help="Optional checkout workspace directory",
    )
    p_o1a_batch.add_argument(
        "--dry-run",
        action="store_true",
        help="Execute preflight only without running stages",
    )
    p_o1a_batch.set_defaults(func=_cmd_research_o1a_run_batch)

    # research open-architecture run-experiment
    p_o1a_exp = o1a_sub.add_parser(
        "run-experiment",
        help="Execute a research model-comparison experiment (Stage B only)",
    )
    p_o1a_exp.add_argument(
        "--experiment-id",
        default="o1a-batch-01-m1-sonnet-5-5",
        help="Experiment identifier (default: o1a-batch-01-m1-sonnet-5-5)",
    )
    p_o1a_exp.add_argument(
        "--model",
        default="claude-sonnet-5-5",
        help="Comparator model identifier (default: claude-sonnet-5-5)",
    )
    p_o1a_exp.add_argument(
        "--baseline",
        default="benchmarks/open_architecture/batch_01/baseline.yaml",
        help="Path to baseline.yaml",
    )
    p_o1a_exp.add_argument(
        "--manifest",
        default="benchmarks/open_architecture/batch_01/manifest.yaml",
        help="Path to manifest.yaml",
    )
    p_o1a_exp.add_argument(
        "--reference-dir",
        default="benchmarks/open_architecture/batch_01/reference_decisions",
        help="Path to reference decisions directory",
    )
    p_o1a_exp.add_argument(
        "--store",
        default=None,
        help="Path to SQLite database for ResearchStore",
    )
    p_o1a_exp.add_argument(
        "--output-dir",
        default=None,
        help="Output directory for experiment artifacts",
    )
    p_o1a_exp.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate configuration without executing tasks",
    )
    p_o1a_exp.set_defaults(func=_cmd_research_o1a_run_experiment)

    # research open-architecture export
    p_o1a_export = o1a_sub.add_parser(
        "export",
        help="Export a deterministic research bundle from ResearchStore",
    )
    p_o1a_export.add_argument("--bundle-dir", required=True, help="Output directory for bundle export")
    p_o1a_export.set_defaults(func=_cmd_research_o1a_export)

    # research open-architecture report
    p_o1a_report = o1a_sub.add_parser(
        "report",
        help="Generate or display an O1A research report",
    )
    p_o1a_report.add_argument("--bundle-dir", required=True, help="Path to research bundle directory")
    p_o1a_report.add_argument("--json", dest="as_json", action="store_true", help="Output report as JSON")
    p_o1a_report.set_defaults(func=_cmd_research_o1a_report)

    return parser


def _force_utf8_stdio() -> None:
    """Make stdout/stderr able to carry any character a decision contains.

    Decision text is arbitrary user content. This repo's own memory carries
    U+2192 in the imported ADR-001, ADR-005 and ADR-014 decisions, and on
    Windows the console defaults to cp1252, which cannot encode it -- so
    rendering a perfectly valid decision crashed the CLI with
    UnicodeEncodeError partway through its output (#253).

    Source-level ASCII discipline cannot fix this, because the character comes
    from the memory file rather than from mneme. Applied here in ``main`` so
    every subcommand is covered: previously only ``benchmark`` and
    ``adr import`` guarded themselves, while ``test_query`` and ``check``
    -- both of which render decision text -- did not.

    Note this differs from the Claude Code hook's ASCII-only rule. The hook
    writes into a protocol another process parses, so it constrains what it
    emits; the CLI writes for a human and instead widens what its stream can
    carry.
    """
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (ValueError, OSError):
                # Detached or already-wrapped stream: rendering degrades to
                # whatever the caller supplied, which is still better than
                # refusing to run.
                pass


def main(argv: list[str] | None = None) -> int:
    _force_utf8_stdio()
    parser = _build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
