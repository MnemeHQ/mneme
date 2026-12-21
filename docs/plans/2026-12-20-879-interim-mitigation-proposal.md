# #879 interim mitigation: multi-term "no X" constraints become advisory in strict mode

- **Status:** Approved and implemented on PR #890. Sol: APPROVE WITH CONDITIONS
  (2026-12-20); the owner approved the exception on 2026-12-20 with expiry 2027-02-28
  ("yes approve with 2027-02-28 expiry"). Section 7 maps each of Sol's conditions to
  where it is met. Merge, tag and release each still need separate owner approval.
- **Date:** 2026-12-20
- **Issue:** MnemeHQ/mneme#879 (P0). Parent: #150.
- **Governance:** requires the owner exception recorded in
  [`2026-12-20-adr-035-interim-exception-879.md`](2026-12-20-adr-035-interim-exception-879.md).
- **Relationship to ADR-035:** this is a stop-gap. The real resolution of #879 remains
  ADR-035 Stages 2 to 5. The Stage 1 pilot is pinned to the frozen 0.12.0 wheel and is
  not affected.

## 1. The change

In `mneme check` (both `--mode strict` and `--mode warn`), a violation that meets the
predicate below is removed from the `violations` list and reported instead in a new
top-level `advisories` list. The verdict and exit code are then derived from the
remaining violations only. In strict mode this means such a match no longer blocks.
In warn mode nothing that blocks today changes, because warn mode already exits 0.

### Predicate: "multi-term prose constraint match"

A `Violation` `v` produced by `mneme.enforcer.check_prompt` is downgraded if and only if
all of the following hold:

1. `v.kind == "constraint"`. This is the `"no X"` constraint loop in `check_prompt`
   (`mneme/enforcer.py`, the `for constraint in d.constraints:` block). It is the only
   path that emits `kind="constraint"`, always with `severity=WARN`.
2. Let `phrase` be group 1 of `re.match(r"^no\s+(.+)$", v.rule.strip(), re.IGNORECASE)`,
   stripped. This is the same regex and the same strip the enforcer uses.
3. `len(_rule_terms(phrase, min_len=3)) >= 2`. Equivalently,
   `not _is_literal_rule(phrase)`. `_rule_terms` lowercases, splits on `[a-z0-9]+`, and
   drops tokens shorter than 3 characters and the `_RULE_STOPWORDS` set.

Consequences of this definition, all checkable against current code:

- Every match meeting the predicate comes from the retrieval-gated tier. The
  literal-only tier already skips multi-term constraints
  (`if literal_only and not _is_literal_rule(forbidden_phrase): continue`).
- **Unchanged:** single-term `"no X"` constraints (for example `no postgres`, and
  `no embeddings in v1`, which reduces to one term), every `anti_pattern` (single-term
  and multi-term, both FAIL), typed `FORBID_LITERAL` and `FORBID_NUMERIC_ABOVE` rules,
  retrieval, path applicability, `evaluation_complete`, and ADR-034 records.
