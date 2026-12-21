# ADR-035 interim exception ADR-035-IE-879: advisory handling of multi-term "no X" constraints

- **Status:** Draft. Not in force. It takes effect only when the owner records approval
  below and the implementation is released.
- **Date:** 2026-12-20
- **Exception ID:** `ADR-035-IE-879`
- **Owner decision required:** yes (Theo). Reviewer: Sol.
- **Proposal:** [`2026-12-20-879-interim-mitigation-proposal.md`](2026-12-20-879-interim-mitigation-proposal.md)
- **Affects:** ADR-035 O-2(c) and O-3 (legacy fields keep the governed legacy blocking
  default until an authorized migration), for one rule class, for a limited time.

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

## Scope

- **Covered:** a violation from the `"no X"` constraint path of
  `mneme.enforcer.check_prompt` (`kind == "constraint"`) whose forbidden phrase has two
  or more significant terms (`len(_rule_terms(phrase, min_len=3)) >= 2`), as defined in
  section 1 of the proposal.
- **Effect:** in `mneme check` output such a match is reported as an advisory, not a
  violation. The verdict and exit code are derived without it, so it never blocks in
  strict mode, including the Claude Code Stop and edit gates.
- **Not covered, keeps current behaviour:** single-term `"no X"` constraints, all
  `anti_patterns`, typed `FORBID_LITERAL` and `FORBID_NUMERIC_ABOVE` rules, retrieval,
  path applicability, `evaluation_complete`, `check_prompt` itself and its other callers
  (benchmark, protection reports), and the ADR-035 Stage 1 pilot (pinned to 0.12.0).
- **No matching change.** The exception changes the consequence of a match, not what
  matches.

## Expiry

The exception ends at the earlier of:

1. the release that ships the owner-authorized ADR-035 #879 migration (Stage 5); or
2. **`<YYYY-MM-DD>`**, a date the owner sets on approval. Suggested: 2027-03-31.

The expiry date is a code constant. A test fails once the date has passed, so the
exception cannot persist silently: the owner must either renew it in a new, dated
amendment to this note or remove it. Removal restores the legacy blocking default.

## Observability

- Every downgraded match appears in `mneme check --json` under a new optional
  top-level `advisories` key, with `"interim_exception": "ADR-035-IE-879"` and
  `"downgraded_from_blocking": true`. The key is absent when nothing is downgraded, so
  other payloads stay byte-identical.
- Human output and hook notes on stderr state that the match was downgraded under
  interim exception ADR-035-IE-879, and give the expiry date.
- The release notes for the patch release name the exception, its scope, expiry and
  opt-out.

## Rollback

- **Per user, immediate:** setting `MNEME_INTERIM_879=off` restores legacy blocking for
  that environment without a release.
- **Global:** revert the implementation commit and ship a patch release under
  `docs/releases/RELEASING.md`. Because the exception only changes CLI post-processing
  and adds one optional JSON key, reverting it restores today's payloads and exit codes
  exactly.
- **Trigger for rollback:** any confirmed report of a material true violation that
  passed only because of this exception, or the owner's decision.

## Owner approval

| Field | Value |
|---|---|
| Approved by | _pending_ |
| Date | _pending_ |
| Expiry date set | _pending_ |
| Scope changes from the draft | _pending_ |
