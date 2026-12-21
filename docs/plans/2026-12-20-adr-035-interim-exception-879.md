# ADR-035 interim exception ADR-035-IE-879: advisory handling of multi-term "no X" constraints

- **Status:** Approved by the owner on 2026-12-20, with expiry 2027-02-28. It is in force
  only in a released version that contains the implementation. Merge, tag and
  publication of that release each need separate owner approval (see "Gates").
- **Date:** 2026-12-20
- **Exception ID:** `ADR-035-IE-879`
- **Owner:** Theo. Reviewer: Sol (APPROVE WITH CONDITIONS,
  [`2026-12-20-879-interim-mitigation-sol-review.md`](2026-12-20-879-interim-mitigation-sol-review.md)).
- **Proposal:** [`2026-12-20-879-interim-mitigation-proposal.md`](2026-12-20-879-interim-mitigation-proposal.md)
- **Affects:** ADR-035 O-2(c) and O-3 (legacy fields keep the governed legacy blocking
  default until an authorized migration), for one rule class, for a limited time.
- **Issue:** MnemeHQ/mneme#879 stays open. This exception is a stop-gap and does not
  settle it.

## Why an exception is needed

ADR-035, accepted on #880, rules under O-2(c) and O-3 that legacy `constraints` and
`anti_patterns` keep today's blocking behaviour until the owner authorizes a migration.
Its Consequences section states that ADR-035 does not authorize changing the #879
constraint to advisory. The ADR-035 resolution of #879 (Stages 2 to 5) is weeks away,
while strict mode blocks benign files now (#879, P0).

The owner had earlier ruled out making multi-term prose non-blocking. This exception is
the explicit, reviewed reversal of that ruling for the interim period only. It is not a
migration under ADR-035 Stage 5, it creates no rule identity (no manufactured
identities, ADR-035 §6), and it is not a DG1B2 waiver (ADR-031).

## What this exception is, and what it is not

- **It is** a temporary *enforcement* exception: a change to the consequence of one
  class of match at the `mneme check` surface.
- **It is not** a matcher fix. What matches is unchanged. The any-word matcher behind
  #879 still fires exactly as before; its results are reported differently.
- **It is not** a revision of any consumer's canonical decisions. No memory file,
  decision, constraint or ADR text is rewritten, migrated or reinterpreted. When the
  exception ends, the same decisions block exactly as they did before it.

## The authority trade-off, stated plainly

While the exception is in force, **genuine** violations of multi-term `"no X"`
constraints also stop blocking. The exception cannot tell a true violation from a false
positive; it removes the block for the whole rule class. This applies on **every CLI
surface that consumes `mneme check`**: the Claude Code PreToolUse (edit, write and Bash
preflight) and Stop gates, CI gates that call `mneme check --mode strict`, and the other
shipped integrations that read the same payload and exit code. The owner accepted this
cost in exchange for removing the false blocks of #879. Every removed block is still
reported as an advisory (see "Observability").

## Scope

- **Covered:** a violation from the `"no X"` constraint path of
  `mneme.enforcer.check_prompt` (`kind == "constraint"`, severity `WARN`) whose
  forbidden phrase has two or more significant terms
  (`len(_rule_terms(phrase, min_len=3)) >= 2`), as defined in section 1 of the proposal.
- **Effect:** in `mneme check` output such a match is reported as an advisory, not a
  violation. The verdict and exit code are derived without it, so it never blocks in
  strict mode, including the Claude Code Stop and edit gates.
- **Not covered, keeps current behaviour:** single-term `"no X"` constraints, all
  `anti_patterns`, typed `FORBID_LITERAL` and `FORBID_NUMERIC_ABOVE` rules, retrieval,
  path applicability, `evaluation_complete`, `check_prompt` itself and its other callers
  (benchmark, protection reports), and the ADR-035 Stage 1 pilot (pinned to 0.12.0).

## Invariants

The implementation must hold all of these, and the tests named in the proposal check
them:

1. Only matching multi-term constraint WARNs are downgraded. Nothing else moves from
   `violations` to `advisories`.
2. The verdict can only stay the same or fall from `WARN` to `PASS`. A `FAIL` from any
   other rule still yields `FAIL` and exit 2. No new match, term or rule is introduced.
3. Mixed results keep their blocking part: a typed-rule, anti-pattern or single-term
   violation next to an advisory still blocks.
4. Availability (ADR-033) and numeric enforcement (ADR-034) semantics are unchanged.
   `evaluation_complete`, the applicability trace and the subject record are copied
   through untouched; an incomplete evaluation still exits 2.
5. Both operating modes behave as specified: warn mode never blocked and still does
   not; strict mode stops blocking on covered matches only.
6. The Claude Code PreToolUse and Stop hooks, including `stop_hook_active` turns, use
   only their existing non-blocking feedback paths for advisories.

## Expiry

The exception ends at the earlier of:

1. the release that ships the owner-authorized ADR-035 #879 migration (Stage 5); or
2. **2027-02-28**, the date the owner set on approval. The exception applies through
   2027-02-28 (UTC) and not from 2027-03-01 (UTC).

**Runtime expiry.** The expiry is enforced at run time, not only by a test. From
2027-03-01 (UTC) every installed version that contains the exception stops
downgrading and the legacy blocking default returns automatically, with no release or
configuration change. Renewal therefore needs a new release with a new, dated amendment
to this note; silence ends the exception.

## Observability

Advisories go through the existing non-blocking channels only. No new continuation
mechanism is added.

- **JSON.** Every downgraded match appears in `mneme check --json` under an optional
  top-level `advisories` key. Each entry is the existing violation record (with the
  original `severity: "WARN"`) plus `"interim_exception": "ADR-035-IE-879"`,
  `"interim_exception_expires": "2027-02-28"` and `"downgraded_from_blocking": true`.
  The key is absent when nothing is downgraded, so other payloads stay byte-identical.
- **Human CLI output.** One `ADVISORY` block per match, and a result line such as
  `Result: PASS (1 advisory match(es) under interim exception ADR-035-IE-879; not
  blocking)`.
- **Claude Code PreToolUse.** Claude never sees stderr from an exit-0 hook. An advisory
  on a proceeding edit or write is added to the existing single `additionalContext`
  proceed object (the one ADR-033 C2b already uses). The Bash preflight writes the same
  `additionalContext` object. When the event is blocked or deferred for another reason,
  the advisory is part of that block or defer reason.
- **Claude Code Stop.** An advisory with no blocking offender goes out through the
  existing Stop note path (`_emit_stop_note`), inside the #870 per-session continuation
  budget: never a continuation on a `stop_hook_active` turn, a repeat or an exhausted
  budget, and `systemMessage` in those cases. It shares the one note with any
  unevaluated-change notes. When the Stop gate blocks, advisories are listed in the
  block reason.
- **Release notes** for the patch release name the exception, its scope, expiry and
  opt-out.

## Evaluation integrity

- The frozen ADR-035 Stage 1 pilot, its 0.12.0 wheel and its evidence, the historical
  #879 evidence, the benchmark instrument and fixtures, and the protection reports are
  untouched. `check_prompt` is unchanged, so the benchmark and protection reports
  cannot move.
- An advisory-bearing result is never evidence that no constraint matched. The JSON
  verdict `PASS` means "nothing blocking"; the `advisories` key records the match. Hook
  text says "This is a reported match, not a pass". A hook evidence record
  (`mneme.hook_evidence/v1`) whose disposition is `no_violation` carries
  `checker.advisories` with the advisory count when one was present.
- Any evaluation that counts constraint matches must read `violations` and
  `advisories` together, or pin a version without the exception, or run with the
  opt-out.

## Rollback

- **Per environment, immediate:** setting `MNEME_INTERIM_879=off` (also `0`, `false`,
  `no`, `disabled`; case-insensitive) restores legacy blocking without a release. For
  the Claude Code hook, the variable must be set in the environment Claude Code runs
  in; the hook passes it to the checker.
- **Automatic:** the runtime expiry above.
- **Global:** revert the implementation commit and ship a patch release under
  `docs/releases/RELEASING.md`. Because the exception only changes CLI post-processing,
  hook presentation and one optional JSON key, reverting it restores today's payloads
  and exit codes exactly.
- **Trigger for rollback:** any confirmed report of a material true violation that
  passed only because of this exception, or the owner's decision.

## Corpus bound

From public material only (see section 2 of the proposal for the table):

- Mneme Core canonical memory: 0 multi-term `"no X"` constraints. Core's CI gate is
  unaffected.
- The consumer repository measured in #879: 7 multi-term constraints; 362 constraint
  hits in 321 of 1,237 files under hook-shaped queries. A stratified sample of **109 of
  the 362 hits** was reviewed on #879: 0 genuine, 107 false positive, 2 ambiguous (95%
  upper bound on the genuine rate about 6%). The **remaining 253 hits are
  unclassified**. All 362 stop blocking under this exception.

## Gates

Separate decisions, none implied by another:

1. **Exception approval and expiry:** granted (below).
2. **Implementation review and merge** of PR #890: needs the owner's approval to merge.
3. **Tag and publication** of the patch release: each needs the owner's explicit
   go-ahead under `docs/releases/RELEASING.md`.

#879 remains open throughout.

## Owner approval

| Field | Value |
|---|---|
| Approved by | Theo (repository owner) |
| Date | 2026-12-20 |
| Owner decision, verbatim (in chat) | "yes approve with 2027-02-28 expiry" |
| Expiry date set | 2027-02-28 (applies through 2027-02-28 UTC; enforced at run time) |
| Scope changes from the draft | None. Anti-patterns stay excluded, as proposed. Sol's six conditions are folded into this note and the proposal. |
