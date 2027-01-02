# Changelog

## v0.13.0 — 2027-01-01

**Act before 2027-03-01:** the 0.12.1 exception for multi-word "no X"
constraints still ends on 2027-02-28 (UTC). Run `mneme protect legacy` to see
what would block. Notes: `docs/releases/v0.13.0.md`.


- **New: `mneme protect legacy`.** A read-only report of multi-word "no X"
  constraints, which match on any single word and block again from 2027-03-01.
  With `--repo-root` it shows the files each one would block. It flags wording
  that reads like a historical note and lists the owner's choices (ADR-036).
  It changes nothing, and #879 stays open.
- **New: `mneme protect preview`.** A read-only comparison of an edited copy of
  the decision file with the current one. It shows which files each changed
  rule starts or stops matching, and warns when rules you did not edit change
  result (ADR-036).
- **Fix: folder names no longer change which rules are checked (#902).** The
  Claude Code pre-write hook and the Agent SDK, Antigravity, Hermes and Kiro
  integrations now look up decisions by the project-relative path, as the
  session-end check does. Before, the full path was used, so the same edit could
  be blocked in one folder and allowed in another. Some multi-word rules will now
  be checked on files where they were missed before, and multi-word anti-patterns
  block there in strict mode.
- The source distribution no longer includes Mneme's own test files (#895).

## v0.12.1 — 2026-12-21

**Temporary mitigation: multi-word "no X" constraints no longer block (#890).**
A "no X" constraint matches on any single significant word of X, so strict
mode blocked benign files (#879, still open). Release notes:
`docs/releases/v0.12.1.md`.

- **Behavior change.** In `mneme check`, a match from a "no X" constraint with
  two or more significant words is reported as an advisory and does not block.
  **Genuine violations of these constraints stop blocking too.** Single-word
  constraints, typed rules and anti-patterns are unchanged.
- **Multi-word dependency names are included.** `FORBID_DEPENDENCY: left-pad`
  is imported as the constraint "no left-pad", so a match no longer blocks. A
  one-word name such as `requests` still does. Use `FORBID_LITERAL` with the
  exact import text to block a multi-word package.
- **Opt-out.** `MNEME_INTERIM_879=off` keeps the 0.12.0 blocking behavior.
- **Expiry.** The exception (ADR-035-IE-879) applies through 2027-02-28 UTC.
  Installed versions go back to blocking from 2027-03-01 without an upgrade.
- **JSON.** `mneme.check/v1` gains an optional `advisories` list. A `PASS`
  verdict with advisories is a reported match, not "nothing matched". Output
  without an advisory is unchanged.
- **Visibility.** The command line and the Claude Code hooks show advisories.
  Other integrations may not display them in this release.

## v0.12.0 — 2026-12-17

**Corrective release for a false-PASS enforcement defect, plus unreleased
governance work.** In 0.11.1 and earlier, a `MNEME_MEMORY` override could
replace the memory the walk discovered. Pointed at a permissive file, an
edit the governing memory forbids came back as a complete PASS (exit 0);
pointed at a missing file, it was permitted without evaluation. In 0.12.0 the
discovered memory always governs (#815). Release notes:
`docs/releases/v0.12.0.md`.

**Upgrade notes (behavior and compatibility changes).**

- **`MNEME_MEMORY` precedence.** The variable no longer replaces a discovered
  memory; it only fills an absence. A setup that relied on it to point at a
  different memory inside a governed repository now gets the discovered one.
- **Waiver-bearing memory and older readers.** Memory that records a waiver
  declares `decision_waivers`. `mneme-hq` 0.11.1 and earlier, and any pinned
  trusted-gate evaluator on those versions, refuse the whole document. Do not
  write waivers to memory until every authoritative reader of it, including
  the trusted-gate evaluator, runs 0.12.0 or later; an integration that fails
  open on a refused document would otherwise proceed without evaluation.
- **Library:** `GovernanceContext()` now means labels *not supplied*
  (DG1F-C2, below).
- **Optional dependency:** `mneme.open_architecture.publication` needs
  `jsonschema`, which ships in the `benchmark` extra, not the base install.

**Known limitation, not changed in this release (#853).** A Python
`FORBID_NUMERIC_ABOVE` rule whose `include_paths` also match non-Python files
makes `mneme check --input` of such a file (for example a `.ts` file)
`INCOMPLETE` with `INCOMPLETE_SOURCE_INPUT`, exit 2, in strict and warn mode.
Narrowing the rule's selector to `.py` paths alone does not fix it: also pass
`--target-path` for the checked file. A literal-rule violation in the same
check still blocks. A behavioral fix needs its own ADR-034 assessment.

**T-08 P2-first memory precedence (all integrations).** Charter Amendments A2
#809 and A2-RT #811, ADR-033 erratum #810/#811, Layer 1 freeze amendment #812.

- **A memory the walk finds now always governs.** One shared resolver
  (`mneme.integrations.memory_selection.resolve_memory`) keeps today's walk
  (nearest `.mneme/project_memory.json` at or above the start, no Git-marker
  check) and applies the D6/Q2 P2 rule: `MNEME_MEMORY` no longer replaces or
  masks a discovered memory; it only fills an absence. Every integration uses
  it, with start points unchanged. `find_memory` remains as a wrapper.
- **Notices on Claude Code only.** An ignored override, or a missing override
  with no memory found, is reported in the probed shapes: PreToolUse and
  SessionStart `additionalContext`, Stop top-level `systemMessage`; never
  beside the hook's own output (warn `defer`, exit 2, Stop feedback or block,
  SessionStart text). Verified live (#808) only for Edit and Bash
  PreToolUse, SessionStart (delivered to the agent) and Stop (delivered to
  the developer only), under H1's run conditions: Claude Code 2.1.310,
  `claude-opus-5-5`, `--permission-mode acceptEdits`, project setting
  sources, n = 1, headless (interactive for Stop). Unverified elsewhere,
  including Write and MultiEdit. Other integrations emit nothing new; the
  Agent SDK and LangChain record `selection_reason`, `selection_source` and
  `walk` in their traces.
- **ADR-033:** a `MNEME_MEMORY` beside the declared memory no longer causes
  `MEMORY_PATH_MISMATCH`. When the declared memory is missing and another
  memory is selected, the remediation now says to restore it.
- **Unchanged:** fail-open policy and exit codes for the same selected memory.

**DG1B2a canonical waiver records (recorded and explained only; no
enforcement change).** Charter #784, Layer 1 freeze amendment #785, evidence
packet #783.

- **New v2 semantic feature `decision_waivers`.** A waiver is a canonical
  record in the top-level `decision_index.waivers` array: it binds an exact
  active decision version, is scoped by non-empty required labels and
  optionally by an RFC 3339 UTC window, and records requester, approver
  (must differ), approval reference and reason. Its id is
  `wvr-` + the first 32 hex of the SHA-256 of the canonical JSON creation
  payload; loaders recompute it and refuse mismatches and duplicates.
- **Explicit authority commands only:** `mneme decision waive`,
  `mneme decision revoke-waiver` (the record is retained) and the read-only
  `mneme decision waivers [--json]`. v1 and section-less memory are refused
  with the migration message. No MCP tool, producer, hook or runtime surface
  writes waivers. Identities are recorded claims, not authenticated.
- **Resolver:** `resolve_effective` reports cause `waived` (with
  `DecisionResolution.waiver_ids` and a `waiver` trace step) only for an
  active waiver on the active version, with supplied matching labels and,
  for a time-bound waiver, a supplied `as_of` inside the window. Every other
  case leaves the decision effective. `dangling_waiver_target` and
  `waiver_version_mismatch` are non-blocking findings. Semantics id is now
  `mneme.governance-semantics/dg1b2a-1`. Resolutions of memory without
  waivers are unchanged apart from that id.
- **No authoritative consumer acts on waivers (DG1B2b is deferred).**
  Projection, `mneme check` (stdout, JSON, exit codes), hooks, CI, MCP,
  Audit, setup readiness and `protect` behave exactly as before. Only the
  NON-AUTHORITATIVE `mneme check --applicability-preview` may show
  `cause=waived`, and a waiver finding makes it report PREVIEW UNAVAILABLE.
- **Compatibility (ADR-031 §8):** memory that contains a waiver declares
  `decision_waivers`, so readers without the feature, including
  `mneme-hq` 0.11.1 and earlier and any pinned trusted-gate evaluator, refuse
  the whole document. Do not write waivers to memory read by an older binary.
  Memory without waivers is unaffected.

**DG1F-C3a resolver-result consumption by three reporting consumers (no
output change).** Charter #774, Layer 1 freeze amendment #775.

- `mneme audit`, `mneme setup` readiness and `mneme protect list` now take
  their governed decision set from the DG1 resolver result on canonical
  memory (`decision_governance.governed_runtime_decisions`: labels not
  supplied, same validated snapshot), and keep the C2 path on section-less
  memory. Every output is byte-identical (golden tests, including
  `--repo-root` evidence, setup and `protect list` error paths).
- Not converged: `github_evidence.audit_with_github_claim`, `protect
  status/validate/activate`, CI evidence-matching APIs and every enforcement
  input. This is not full ADR-031 §11 convergence.

**DG1F-C2 lifecycle-authority consolidation (preparatory; no runtime output
change).** Charter #764, Layer 1 freeze amendment #767.

- **One lifecycle authority.** `mneme.decision_index.lifecycle_governs` and
  `GOVERNING_LIFECYCLE_STATUSES` now define "only `active` governs" once.
  Projection (`PROJECTABLE_LIFECYCLE_STATUSES` is the same object), the DG1
  resolver, Audit aggregation, protection and CI evidence matching read it.
  Golden tests pin `mneme audit`, `protect list/status/validate`, readiness,
  CI evidence matching, the Audit report builder, `mneme check` (text and
  JSON, strict and warn) and the applicability preview as byte-identical;
  hook and MCP code paths are untouched. Section-less legacy
  memory keeps its exact semantics, including enforcement of superseded legacy
  decisions by `mneme check`. This is not ADR-031 §11 resolver-result
  convergence, which remains open.
- **Library change: `GovernanceContext()` now means labels *not supplied*.**
  `GovernanceContext.labels` defaults to `None`. With labels not supplied,
  `resolve_effective` conservatively includes a lifecycle-active decision that
  declares applicability (trace `applicability: context_not_supplied`,
  `applicability_evaluated=False`) instead of reporting it `not_applicable`.
  Pass `GovernanceContext(labels=())` for the previous "no labels" behavior.
  `DecisionResolution` gains `lifecycle_eligible` and `applicability_evaluated`.
  A bare string passed as `labels` is now rejected instead of being split into
  single-character labels.
  The resolver semantics id is now `mneme.governance-semantics/dg1f-c2-1`;
  `resolve_change` refuses to compare results across semantics versions. The
  `mneme check --applicability-preview` output is unchanged.

**OpenCode adapter (Experimental; S1 #824, E1 #835).**

- `mneme.integrations.opencode.bridge` plus the repository plugin
  `integrations/opencode-plugin` (0.2.0) check two OpenCode CLI tool calls
  before they mutate: `write` to a verified-new `.py` file (S1) and `edit` of
  an existing `.py` file, evaluated on the introduced delta only (E1). Both
  evaluate `FORBID_LITERAL` rules through the canonical checker; memory is
  selected by the shared resolver.
- Not covered: non-`.py` targets, overwrite of an existing file, patch
  payloads, shell, MCP tools, deletion, rename, Stop, numeric rules and
  waivers. Race resistance is `NOT_ESTABLISHED` (a target substituted between
  the check and the write can land unevaluated content) and the evidence
  claim is `none`. No support-level statement; see
  `docs/integrations/opencode.md`.

**OA-MVP publication-only profile contract (research capability; #864,
#865).**

- New `mneme.open_architecture.publication`: a fail-closed publishability
  gate for Open Architecture profiles and snapshot manifests, with packaged
  Draft 2020-12 schemas (`oa-profile.v0`, `oa-snapshot-manifest.v0`),
  canonical JSON digests and source-anchor verification. Malformed fields
  return reason codes instead of raising (#865).
- Library only: no CLI, no network, no effect on enforcement. Requires
  `jsonschema` (the `benchmark` extra). Independent validation of the
  contract is deferred and not claimed.

**Repository only (not in the package).** Offline PR architecture feedback
renderer and comment-publisher planner (AP1.1, AP1.2 stage A); INF-E1 Phase 0
offline infrastructure-plan evaluator under `validation/` (not live
enforcement); DG1-S semantic foundation staging and closeout records (#837,
#838); patched successor environments for the CM-01 harnesses and the
accepted advisory register for their frozen historical lockfiles (#869,
#872).

## v0.11.1 — 2026-12-16

**Corrective patch: a non-blocking Claude Code Stop note no longer re-prompts
the agent in a loop (#870).** No decision, retrieval or enforcement verdict
changes. See `docs/releases/v0.11.1.md`.

- **The loop.** The Stop session-delta gate sent every non-blocking note
  (degraded states, unevaluated changes, warn-mode reports) as
  `hookSpecificOutput.additionalContext`, which continues the turn. An
  unchanged note therefore re-prompted the agent on every Stop until Claude
  Code cut the turn off.
- **Now bounded.** A note can continue the turn at most twice per session,
  never twice for the same text, and never on a `stop_hook_active` turn.
  After that, or if the budget state cannot be read or written, the note is
  shown to the user only (`systemMessage`). ADR-021 is amended to match.
- **Unchanged:** strict-mode blocking verdicts still return `decision: block`,
  including on `stop_hook_active` turns.

## v0.11.0 — 2026-11-07

**Decision governance semantics (ADR-031 DG1), the `FORBID_NUMERIC_ABOVE`
numeric rule (ADR-034), opt-in fail-closed availability (ADR-033) and
enforcement-trust fixes.** This release contains behavior changes; see
`docs/releases/v0.11.0.md` for the full list and upgrade notes.

**Opt-in fail-closed availability (ADR-033 C2a/C2b)**

- **New `mneme availability status | authorize | revoke`.** A repository can
  opt in to refusing Claude Code direct writes (`Edit`, `Write`,
  `MultiEdit`) when the check cannot run or cannot be trusted. The opt-in is
  `.mneme/availability.json`, and it counts only when the live default branch
  of `origin` holds a reviewed authorization event for it. `authorize` and
  `revoke` write the declaration and never commit. See
  `docs/integrations/claude-code.md`.
- **Without a declaration, hook behavior is byte-identical** and no verifier
  runs.
- **Known limitation (Architecture A):** deleting the local declaration can
  silently disable opt-in fail-closed protection. An unverifiable baseline
  (for example a DNS failure) still lets the edit proceed; the hook then
  emits a PreToolUse `additionalContext` notice saying the edit was not
  covered by fail-closed availability enforcement. That notice is not
  evidence that a file changed.

**Enforcement-trust fixes**

- **Only coherent `mneme check` verdicts are trusted (#260).** The hook (and
  the Agent SDK and LangChain consumers) now trust a payload only when its
  mode, violation shape, aggregate verdict and exit code agree. An
  incoherent result fails open with a diagnostic naming the contradiction.
- **Relative tool paths resolve against the event `cwd` for change
  materialization (#571).** Previously the current-file snapshot was read
  relative to the host process cwd, which could silently skip a forbidden
  edit, produce a false PASS, or blame pre-existing violations on an
  unrelated write. Affects the Claude Code, Agent SDK, LangChain, Kiro,
  Antigravity and Hermes paths.
- **`mneme adr import` schema errors** are reported as actionable errors
  instead of a traceback, with canonical memory unchanged.

**`FORBID_NUMERIC_ABOVE`: numeric rule (ADR-034)**

- **New typed rule.** `FORBID_NUMERIC_ABOVE` declares an inclusive upper
  bound on a Python module-level symbol and/or a positional argument of
  direct calls. It is decided by the new
  `mneme check --source-file <file.py>` complete-source audit, and by
  `--proposed-new-file` for a Claude Code `Write` of a new `.py` file (G2-1,
  below). Every other input reports it `MATCHER_UNEVALUATED` /
  `INCOMPLETE_SOURCE_INPUT`, never PASS. See
  `docs/integrations/adr-import.md`.
- **Pre-write check for new-file `Write` (G2-1), no support claim.** A Claude
  Code `PreToolUse` `Write` to a verified-absent `.py` target in an existing
  directory is checked as complete proposed source. Edits, existing-file
  writes and other surfaces are unchanged. Independent validation of this
  path has not passed, so no enforcement claim is made for it.
- **Matcher corrections.** `--input` without `--target-path` never returns a
  clean numeric result (F-1); function-source call sites resolve by lexical
  scope (D2); dynamic writes to the governed symbol (`globals()[...]`,
  `setattr`, star imports and similar) make the symbol source
  `AMBIGUOUS_BINDING` instead of a clean PASS (S1, F-G1-1).
- **Hook evidence attribution (§7b, §7c).** The validation-only
  `mneme.hook_evidence/v1` record attributes relevant enforcement per rule
  and names literal-rule refusals; it is inert unless
  `MNEME_HOOK_EVIDENCE_LOG` is set.
- **Persistence.** The type is stored only under `mneme.decision-index/v2`
  with the `numeric_upper_bound_rule` semantic feature. Older Mneme versions
  refuse such memory; v1 and section-less memory cannot carry the type.
- **`mneme.check/v1` additions.** Additive per-rule matcher fields on numeric
  traces, numeric violation details and a top-level `subject` record.
  Payloads and exit codes for checks without numeric rules are
  byte-identical.
- **Behavior change for mixed results (M-a).** When a check is incomplete
  only because numeric rules are unevaluated, the Claude Code hook, the Agent
  SDK and LangChain now keep a trusted violation actionable (deny in strict
  mode) instead of failing open. Incomplete payloads without numeric records
  keep their previous behavior.
- **`ConflictDetector`.** `evaluate()` reports numeric rules in a new
  `noncoverage` list (and `PipelineResult.noncoverage`) without changing
  `evaluation_complete`; `detect()` raises `NumericRuleNoncoverageError` for
  decision sets containing numeric rules.

**Decision governance semantics (ADR-031, DG1)**

### Behavior change

- **ADR `date` is no longer precedence authority (DG1P).** Two accepted ADRs
  in the same exact scope with the same priority used to be resolved by the
  newer `date`. They are now an active-active contradiction unless one
  explicitly `supersedes` the other or has a higher priority. Date records
  when an ADR was written, not which decision governs (ADR-031 §2).
  - `mneme adr import` reports the scope as a contradiction: dry-run exits 1,
    and `--apply` refuses unless `--approve-conflicts`, which skips that
    scope.
  - Decisions that are already canonical in such a scope are never
    deactivated or rewritten by re-import; the scope is left exactly as it
    is.
  - The Decision MCP `--adr-dir` view and `compile_adrs` raise
    `ADRPrecedenceError` (fail closed) for such a corpus.
  - The lifecycle analyzer reports `ACTIVE_CONTRADICTION` instead of
    `SILENT_PRECEDENCE_ELIMINATION` for a date-only tie.
  - **Upgrade:** add an explicit `supersedes` link, or give one ADR a higher
    priority. Different scopes and broader/narrower scopes still coexist.

### Additions (no verdict changes)

- **Actionable refusal for free-text decision sources.** `mneme decision-index
  migrate` still refuses a legacy `decisions[]` row whose `source` is a
  free-text note (it has no canonical provenance form, ADR-030 §12), and
  still writes nothing. The refusal now names the lossless route: move the
  decision into an ADR file that records the note, remove its row, re-run the
  migration, then `mneme adr import` the file. A new gate regression test
  (`tests/test_legacy_memory_compatibility.py`) pins the upgrade path for a
  repository written by 0.9.x: its memory stays readable, writers point to the
  migration preview, lossy rows are refused with a route forward, and the
  route migrates with byte-identical repeat imports. Found on mnemehq-site,
  whose governance CI stopped working on the 0.10.0 upgrade.

- **Canonical evidence identity (DG1E).** `mneme check --json` adds
  `rule_id` and `decision_version_id` to every `applicability[]` and typed
  `violations[]` entry (`mneme.check/v1` is unchanged; keys are additive).
  `decision_version_id` is set only for decisions loaded from the persisted
  Decision Index.
- **One rule-ID format everywhere.** The Decision MCP `--adr-dir` view now
  serves content-derived ADR-030 rule IDs (`<decision_id>:<RULE_TYPE>:<32
  hex>`) instead of positional `<decision_id>:<RULE_TYPE>:<index>` IDs, and
  rejects a decision that declares the same rule twice.
- **Governance library (DG1C, DG1D).** `mneme.decision_governance` adds
  `resolve_effective` (which decisions govern, with an explanation trace and
  integrity findings), `evidence_identity_of`, and `resolve_change` (the
  governance delta between two supplied memory snapshots). Nothing in
  retrieval or enforcement consumes them yet.
- **Decision applicability and `mneme.decision-index/v2` (DG1B1).** A
  canonical decision may declare optional exact project-local
  `required_labels` (governance applicability, never retrieval metadata and
  never ADR-020 rule applicability). `resolve_effective` gains a deterministic
  `not_applicable` cause, evaluated only after lifecycle eligibility;
  `resolve_change` reports `governed_scope_changed`. No runtime consumer
  changes which decisions it enforces yet (DG1F); waivers remain gated (DG1B2).
  - **Migration:** `mneme decision-index migrate --to-v2` explicitly upgrades
    canonical v1 memory (a no-op once v2, and never implicit); section-less
    migration and newly created memory now produce v2 directly. The upgrade is
    lossless or refuses, and migrating a v1 document grants no decision any
    applicability, so every decision stays globally eligible.
  - **Namespaced `extensions` (ADR-031 §8a).** The v2 `extensions` object now
    enforces its key namespace: keys are dotted lowercase ASCII namespaces,
    reverse-DNS with at least three segments for producers, with two-segment
    keys reserved to the `mneme` root. Validation is syntactic only; it does
    not authenticate ownership. The object stays optional and strictly
    non-semantic.
  - **Compatibility (ADR-031 §8).** Binaries at or below `0.10.x` cannot read
    `mneme.decision-index/v2` memory: they refuse a v2 document at load instead
    of misresolving it. Do not open v2 memory with an older binary.

**Claude Code direct-write memory selection (T-08 slice 1)**

### Behavior change

- **Direct-write memory discovery starts at the edited file.** For Claude
  Code direct-file mutations (`Edit`, `Write`, `MultiEdit`), Mneme now starts
  decision-memory discovery at the edited file's resolved directory (a
  relative path is resolved against the session `cwd` and a symlink is
  followed) rather than the session's working directory. Existing
  memory-discovery precedence remains unchanged. This closes the
  live-confirmed T-08 case in which a session started in a sibling
  repository had a forbidden edit to a protected repository checked against
  the sibling's memory and silently permitted (see the
  [T-08 evidence record](docs/validation/dg1f-t08-cwd-memory-selection-2026-10-15.md)).
  It does not resolve every repository-identity bypass: `MNEME_MEMORY`
  overrides, nested-memory shadowing and the parent-directory fallback can
  still select memory from outside the edited repository, and remain
  deferred (charter D4–D6).
  - **Narrowing:** a session rooted in a protected repository no longer
    applies that repository's rules to edits of files in other repositories
    or of files outside any memory. Those edits are checked against the
    memory discovered from their own directory, or none. If you relied on the
    session `cwd` to block cross-repository edits, add a memory to the other
    repository.
  - **Unchanged:** `MNEME_MEMORY` still takes precedence when set; the search
    still selects the nearest memory walking up (including parent directories
    outside a repository); an edit with no file path still searches from the
    session `cwd`. The Bash preflight, SessionStart and Stop boundaries, the
    `mneme check` CLI and `mneme.check/v1`, and other integrations are
    unchanged. See the
    [slice-1 charter](docs/plans/2026-10-15-t08-target-path-memory-resolution-charter.md)
    for the deferred items.

**Other additions**

- **`mneme check --applicability-preview LABEL` (DG1F-C1a).** Opt-in,
  repeatable, report-only: renders per-decision effective status on stderr
  marked `NON-AUTHORITATIVE`. Stdout, the JSON verdict and exit codes are
  unchanged.
- **Faster `mneme check` startup.** Modules used only by other subcommands
  are imported lazily, which shortens every hook-triggered check. Behavior
  is unchanged.

## Install

```bash
pip install "mneme-hq[mcp]==0.11.0"
```

---

## v0.10.0 — 2026-10-07

**Canonical Decision Index persistence (ADR-030 D1)**

The persisted `decision_index` section of `project_memory.json` is now the
authoritative decision record, with immutable decision versions,
content-derived identity, and stable rule lineage; `decisions[]` becomes a
derived compatibility snapshot. Existing memory is never converted
implicitly. This release contains breaking and compatibility changes; see
`docs/releases/v0.10.0.md` for full detail and upgrade steps.

### Breaking and compatibility changes

- **Lifecycle conformance.** After migration, only `active` decisions take
  part in Layer 1. Legacy `superseded`, `deprecated`, and `inactive`
  decisions are retained canonically but no longer take part in retrieval,
  enforcement (including their typed rules), `ConflictDetector`, benchmark
  runtime sets, or the Architecture Audit decision set. Audit tier
  percentages are unchanged; `total_decisions` and the per-decision list
  drop those entries.
- **Rule-ID value change.** `rule_id` and `derived_rule_ids` values change
  from positional IDs (`<decision_id>:<RULE_TYPE>:<index>`) to stable
  content-derived IDs (`<decision_id>:<RULE_TYPE>:<32 hex>`). Field names and
  ordering are unchanged, both formats are never emitted together, and the
  old positional ID is `<decision_id>:<RULE_TYPE>:<sequence>`.
- **EventCatalog canonical apply retired.** `eventcatalog import --apply`
  refuses canonical memory. Because `init`/`setup` now create canonical
  memory, it is unavailable for every new project. Preview remains
  available; existing section-less projects may keep the legacy apply path
  during the compatibility window.
- **Migration limitation.** Memory containing legacy EventCatalog-imported
  decisions, or other `decisions[]` metadata the canonical index cannot
  represent, cannot migrate in this release and stays on the section-less
  compatibility path. Migration is lossless or it refuses.
- **Older binaries.** `mneme-hq` 0.9.2 and earlier write `decisions[]`
  directly through legacy writers, which makes a migrated file fail to load.
  Migrated memory must not be used with those binaries. No in-file version
  marker exists.
- **New command.** `mneme decision-index migrate --memory <path>` previews
  the migration and `--apply` writes it. It is the only way to convert
  existing memory.
- **Decision MCP requires canonical memory.** `mneme decision-mcp` refuses to
  start on section-less memory and directs the user to preview, then apply,
  the migration. The pre-D1 proposal-store-only startup mode is gone.
  `mneme adr import --apply` and `mneme decision accept` likewise refuse
  section-less memory with the same guidance.
- **Additive MCP fields.** Canonical records gain `version_id`,
  `decision_version_id`, and `content_digest`; rule payloads gain
  `decision_version_id` and `sequence`; `source_evidence` may gain
  `source_revision` and `observed_at`. Existing fields and the six-tool
  inventory are unchanged.
- **New projects are canonical.** `mneme init` and `mneme setup` create
  memory with an empty `decision_index`; existing files are never converted
  implicitly. `init --force` still resets the file, now to canonical memory.

### Added

- `mneme decision-index migrate` (preview by default, `--apply` writes).
- Immutable ADR version evolution: on canonical memory,
  `adr import --apply --update-existing` creates or reuses an immutable
  version instead of overwriting, with cross-id supersession.
- Protection continuity across ADR edits, with explicit
  `--preserve-protection` / `--release-protection` options; an edit that
  would silently drop a protection binding fails closed.
- `adr import --expected-predecessor ADR-ID=VERSION_ID` for exact retries of
  an earlier `--update-existing` apply.
- Canonical writers for `protect activate` and `add_decision` (identity
  `["cli-add", <id>]`; exact retry is a no-op).
- `mneme research open-architecture`: research-only O1A benchmark harness,
  outside the decision, enforcement, and Audit surfaces.

### Fixed

- `adr import --apply --approve-conflicts` now imports every non-conflicting
  scope and skips each conflicting scope; previously it wrote zero decisions
  on any active-active tie.

### Unchanged

- Retrieval ranking, `DecisionRetriever`, `ConflictDetector`, and typed-rule
  enforcement semantics for `active` decisions; real-corpus parity is pinned
  before and after migration.
- `mneme.audit/v1`, the six Decision MCP tools, and the ADR-027 authority
  boundary.

## Install

```bash
pip install "mneme-hq[mcp]==0.10.0"
```

---

## v0.9.2 — 2026-09-21

**Complete Decision MCP input-schema documentation**

This patch release improves agent reliability by documenting every exposed
Decision MCP input parameter and nested candidate/provenance field. It does
not change the six-tool capability surface, authority boundaries, proposal
semantics, retrieval behavior, enforcement, or the Architecture Audit
contract.

### Improved

- Added JSON Schema descriptions for every parameter on
  `decision.propose`, `decision.propose_batch`, `decision.get`,
  `decision.search`, `decision.applicable_to`, and `decision.trace`.
- Documented candidate fields and batch `shared_provenance` precedence,
  including when to use the single-candidate or batch proposal tool.
- Documented `decision.search` query behavior, exact metadata filters,
  record-domain scoping, and AND combination semantics.
- Added routing guidance among `decision.get`, `decision.search`, and
  `decision.trace`.
- Clarified that `decision.applicable_to` returns empty match lists when both
  context inputs are omitted or empty.
- Added live `tools/list` schema assertions that prevent parameter-description
  coverage from regressing.

### Compatibility

- No runtime or protocol behavior changes.
- The six frozen Decision MCP tools and their authority annotations are
  unchanged.
- Proposal acceptance, rejection, activation, supersession, enforcement, and
  trusted evidence remain outside the MCP authority boundary.
- `mneme.audit/v1` is unchanged.

## Install

```bash
pip install "mneme-hq[mcp]==0.9.2"
```

---

## v0.9.1 — 2026-09-15

**MCP Registry discovery metadata for the Decision MCP server**

This patch release adds the public package metadata required to register Mneme's local Decision MCP server with the official MCP Registry. It does not change the six MCP tools, authority semantics, retrieval, enforcement, or the Architecture Audit contract.

### Added

- Root `server.json` describing `io.github.MnemeHQ/mneme`, the `mneme-hq` PyPI distribution, local stdio transport, and the `uvx` launch path for the optional `mcp` extra.
- MCP Registry PyPI ownership marker in the package README.
- Contract tests that keep Registry identity, package identity, launch metadata, and version synchronized with `pyproject.toml`.

### Compatibility

- No runtime or protocol behavior changes.
- The six frozen Decision MCP tools are unchanged.
- Proposal acceptance, rejection, activation, supersession, enforcement, and trusted evidence remain outside the MCP authority boundary.
- `mneme.audit/v1` is unchanged.

## Install

```bash
pip install "mneme-hq[mcp]==0.9.1"
```

---

## v0.9.0 — 2026-09-15

**Decision MCP transport, decision authority CLI, and the first published decision proposal surface**

This release publishes the MCP and decision workflow work since v0.8.0: the
OSS Decision Index kernel parity boundary (ADR-023 D0 proof), the decision
proposal foundation, the Decision Index MCP transport (ADR-027 D2B), the
decision authority service, and the decision authority CLI. Retrieval
ranking, `ConflictDetector`, typed-rule enforcement semantics, and the
frozen benchmark behavior are unchanged; `mneme.audit/v1` is unchanged.

### Added

- **`mneme decision-mcp`** — local stdio MCP server exposing the frozen
  six-tool decision surface (`decision.propose`, `decision.propose_batch`,
  `decision.get`, `decision.search`, `decision.applicable_to`,
  `decision.trace`). Non-authoritative proposals only; acceptance is a
  separate Mneme authority surface. Install the `mcp` extra
  (`pip install "mneme-hq[mcp]"`) to use it.
- **`mneme decision`** — decision proposal inspection and human authority
  actions (`proposals | show | accept | reject`), a thin adapter over the
  Core `DecisionAuthorityService`; `accept`/`reject` are explicit human
  authority actions, never producer/MCP capabilities.
- **Decision proposal foundation** — proposal records, stores, and
  provenance; proposals are non-authoritative until accepted through the
  human authority CLI.
- **OSS Decision Index kernel parity boundary** (ADR-023 D0 proof) —
  canonical decision index and consumer reads.

### Documentation

- ADR-027 accepted: Decision MCP proposal-ingestion and authority
  boundary.
- ADR-023 accepted after the D0 parity proof.

### Compatibility

- No changes to retrieval ranking, `DecisionRetriever`, `ConflictDetector`,
  existing typed-rule semantics, or the frozen enforcement benchmark.
- `mneme.audit/v1` unchanged.
- New optional dependency group `mcp` (`mcp>=2.2.0,<3`) — required only
  for `mneme decision-mcp`; all other CLI surfaces are unaffected.

## Install

```bash
pipx install "mneme-hq==0.9.0"
```

---

## v0.8.0 — 2026-09-13

**Decision Index boundary, semantic Audit tiers, declared test evidence, and the first public intent API**

This release contains all Core work since v0.7.0: the Canonical Decision
Index boundary (ADR-023), declared test-evidence ingestion (ADR-024),
trusted-execution-attestation design (ADR-025), semantic Audit tier
semantics (ADR-026), the Decision MCP proposal-ingestion boundary
(ADR-027, documentation), and the public decision-intent assessment API
(ADR-028, `assess_decision_intent()`). Retrieval ranking, `ConflictDetector`,
typed-rule enforcement semantics, and the frozen benchmark behavior are
unchanged.

### Added

- Public decision-intent assessment API (ADR-028):
  `mneme.enforcer.assess_decision_intent(text)` exposes ADR-026's text
  intent question as a supported, deterministic, side-effect-free boundary
  for external consumers such as the Architecture Audit backend, returning
  only the authoritative precedence-aware verdict (prescriptive /
  advisory / neutral) — raw lexical-marker details stay private, and
  unsupported imports of the private `_is_prescriptive_text` /
  `_is_advisory_text` helpers are no longer needed. Text-only by
  construction (structure invariance); installed typed-rule enforcement
  precedence is untouched.
- Declared test-evidence ingestion for the Architecture Audit (ADR-024,
  passive): a decision record may declare explicit `test_evidence` entries
  linking it to a test that enforces it. Ordinary `mneme audit` is
  PASSIVE — it executes no repository-controlled code (no pytest, no
  conftest, no plugins) — and validates declared linkages passively
  (well-formed unambiguous pytest selector, exact repository HEAD SHA
  pin, existing test file). A declared linkage annotates evidence
  sources as `test:declared:<selector>` but never protects: the VERIFIED
  state requires a trusted verification producer (CI-produced exact-SHA +
  exact-selector ingestion — next task). Guidance is never upgraded; every
  failure mode (missing selector, stale or unavailable SHA, ambiguous
  mapping, malformed declaration) fails closed with a deterministic
  diagnostic. `mneme.audit/v1` unchanged.
- Published-package release smoke workflow (artifact-smoke battery):
  after every successful Publish-to-PyPI run for a `v*` tag, the published
  bytes are validated from a clean pipx install — never a source checkout.
- Published-package smoke evidence for v0.7.0 recorded in-repo.

### Fixed

- P1.2 Architecture Audit tier semantics (ADR-026, renumbered from a
  colliding ADR-023 id): intent is now judged
  from the decision text (prescriptive vs advisory language) instead of
  record shape, so byte-identical decision text no longer changes tier
  when an unrelated structured constraint is added, and deterministic
  architectural requirements without structured fields no longer fall to
  Guidance. Advisory wording outranks prescriptive markers, so qualified
  prose ("we should never use SQLite") stays Guidance even when it also
  contains `must`, `never`, or `enforce`; an installed typed rule still
  protects regardless of advisory prose (enforcement precedence).
  `Identified Mneme Potential` is now
  (Mneme-ready + Requires modelling) / protection-relevant — decisions
  deterministically enforceable in principle, not only records
  immediately expressible by existing rule types.
  `mneme.audit/v1`, Protect behavior, and enforcement/refusal semantics
  are unchanged. Human-facing `mneme audit` output now presents
  Current Protection and Protection Gap (the compat-identical
  Identified Mneme Potential metric is no longer shown as an independent
  headline; the JSON field is retained for compatibility).

### Documentation

- ADR-023: Canonical Decision Index and runtime-projection boundary —
  repository documentation is a first-class decision source, with the
  runtime decision index as a Layer-1 projection (parity-pinned).
- ADR-025: Trusted test-execution attestation — the design for the
  trusted CI verification producer that upgrades declared test evidence
  (design only; not implemented in this release).
- ADR-027: Decision MCP proposal-ingestion and authority boundary —
  defines how Decision MCP proposals may be ingested and where authority
  lies (documentation only; no MCP implementation in this release).
- ADR-028: Public decision-intent assessment API (above).
- README Architecture Audit callout highlighted in the intro.

### Maintenance

- Test battery policy formalized (`scripts/run_test_battery.py`):
  `gate` / `main` / `release` / `artifact-smoke` / `benchmark` with an
  anti-aging manifest invariant, wired into CI workflows and the
  protected-main ruleset.

---

## v0.7.0 — 2026-09-07

**Architecture Audit, Audit→Setup activation, and per-decision protection — first PyPI release of the full loop**

This is the first published package release containing the complete
`Audit → Setup → Protect` journey: the P1.2 Architecture Protection Audit,
`mneme setup` with activation state, Audit-reference setup pairing, and
per-decision protection activation. No retrieval, enforcement-engine, or
frozen-benchmark semantics change.

### Added

- `mneme audit` — P1.2 Architecture Protection Audit. Classifies every
  decision in `project_memory.json` into Protected / Mneme-ready /
  Requires modelling / Guidance, optionally scans the repository for
  verified CI enforcement evidence (`--repo-root`), and writes a
  versioned `mneme.audit/v1` JSON report via `--json`. Findings are
  deterministic and reproducible.
- `mneme setup` — installs Mneme in **setup mode** (M1.3a): context
  injection and non-blocking checks only, never enforcement. Persists
  activation state (`mneme.setup/v1`) in `project_memory.json`, records
  git context, detects installed coding-agent integrations read-only
  (detects, never configures), and prints a readiness view that is a
  thin view over the canonical P1.2 protection assessment. Idempotent;
  existing projects are preserved; enforcement stays `not_enabled`.
- Audit-reference setup support (M1.3b) — `mneme setup --audit-ref
  <reference>` resolves an opaque, scoped, expiring Architecture Audit
  setup reference **before any local write** (fail-closed on invalid,
  expired, mismatched, or unreachable references), records baseline
  provenance, and reports setup completion back to the Audit service
  (idempotent, with automatic retry on the next setup run).
- `mneme protect list|status|validate|activate` — per-decision
  protection activation (M1.4): lists Mneme-ready candidates,
  deterministically validates a proposed protection against the existing
  enforcement engine (no writes, no model), explicitly activates it for
  one decision, and verifies via independent canonical re-assessment.
  Activation is explicit and idempotent; requesting activation without
  observable enforcement evidence never reports Protected and never
  moves Current Protection by itself.
- EventCatalog ADR ingestion (retrieval-only) — EventCatalog documents
  can feed the decision corpus.

### Fixed

- Strict `Pipeline` verdict precedence: UNKNOWN applicability now takes
  precedence over conflicts, so an out-of-scope conflict can no longer
  mask an unknown-applicability failure.
- Static PyPI Python badge replaces the broken dynamic badge.

### Validation / Research

- Enforcement-quality benchmark results recorded in-repo.
- Claude Managed Agents M0 capability study remains evidence only.

### Maintenance

- CI: pull-request + squash-only enforcement on `main` (GitHub ruleset
  plus local pre-push guard).
- Docs: five-minute quickstart; README Architecture Audit section.

### Compatibility

- No changes to retrieval ranking, `DecisionRetriever`,
  `ConflictDetector`, existing typed-rule semantics, or the frozen
  enforcement benchmark. `mneme setup` and `mneme protect` are additive
  CLI surface over the existing engine.

---

## v0.6.0 — 2026-08-28

**Governability API, Kiro CLI v3, LangChain/LangGraph, and ADR lifecycle analysis**

### Added
- The authoritative `GovernabilityAssessment` and `assess_governability()`
  core API. It classifies decisions as `enforceable`, `partial`, or
  `guidance`, providing the canonical governability result for integrations
  such as the Architecture Audit Workspace.
- Native Kiro CLI 3.0 / v3 pre-write enforcement. The integration is
  live-verified against the v3 engine and gates Kiro native file writes before
  they reach disk.
- LangChain / LangGraph middleware integration (`mneme.integrations.langchain`)
  for retrieved-context injection and pre-tool enforcement. Sync, async, and
  embedded-subgraph paths are validated against pinned LangChain and LangGraph
  versions.
- Hermes Agent integration (`mneme.integrations.hermes`) for context injection
  and pre-tool enforcement on its supported mutation surfaces. This integration
  remains **Experimental**: Hermes has no blocking Stop-equivalent backstop.
- Read-only ADR lifecycle reconciliation through `mneme check --adr-dir`.
  It reports `DANGLING_SUPERSEDES`, `ORPHAN_SUPERSEDED`,
  `ACTIVE_CONTRADICTION`, `SILENT_PRECEDENCE_ELIMINATION`, and
  `LEDGER_STATUS_MISMATCH`; findings are warn-only and do not alter retrieval
  or enforcement behavior.

### Validation / Research

- Claude Managed Agents M0 capability study recorded as **PARTIAL**. Known
  incompatibilities mean it is evidence only, not a supported integration.

### Packaging / Docs

- Package metadata and README now position Mneme as architectural drift
  prevention for the agentic AI SDLC.
- Added the optional `mneme-hq[langchain]` dependency group for the LangChain /
  LangGraph integration.

### Maintenance

- Added PR execution-provenance checks and refreshed GitHub issue and pull
  request templates.

### Compatibility

- No intended changes to retrieval ranking, `DecisionRetriever`,
  `ConflictDetector`, existing typed-rule semantics, or the frozen enforcement
  benchmark.

---

## v0.5.2 — 2026-08-24

**Enforcement quality benchmark, phrase-sequence matcher fix, Codex CLI integration**

### Added

- Enforcement-quality benchmark suite with partitioned FPR reporting (charter #318, #319, #320). Benchmark scenarios cover legacy anti-patterns, typed literals, and introduced-delta enforcement; false-positive rates tracked per rule class.
- Codex CLI enforcement integration (PreToolUse gate + Stop session audit) (#321). Reuses `mneme check` semantics; hook evaluates proposed tool calls and audits session deltas.
- Claude Agent SDK integration (`mneme.integrations.agent_sdk`). Reuses the
  existing retrieval and enforcement semantics: relevant decisions are
  injected before agent work via `UserPromptSubmit`, and proposed
  Write/Edit/MultiEdit calls are evaluated by `mneme check` before
  execution via `PreToolUse`, returning allow/deny with Mneme's reason.
  Warn-mode and unevaluated outcomes are surfaced as visible context, never
  silently converted to PASS. A runnable governed-loop demo lives under
  `examples/claude-agent-sdk/`.
- Typed ADR enforcement with `FORBID_LITERAL`. ADR import now persists
  explicit typed rules, `mneme check` applies them independently of retrieval
  score, and human/JSON output identifies the rule type.
- Retrieval-only import diagnostics for active ADRs that yield zero
  mechanically enforceable rules.
- Explicit path applicability for typed rules. Structured ADR directives can
  persist `include_paths` and `exclude_paths`; enforcement, conflict detection,
  context output, and the Claude Code hook share deterministic, case-sensitive
  selector semantics and emit per-rule applicability traces.
- `mneme check --target-path` for checking temporary/materialized content
  against the path of the artifact that will actually be changed. Unknown
  scoped applicability is an operational failure in the CLI and an explicit
  fail-open diagnostic in integrations.

### Fixed

- **Phrase-sequence matching for multi-term legacy anti-patterns** (ADR-017 amendment, #317). The legacy matcher previously treated any single term from a descriptive phrase as the whole rule, causing false positives on benign prose (e.g., ADR-003 content containing "governance", "open", "without"). Now matches the full phrase sequence, eliminating the dogfood false-positive on site governance content.

### Compatibility

- Existing `constraints` and `anti_patterns` retain their current matching and severity behavior. Memory files without `rules` continue to load unchanged.
- Existing scalar typed rules remain global. Selector fields are additive and the check JSON schema remains `mneme.check/v1` with additive fields.

---

## v0.5.1 — 2026-08-06

**Claude Code hook reliability: trusted verdicts, warn-mode feedback, `replace_all`**

Fixes four defects in the Claude Code `PreToolUse` hook. No retrieval or
enforcement semantics change; the deterministic mechanism is untouched.

### Added

- `mneme check --json` — emits a versioned, machine-readable verdict payload
  (`schema`, `verdict`, `mode`, `violations`, `freshness`) as the only stdout
  content. Exit codes are unchanged. Consumers should trust the payload's
  verdict rather than the exit code, and fail open on anything unparseable.

### Fixed

- **The hook could hard-block on a crash.** It converted every non-zero child
  exit into exit 2 (block). Because `mneme check --mode strict` returns 1 for a
  WARN verdict and Python also returns 1 for an uncaught exception, a malformed
  memory file or a CLI crash was indistinguishable from a violation and blocked
  the edit. The hook now blocks only on a parsed verdict and fails open
  otherwise, matching the documented guarantee.
- **Warn mode surfaced nothing.** It wrote to stderr and exited 0, and Claude
  Code discards stderr from a hook that exits 0. Warn mode now emits a
  `PreToolUse` JSON payload with `permissionDecision: "defer"` and the
  violation detail as the reason. `defer` is deliberate: `allow` would
  auto-approve the tool call and bypass the user's normal permission prompt, so
  a warning mode must never use it.
- **`replace_all` was ignored.** `Edit` and `MultiEdit` always materialized a
  single replacement, so when Claude Code was about to replace every
  occurrence, the checked content was not the content that would land on disk
  and violations introduced by the second or later occurrence went unseen.
- **The child CLI could be a different install than the hook.**
  `sys.executable -m mneme` resolved against the child's `sys.path`, which can
  be an older mneme that rejects `--json` — the hook would then fail open on
  every edit with enforcement silently inactive. The child now inherits a
  `PYTHONPATH` pinned to the hook's own package root, and a stale runtime
  produces an explicit "enforcement is inactive" warning instead of silence.

---

## v0.5.0 — 2026-07-03

**Directory-ready Claude Code plugin, `mneme init`, and PyPI metadata realignment**

First minor release since v0.4.0. It ships new backwards-compatible,
user-facing capabilities — a project scaffolder and a directory-ready Claude
Code plugin — and folds in the v0.4.1 / v0.4.2 hook-reliability fixes that were
tagged on GitHub but never reflected in the published PyPI package metadata
(before v0.5.0, PyPI served only `0.4.0`). No `DecisionRetriever`,
`ConflictDetector`, retrieval, or enforcement semantics change.

The two artifacts are separate. The `mneme-hq` **PyPI package** provides the
`mneme` and `mneme-hook` runtime console commands. The **Claude Code plugin**
under `integrations/claude-code-plugin/` is a directory of plugin files that
*drives* those commands. Installing the PyPI package does **not** install or
enable the plugin, and vice versa — the plugin is loaded by Claude Code (via
`--plugin-dir` or a marketplace) and expects `mneme` / `mneme-hook` already on
`PATH`.

### Added

- `mneme init` subcommand — scaffolds a valid, empty, neutral
  `project_memory.json` (default `.mneme/project_memory.json`). Writes a
  minimal skeleton (`meta` + empty `items` / `examples` / `decisions`) that
  round-trips through `MemoryStore.load()` and passes `mneme check` with
  nothing to enforce. No seeded decisions (every decision is enforceable, so
  sample content would create phantom rules). Refuses to overwrite an existing
  file unless `--force` is given; `--path` overrides the output location.
- Directory-ready Claude Code plugin under `integrations/claude-code-plugin/` —
  bundles the enforcement hook, the `mneme` skill, and four namespaced slash
  commands (`/mneme:context`, `/mneme:check`, `/mneme:record`,
  `/mneme:review`) into a single directory that Claude Code can load with
  `--plugin-dir` (or via a marketplace). It depends on the `mneme` /
  `mneme-hook` commands from the `mneme-hq` package being on `PATH`; installing
  the package does not install the plugin. The plugin manifest
  (`.claude-plugin/plugin.json`) declares manifest version `0.1.0` — correct for
  its first directory release, and versioned independently of the `mneme-hq`
  package version — and a `mode` userConfig option (`strict` | `warn`, default
  `strict`). The plugin has not yet been publicly submitted to a marketplace.
- Direct exec-form invocation of `mneme-hook` in the plugin hook config
  (`{ "type": "command", "command": "mneme-hook", "args": [] }`) — no shell
  string, no wrapper script, no interpreter probing. Claude Code resolves
  `mneme-hook` on `PATH` and spawns it directly, so the hook is
  platform-independent by construction.
- Enforcement-mode resolution for the Claude Code adapter (`resolve_mode()`
  in `mneme/integrations/claude_code/hook.py`) with precedence
  `MNEME_HOOK_MODE` > `CLAUDE_PLUGIN_OPTION_MODE` > `strict`. The plugin's
  `mode` userConfig value reaches the hook subprocess as
  `CLAUDE_PLUGIN_OPTION_MODE`; an explicit `MNEME_HOOK_MODE` overrides it.
  Mode resolution stays inside the Claude Code adapter.
- Strict fallback for invalid mode values — an unrecognized value in either
  variable resolves to `strict`, so a typo can never silently disable
  enforcement. A set-but-invalid explicit override does not fall through to the
  plugin option; values are case- and whitespace-tolerant.

### Fixed

- Realigned the published package with the v0.4.1 / v0.4.2 hook-reliability
  fixes. Both were tagged on GitHub, but the fixes never reached the PyPI
  package metadata — before v0.5.0, PyPI served only `0.4.0`, which has the
  exit-code propagation bug (a failed check could exit `0` and let a violating
  edit through in strict mode). Publishing `0.5.0` makes `pip install mneme-hq`
  deliver the reliable hook for the first time. The underlying fixes:
  - `mneme/__main__.py` so `python -m mneme` dispatches and
    `sys.exit(main())` propagates CLI exit codes (v0.4.2).
  - Hook subprocess uses `[sys.executable, "-m", "mneme", ...]` instead of a
    bare `mneme`, so a missing Scripts directory on `PATH` (Windows Microsoft
    Store Python) no longer makes the hook fail open silently (v0.4.1).

### Changed

- `pyproject.toml` version `0.4.0` → `0.5.0`.

### Tests

- `tests/test_cli_init.py` — 6 tests (fresh create, `MemoryStore` round-trip,
  refuse-existing, `--force` overwrite, custom `--path`, clean `mneme check`).
- `tests/integrations/claude_code/test_plugin_contract.py` — deterministic,
  shell-free plugin contract tests: manifest is valid and declares the `mode`
  option, manifest declares a valid semver version, the hook uses exec-form
  direct invocation, the hook command carries no shell dependency, no wrapper
  script remains, all four slash commands are present, the skill is present.
- `tests/integrations/claude_code/test_hook_mode.py` — mode-precedence and
  strict-fallback coverage.
- `tests/integrations/claude_code/test_hook_e2e.py` — end-to-end against the
  real `mneme check` binary via the hook shim: a compliant Write is allowed
  (exit `0`) and a violating Write is blocked (exit `2`) in strict mode, plus
  the equivalent Edit cases. (Skipped when `mneme` is not on `PATH`.)
- `tests/test_packaging_contract.py` — deterministic packaging contract:
  asserts `[project.scripts]` declares both console scripts
  (`mneme = mneme.cli:main` and
  `mneme-hook = mneme.integrations.claude_code.hook:cli_main`), and verifies
  the same two entry points inside the built wheel when a `dist/` artifact is
  present.

### Release

- Manual PyPI publication procedure and the post-merge checklist:
  `docs/releases/RELEASING.md`. This PR does **not** publish, tag a release,
  or advertise the new version in the plugin README — those steps run only
  after `mneme-hq >= 0.5.0` is live on PyPI.

---

## v0.4.2 — 2026-05-05

**Fix: module execution and exit propagation (completes hook reliability)**

> **Install this, not v0.4.1.** v0.4.1 fixed PATH lookup but left exit-code
> propagation broken — `python -m mneme check` could exit 0 on a FAIL verdict,
> silently allowing violating edits through in strict mode. v0.4.2 is the first
> fully reliable hook release.

### Fixed

- Added `mneme/__main__.py` so `python -m mneme` dispatches correctly.
- `sys.exit(main())` propagates CLI exit codes through the module entrypoint.

### Tests

- Full suite: 218 passed, 2 skipped.

---

## v0.4.1 — 2026-05-04

**Fix: Claude Code hook PATH lookup (incomplete — upgrade to v0.4.2)**

> **Do not use v0.4.1 alone.** Exit-code propagation was not fixed in this
> release. Upgrade to v0.4.2 for the complete fix.

### Fixed

- Hook subprocess changed from `["mneme", "check", ...]` to
  `[sys.executable, "-m", "mneme", "check", ...]`. On Windows (Microsoft Store
  Python) the Scripts directory may not be on `PATH` when Claude Code launches
  `mneme-hook.exe`, causing the bare `mneme` subprocess to fail with
  `FileNotFoundError` and the hook to fail open silently.

### Tests

- Regression test added: `test_subprocess_uses_sys_executable_not_bare_mneme`.

---

## v0.4.0 — 2026-05-04

**Architectural Compiler Foundation**

Compiles a versioned corpus of ADR markdown files into a deterministic
active constraint set. ADRs become the source of truth; the compiler is
the deterministic rule for turning them into the constraints the runtime
injects.

### Added

- `mneme/adr_schema.py` — `ADR` dataclass, `ADRStatus` /
  `ADRPriority` enums, `ADRParseError` / `ADRValidationError` /
  `ADRPrecedenceError`.
- `mneme/adr_parser.py` — `parse_adr_file`, `parse_adr_directory`. YAML
  frontmatter parser; structural failures only (missing /
  unterminated / malformed frontmatter).
- `mneme/adr_compiler.py` — three public stages plus an orchestrator
  and a Decision bridge:
  - `validate_corpus(adrs)` — aggregates required-field, enum, id /
    date / scope grammar, `supersedes` reference resolution, and
    cycle-detection errors into a single `ADRValidationError`.
  - `resolve_precedence(adrs)` — returns the active constraint set:
    status filter → explicit `supersedes` (chain-aware) → same-scope
    priority → newer date → `ADRPrecedenceError` if still ambiguous.
  - `compile_adrs(adr_dir)` — end-to-end: parse → validate →
    precedence; output ordered most-specific-first.
  - `adrs_to_decisions(adrs)` — bridge into the existing `Decision`
    schema so the runtime pipeline (`DecisionRetriever`,
    `ConflictDetector`, `ContextBuilder`) consumes ADR corpora
    without code changes.

### Tests

- 47 new tests across parser / validator / precedence / integration.
- Full suite: 217 passed, 2 skipped (same e2e skips as v0.3.2).
- Backwards compatible: `MemoryStore`, `Pipeline`, and the v0.3.x
  enforcement / Claude Code hook paths are unchanged.

### Deferred

- `mneme adr compile` CLI subcommand (library API is sufficient for v1).
- `Pipeline.from_adr_dir()` classmethod (callers can wire
  `adrs_to_decisions(compile_adrs(dir))` themselves).
- Structured `constraints:` / `anti_patterns:` frontmatter fields,
  hyphenated scope segments, multi-scope lists, body-section parsing.

## v0.3.2 — 2026-05-03

**Mneme for Claude Code (packaging)**

No engine changes. Shells out to existing `mneme check` v0.3.x.

### Added

- `mneme-hook` console script — Claude Code `PreToolUse` hook shim
  (`mneme/integrations/claude_code/hook.py`).
  - Reconstructs full post-edit file content before checking (Edit / Write / MultiEdit).
  - Discovers `.mneme/project_memory.json` by walking up from `cwd`; respects
    `MNEME_MEMORY` env override.
  - Fails open on all execution errors (binary missing, IO error, timeout).
  - `MNEME_HOOK_MODE=strict` (default) blocks on any non-zero verdict;
    `MNEME_HOOK_MODE=warn` never blocks.
- `integrations/claude-code/hooks.json` — hook config template.
- `integrations/claude-code/commands/` — four slash commands:
  `/mneme-check`, `/mneme-context`, `/mneme-record`, `/mneme-review`.
- `integrations/claude-code/skills/mneme/SKILL.md` — discovery skill.
- `scripts/install_claude_code.py` — idempotent installer; writes to
  `./.claude/` (project) or `~/.claude/` (`--user`).
- `docs/integrations/claude-code.md` — integration guide including retrieval
  behaviour, mode switching, and troubleshooting.

### Tests

- 21 new integration tests under `tests/integrations/claude_code/`.
- 2 end-to-end tests (skipped when `mneme` not on `$PATH`).
- Full suite: 170 passed, 2 skipped.