- The #879 reproduction (`No blanket Guest Mode switch, CSS/JS unloading or
  cache-warmer deployment was made; ...`, trigger `was`) meets the predicate. Its
  `rule_terms` count is 16.

### Deliberate narrowing from the brief: anti-patterns are excluded

The brief named "constraint or anti-pattern". Multi-term anti-patterns are not the #879
defect. Since the ADR-017 amendment of 2026-08-24 they match only as a complete ordered
token sequence (`_phrase_in_text`) and produce FAIL, not WARN. No public evidence shows
false blocks from them. Downgrading them would remove true blocks with no measured
benefit. The owner can widen the scope in the exception note.

### Where the downgrade happens: the `mneme check` CLI, not `check_prompt`

`check_prompt` is also called by `mneme/benchmark.py` and `mneme/protection.py`.
Changing it would move benchmark results and protection reports, which this exception
must not touch. The downgrade is therefore a pure post-processing step in
`cli._cmd_check`, applied to the `EnforcementResult` before the payload, human output
and exit code are produced. `check_prompt` and every other caller stay byte-identical.

### Why `violations` cannot carry the downgraded record

The Claude Code hook's coherence check (`hook._payload_inconsistency`) rejects a
`PASS` payload with any entry in `violations` ("PASS with N violation(s)") and then
fails open as an untrusted payload. Keeping the record in `violations` with a flag would
make every downgraded run look like a broken CLI. A separate `advisories` key avoids
that: `_payload_inconsistency` explicitly permits unknown extra keys within v1.

## 2. Why it is safe

**It cannot create a false block.** The step only removes WARN entries from
`violations`. The verdict can only fall (`WARN` to `PASS`) or stay where it is. A FAIL
from any other rule still produces FAIL and exit 2. No new match, term or rule is
introduced.

**What it costs (authority trade-off):** genuine violations of multi-term prose
constraints also stop blocking in strict mode, on every CLI surface that consumes
`mneme check` (Claude Code PreToolUse and Stop, CI gates, the other shipped
integrations). The exception cannot tell them from false positives. This is a temporary
enforcement exception, not a matcher fix and not a revision of any consumer's canonical
decisions: nothing that matches changes, and no decision is rewritten. Every removed
block is still reported as an advisory, in JSON and through the hook's existing
non-blocking feedback paths (section 5).

**Bound on that cost, from public material only:**

| Corpus | Multi-term `"no X"` constraints | Effect |
|---|---|---|
| Mneme Core canonical memory (`.mneme/project_memory.json`, 2,061 files measured in #879) | 0 | None. The Core trusted CI gate's behaviour is unchanged. |
| `examples/project_memory.json` | 2 (`no external database`, `no learned weights`), plus migrated `"No ..."` anti-pattern contents | These become advisory at the CLI. `check_prompt`-level tests are unaffected. |
| CI1 contract fixture (`tests/fixtures/ci1_contract/warn_verdict/v1`) | 0. Its WARN case is `no postgres` (single-term) | Unchanged; the golden payloads stay byte-identical. |
| Consumer repository measured in #879 (not named) | 7 | 362 hits in 321 of 1,237 files (25.9%) currently WARN under hook-shaped queries. All of them stop blocking; this is the upper bound on blocks removed in that corpus. A stratified sample of 109 of the 362 hits was reviewed on #879: 0 genuine, 107 false positive, 2 ambiguous (95% upper bound on the genuine rate about 6%). The remaining 253 hits are unclassified. |

No public, labelled data measures the recall loss over the whole population. The
honest statement is: the exception removes every block that comes from a multi-term
constraint; in the one measured corpus the reviewed sample found no genuine violation,
but the unclassified remainder could still contain some; and every removed block
remains visible as an advisory.

**Scope of the surface:** the change affects every `mneme check` caller in strict mode,
not only the Stop hook. That is intentional: the hook verifies that the payload verdict
matches the CLI exit code, so the two must agree.

## 3. Alternative considered: block only above a confidence floor

There is no confidence value in the current code to put a floor on. A constraint
violation carries one `trigger` (the first `_rule_terms` term found as a whole word)
and nothing else. A floor would have to be invented, for example:

- *share of terms matched, or ordered-phrase coverage:* this is a new lexical matcher
  heuristic. It is the approach of r2 and r3, which failed independent validation, and
  it is out of scope (section 6);
- *retrieval score:* the #879 decision enters the gated tier at score 1.5 on the
  shared token `2026`. A score floor is a retrieval change, tracked in #44 and out of
  scope.

**Recommendation: warn-only (advisory), as specified in section 1.** It has a binary,
testable predicate and changes no matching semantics.

## 4. Governance

ADR-035 (accepted on #880) holds that legacy `constraints` and `anti_patterns` keep the
governed legacy blocking default until an owner-authorized migration (O-2(c), O-3). Its
Consequences section says ADR-035 does not authorize changing the #879 constraint to
advisory. This mitigation therefore needs an explicit, time-boxed owner exception. It
is drafted as [`2026-12-20-adr-035-interim-exception-879.md`](2026-12-20-adr-035-interim-exception-879.md)
and names scope, expiry, observability and rollback. The owner had earlier ruled out
making multi-term prose non-blocking. This exception is the explicit, reviewed reversal
of that position, limited to the interim period.

## 5. Implementation sketch and test plan (for after approval)

### Files

| File | Change |
|---|---|
| `mneme/interim_exceptions.py` (new) | `INTERIM_879_ID = "ADR-035-IE-879"`, `INTERIM_879_EXPIRES = date(2027, 2, 28)`, `interim_879_active()` (runtime expiry on the UTC date, injectable clock, opt-out variable), `is_multi_term_constraint(v) -> bool` (the section 1 predicate, reusing `enforcer._rule_terms`), and `apply_interim_879(result) -> tuple[EnforcementResult, list[Violation]]`, which returns a copy with re-derived verdict plus the advisories. |
| `mneme/cli.py` | `_cmd_check` calls `apply_interim_879` once, after the final `check_prompt` call and before output. `_check_payload` adds `advisories` **only when non-empty**. Human output prints an `ADVISORY` block per match and names the advisories in the result line. |
| `mneme/integrations/claude_code/hook.py` | Renders advisories from a trusted payload through the existing non-blocking paths only (section 5, Observability). `format_reason` lists them in block and defer reasons. No change to `_BLOCKING_VERDICTS`, `_payload_inconsistency`, availability or numeric handling. A hook evidence record gains `checker.advisories` (a count) only when one is present. |
| `CHANGELOG` / `docs/releases/v0.12.1.md` | Describe the exception, its ID, expiry and opt-out. |

### `mneme.check/v1` JSON impact (backward compatible)

- `schema` stays `mneme.check/v1`.
- New optional top-level key `advisories`, present only when at least one match was
  downgraded. Each entry has the existing violation record fields
  (`severity` stays `"WARN"`, recording the original severity) plus
  `"interim_exception": "ADR-035-IE-879"` and `"downgraded_from_blocking": true`.
- When no match is downgraded, the payload is byte-identical to today's. Existing
  golden fixtures (CI1 contract, numeric G1) must not change.
- A v1 consumer that ignores unknown keys sees a coherent PASS (or the verdict of the
  remaining violations) with a matching exit code.

### Observability

Every downgrade is visible, and only through existing channels; no new continuation
mechanism is added.

- **JSON:** the `advisories` record above, including
  `"interim_exception_expires": "2027-02-28"`.
- **Human CLI output (stdout):** `ADVISORY [<id>] constraint "<rule>" -- trigger:
  <trigger>`, the decision text, then `ADVISORY under interim exception ADR-035-IE-879
  (expires 2027-02-28): ... downgraded from WARN, not blocking. This is a reported
  match, not a pass.` The result line reads `Result: PASS (N advisory match(es) under
  interim exception ADR-035-IE-879; not blocking)`.
- **Claude Code PreToolUse:** stderr from an exit-0 hook is invisible to the agent, so
  on a proceeding event the advisory is added to the existing single
  `additionalContext` proceed object (ADR-033 C2b). The Bash preflight writes the same
  object. On a block (stderr, exit 2) or a warn-mode defer, it is part of the reason.
- **Claude Code Stop:** with no blocking offender, the advisory goes out through the
  existing `_emit_stop_note` path, inside the #870 continuation budget: never a
  continuation on `stop_hook_active`, on a repeat or with the budget exhausted, and
  `systemMessage` instead. It shares the one note with unevaluated-change notes. On a
  block, it is listed in the block reason.

### Tests to add

1. **Benign multi-term file warns but does not block.** Memory with the #879-shaped
   constraint; input `Post 440192 was trashed.`; hook-shaped query that gates the
   decision; `--mode strict --json`. Expect verdict `PASS`, exit 0, empty `violations`,
   one advisory with `interim_exception == "ADR-035-IE-879"` and trigger `was`.
2. **True literal violation still blocks.** Same memory plus a `FORBID_LITERAL` rule
   (and separately a single-term anti-pattern); input containing the literal. Expect
   FAIL, exit 2, and the multi-term match (if any) in `advisories`, not `violations`.
3. **Single-term constraint unchanged.** `no postgres` against `use postgres`. Expect
   WARN, exit 1 in strict, no `advisories` key. Byte-compare with the existing CI1
   `warn_strict.json` golden.
4. **Mixed WARN.** One single-term and one multi-term constraint both match. Expect
   WARN, exit 1, single-term in `violations`, multi-term in `advisories`.
5. **Multi-term anti-pattern unchanged.** Complete ordered phrase present. Expect FAIL.
6. **Predicate boundary.** `no embeddings in v1` (one term after filtering) stays
   blocking; `no external database` (two terms) is downgraded.
7. **`check_prompt` untouched.** Existing enforcer, drift and benchmark tests pass
   unmodified; a test asserts `check_prompt` still returns WARN for the #879 case.
8. **Hook end to end.** Stop gate with test 1's file does not block and prints the
   advisory note; with test 2's file it blocks.
9. **Opt-out.** With `MNEME_INTERIM_879=off`, test 1 returns WARN, exit 1, no advisories.
10. **Runtime expiry.** With an injected clock: in force on 2026-12-20 and on
    2027-02-28, legacy blocking on 2027-03-01 and later, in the CLI and through both
    hooks. A test that only failed after the date could not protect installed
    versions, so the expiry is a runtime check (Sol condition 1).
11. **Incomplete evaluation.** A multi-term WARN next to an unevaluated numeric rule
    still exits 2 with `evaluation_complete: false` at the CLI; at the hook the result
    fails open visibly with the advisory instead of the former M-a block, and a
    literal violation in the same situation still blocks.
12. **Hook channels.** PreToolUse (edit, warn-mode defer, Bash preflight) and Stop
    (`additionalContext` on first note, `systemMessage` on `stop_hook_active` and on a
    repeat, advisories in a block reason).

### Release path

Patch release `v0.12.1`, following `docs/releases/RELEASING.md` from step 1 (clean
`main`, release-candidate SHA, full battery once on that SHA, isolated-venv artifact
validation, tag the exact built commit). Every publication step is owner-gated and
runs only on Theo's explicit go-ahead.

## 6. Explicitly out of scope

- **No matcher "smartening".** No stopword changes, clause scoping, alternative
  splitting, phrase matching for constraints, term-coverage thresholds or any other
  lexical change. Two earlier lexical fixes (r2, r3) failed independent validation;
  this proposal does not repeat that approach.
- No retrieval change (#44).
- No change to `check_prompt`, the benchmark, protection reports, ADR-017 or ADR-021
  text, typed rules, the #870 continuation budget, or the ADR-035 Stage 1 pilot.
- No migration or rewrite of any consumer's canonical memory.
- This document does not implement, release or merge anything.

## 7. Sol's conditions (review of 2026-12-20) and where each is met

| # | Condition | Where it is met |
|---|---|---|
| 1 | Enforce expiry at runtime; test the boundary and the opt-out | `interim_879_active()` checks the UTC date on every run; legacy blocking resumes from 2027-03-01 with no release. `MNEME_INTERIM_879=off` restores it early. Tests: `tests/test_interim_879.py` (boundary, opt-out values, CLI) and `tests/integrations/claude_code/test_interim_879_hook.py` (both hooks). |
| 2 | Advisories genuinely visible; existing non-blocking feedback only; #870 budget kept | Section 5, Observability. PreToolUse uses the existing `additionalContext` proceed object; Stop uses `_emit_stop_note` and its budget. No new continuation mechanism. |
| 3 | Preserve enforcement invariants; test mixed, incomplete, both modes, PreToolUse, Stop, `stop_hook_active` | Invariants in the exception note; tests 2, 4, 11 and 12 above; availability and numeric code paths unchanged. |
| 4 | State the authority trade-off; correct the corpus statement | Section 2 ("What it costs") and the corpus table; exception note sections "What this exception is, and what it is not", "The authority trade-off" and "Corpus bound". |
| 5 | Evaluation integrity | Section 6 and the exception note's "Evaluation integrity": the pilot, evidence, benchmark and protection reports are untouched; an advisory is never presented as "no match" (JSON key, human text, hook text, evidence count). |
| 6 | Owner and release gates | Owner approval recorded in the exception note. Merge, tag and publication are separate approvals. #879 stays open. |
