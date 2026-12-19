# ADR-035 / Stage 1: evaluation protocol and methodology pilot charter

**Date:** 2026-12-18
**Status:** **Proposed.** This charter is documentation only and is pending
reviewer review and owner acceptance. Acceptance would freeze the pilot
methodology. It would authorize nothing else. Every step in §10 needs its own
explicit owner authorization.

**Repository baseline examined:** `MnemeHQ/mneme` `main` at
`bfdcfadd89d7b5ca5e30338e13e0dc3bfd63152d`.

**Normative anchor:** accepted
[ADR-035](../adr/ADR-035-enforcement-authority-and-evidence-classification.md),
blob `883fa4b579f7c40f393f0ce3edd55cd4c31c7fda`, in particular:

- §9, evaluation methodology;
- §10, acceptance criteria AC1–AC10;
- §12, owner rulings O-1 to O-11;
- §13, Stage 1.

**Related:** #879 (P0, remains open), #150.

---

## 1. Purpose and claim scope

Stage 1 freezes the ADR-035 §9 evaluation protocol and runs a **methodology
pilot of about 120 cases**. The pilot asks one question: *does the
methodology work?* That means the following can all be done reproducibly,
under the isolation rules in §7:

- independent fixture construction;
- blinded labelling;
- adjudication;
- scoring;
- evidence capture.

**If every pilot gate in §9 passes, the only claim is this:** the frozen
ADR-035 §9 methodology executed as specified on the pilot corpus. The
methodology may therefore be used, unchanged or with recorded corrections,
for the formal evaluation of at least 480 cases.

**The pilot does not:**

- establish the reliability of any detection mechanism;
- support any blocking default, eligibility decision or authority change
  (ADR-035 AC5);
- count toward the formal 480-case minimum;
- count toward the 299-case critical assurance target (O-7).

The matcher metrics it computes are reported as **methodology exercise
output only**. They are not reliability results. They must not be quoted as
evidence for or against any enforcement policy.

## 2. Relationship to ADR-035 and #879

- **What is evaluated.** The pilot evaluates **current `main` behaviour**,
  pinned by commit and wheel (§5). No ADR-035 mechanism exists yet. Under
  O-3, every finding that blocks in strict mode today has an effective
  authority of `BLOCK`, so the "authorized violation" in the enforcement
  metrics is today's strict-mode block.
- **What does not change.** Nothing in Stage 1 alters matching, retrieval,
  strict mode, `mneme.check/v1`, project memory or any accepted ADR.
- **#879 stays a P0.** The pilot does not resolve it and makes no claim
  about it.
- **Gate A fixtures are excluded.** The 65 Gate A fixtures and all r2/r3
  artifacts are development and regression evidence only. They are not used
  and not read by any role in §7, apart from the orchestrator, who already
  holds them.

## 3. Protocol: ADR-035 §9, unchanged

The pilot applies ADR-035 §9 exactly as written:

- the unit of evaluation;
- the label set, including L1a, L1b, L2 and L3;
- the six strata;
- the three-measurement separation;
- the metric definitions.

Where this charter is more specific, the extra detail is pilot-specific
procedure and does not revise ADR-035.

- **Thresholds unchanged.** Precision ≥ 0.80 and recall ≥ 0.75 apply to
  detection validity against L1b. They are **computed but not applied as
  pass/fail** in the pilot, because pilot matcher results support no claim
  (§1).
- **Predicate conformance (L1a)** is reported separately. It is never scored
  against the Gate A thresholds.
- **Operational denials** are reported separately and are never credited as
  detection or enforcement. That covers `AVAILABILITY_FAILURE`, the
  trusted-surface refusal and policy-compatibility refusal. In today's CLI
  these appear as untrusted or incomplete observations.

## 4. Pilot composition

The pilot draws on the following sources:

- **Synthetic only.** The pilot uses no consumer data.
- **No held-out corpora.** None are accessed.
- **No OA-DE-0 material.** None is accessed.
- **Consumer-corpus measurement is deferred.** ADR-035 §9 requires it to be
  reported separately, and it is out of scope until the formal evaluation.

| Stratum (ADR-035 §9) | Intended positive | Intended negative | Total |
|---|---|---|---|
| Typed `FORBID_LITERAL` | 10 | 10 | 20 |
| Typed `FORBID_NUMERIC_ABOVE` (G1 whole-file audit, `--source-file`) | 10 | 10 | 20 |
| Single-term `"no X"` constraints | 10 | 10 | 20 |
| Multi-term `"no X"` constraints | 10 | 10 | 20 |
| Single-term anti-patterns | 10 | 10 | 20 |
| Multi-term anti-patterns | 10 | 10 | 20 |
| **Total** | **60** | **60** | **120** |

- **Intended class is an authoring target, not a label.** Final classes come
  only from the blinded labels (§6). The pilot reports any imbalance; it does
  not correct it.
- **Families.** Each stratum draws its cases from a written **rule-family
  specification** (§8), which is hashed before the first case is written.
  The families are:
  - disjunctive lists;
  - multi-clause scope;
  - exceptions;
  - temporal and past-state wording;
  - identifiers;
  - filenames and paths;
  - domains;
  - versions;
  - credentials;
  - redirects;
  - shared qualifiers;
  - mention vs use;
  - paraphrase.

  Each family must include paraphrased violations and near-miss
  non-violations.
- **Critical seeding.** At least 3 rules per stratum are authored to be
  `CRITICAL` candidates under the L3 rubric, such as secrets, credentials,
  authentication, injection and data exposure. The pilot measures whether
  the L3 rubric can be applied consistently. It does **not** measure critical
  coverage for any assurance claim.
- **Numeric stratum surface.** `FORBID_NUMERIC_ABOVE` cases run only on the
  supported whole-file audit surface. The G2 new-file `Write` path ships
  without an enforcement claim and is excluded.

## 5. Implementation pin and invocation matrix

**Pin.** The scorer records the following before any labels are unsealed
(§10, step 6):

- the evaluated `mneme` commit, which by default is the `main` head at
  harness-pin time;
- the wheel's SHA-256;
- the `pip freeze` SHA-256;
- the CPython version;
- the OS.

**Invocation.** The pilot uses the hook-shaped CLI path the Claude Code hook
uses: `_invoke_check` in `mneme/integrations/claude_code/hook.py`.

| Surface tag | Invocation |
|---|---|
| PreToolUse / class-A shell preflight | `mneme check --memory <fixture memory> --input <introduced text> --query "edit to <rel>" --target-path <rel> --mode strict --json` |
| Stop session delta | The same invocation, applied to the session-introduced lines of the changed file (ADR-021 §2) |
| Numeric whole-file audit | `mneme check --memory <fixture memory> --source-file <path> --mode strict --json` |

- **Live hosts are not exercised.** This is disclosed in §12. The two edit
  surfaces reduce to the same CLI invocation, and that reduction is a
  property of the shipped hook.
- **Every observation is classified** as one of `TRUSTED_COMPLETE`,
  `INCOMPLETE`, `UNTRUSTED` or `NOT_RUN`. Classification reuses the shipped
  `assess_verdict` coherence rules (ADR-033 §2). It never uses a competing
  parser.

## 6. Labels, labellers and adjudication

| Label | Unit | Assigned by | Blinded to |
|---|---|---|---|
| **L1a** contract violation | case | two independent labellers, then a blinded adjudicator | matcher output, the other labeller, L1b |
| **L1b** intent violation | case | two independent labellers, then a blinded adjudicator, labelled in a **separate pass** from L1a | matcher output, the other labeller, the labeller's own L1a |
| **L2** blocking authority | rule | the **simulated decision owner**, from a written authority declaration frozen with the rule-family spec (§8) | cases and matcher output |
| **L3** criticality | rule | two independent labellers applying the **versioned L3 rubric v0** (§8), then adjudication | matcher output |

**Rules:**

1. **Raw labels are kept.** Every raw label, disagreement, ambiguous case and
   adjudication rationale is preserved. `AMBIGUOUS` is reported and never
   scored.
2. **L2 comes from the simulated owner only.** L2 never comes from a
   labeller's preference. The simulated decision owner is a written
   declaration that the owner approves before freezing (§10, step 2). It is
   not a person's judgement at labelling time.
3. **Agreement is reported.** For L1a, L1b and L3, Cohen's κ is reported for
   raw labeller agreement, together with the disagreement count.
4. **The adjudicator is blinded.** The adjudicator sees both raw labels and
   their rationales. They do not see matcher output, the scorer's harness or
   the other label dimension.

## 7. Roles and isolation

| Role | Who | Constraints |
|---|---|---|
| **Owner** | The repository owner | Approves the rule-family spec, the simulated authority declaration and the L3 rubric before authoring. Rules on ambiguities before the freeze. Holds the decryption key |
| **Fixture author** | A **new** session | Writes the rule-family spec, fixture memories and cases. Sees no matcher output |
| **Labeller A, Labeller B** | Two **new** sessions, independent of each other and of the author | Receive cases and rules without matcher output. A different model family from the author is recommended but not required |
| **Adjudicator** | A **new** session | Sees only the raw labels and rationales for disputed cases |
| **Scorer** | A **new** session, not the author, a labeller or the adjudicator | Writes and pins the harness before unsealing. Runs two scoring passes |
| **Orchestrator** | The session that drafted this charter | Coordinates only. Never authors, labels, adjudicates, scores or sees case material |

**Barred from every role except orchestrator:**

- any session that has read the 65 Gate A fixtures, their labels, the r2/r3
  matchers, probes or scores, or the #879 consumer corpus;
- the session that drafted ADR-035.

**The fixture author may read:**

- ADR-017, ADR-019, ADR-020 and ADR-034, for authoring syntax and rule-type
  semantics only;
- ADR-035;
- this charter.

**The fixture author may not read:**

- `mneme/enforcer.py`, `mneme/rule_matcher.py`, `mneme/numeric_rule.py` or
  the hook source;
- `tests/` fixtures for these mechanisms;
- #879 and its comments;
- any material from the private #879 evidence archive;
- the #880 review history.

The author records an **isolation statement** listing everything read.
Labellers and the adjudicator record the same.

**Disclosure.** The current matcher's behaviour classes are public, for
example any-word matching for multi-term `"no X"` constraints. "Blind" here
means the cases and labels were not fitted to the implementation. It does
not mean the failure classes are unknown (§12).

## 8. Pre-authoring artifacts (frozen before the first case)

1. **Rule-family specification.** For each stratum it gives the families,
   the rule texts, the fixture memory layout and the target paths. Its
   SHA-256 and a timestamp are recorded before the first case is written.
2. **Simulated authority declaration (L2).** It gives `BLOCK_AUTHORIZED` or
   `ADVISORY_ONLY` for every rule, with a one-line rationale. The owner
   approves it.
3. **L3 rubric v0.** It is a versioned definition of `CRITICAL`, with
   inclusion and exclusion examples. The owner approves it. Any change after
   the freeze creates v1 and is recorded.
4. **Fixture memories.** They are synthetic `project_memory.json` files, one
   or more per stratum. They contain no consumer text and validate under the
   pinned CLI.

Each artifact is hashed into the freeze record (§11, artifact 2).

## 9. Pilot gates (methodology only)

The pilot passes only if **every** gate holds. A failed gate is a methodology
finding. It is recorded with its cause, and it shapes the formal-evaluation
design. It never becomes a reliability claim.

| Gate | Requirement |
|---|---|
| P1 Isolation | Every role's isolation statement is recorded. No barred material was read |
| P2 Freeze order | Spec, declaration and rubric hashes are recorded before the first case. The case and label freeze is recorded before unsealing |
| P3 Coverage | 120 cases are authored, 20 per stratum, and each family listed in §4 appears in at least one stratum |
| P4 Label completeness | Every case has two raw L1a and two raw L1b labels. Every rule has L2 and two raw L3 labels. Every disagreement is adjudicated or recorded `AMBIGUOUS` |
| P5 Ambiguity | The `AMBIGUOUS` rate is reported per stratum. If any stratum exceeds 15%, the gate fails, which is a rubric-clarity finding |
| P6 Agreement | κ is reported for L1a, L1b and L3. If κ is below 0.40 for any label in any stratum, the gate fails, which is a label-design finding. This is a method-health floor, not a reliability threshold |
| P7 Scorability | Every case produces exactly one classified observation (§5). Non-trusted observations are counted and reported; they never drop out silently |
| P8 Reproducibility | Two scoring passes in one pinned environment produce byte-identical summaries, and both SHA-256 values are recorded |
| P9 Metric computability | Every ADR-035 §9 metric is computed per stratum and surface, with intervals, from the frozen harness and no manual intervention |
| P10 Separation | Results report predicate conformance (L1a), detection validity (L1b) and enforcement correctness separately. Operational denials are reported apart from violation denials |

P5 and P6 set numeric floors for the pilot only. They are proposed owner
rulings (§14, S3) and do not alter any ADR-035 threshold.

## 10. Sequence and authorizations

Each step needs its own explicit owner authorization.

1. **This charter.** Documentation only; reviewed and merged.
2. **Pre-authoring artifacts.** The fixture author writes the rule-family
   spec, the L2 declaration and L3 rubric v0. The owner approves them, and
   their hashes are recorded.
3. **Fixture authoring.** This includes fixture memories and cases, followed
   by the owner's ambiguity rulings and sealed custody (§11).
4. **Labelling.** Labellers A and B do L1a and L1b in separate passes, plus
   L3. Then comes blinded adjudication, and the labels are sealed.
5. **Harness pin.** The scorer writes the harness against the manifest schema
   only. It is pinned by commit and SHA-256, and the §5 pin is recorded in a
   **pre-scoring record**.
6. **Unseal and scoring.** Two passes are run. A metadata-only **pilot results
   record** follows.
7. **Methodology report.** It records the gate outcomes, the methodology
   corrections, and the proposed formal-evaluation design: at least 480 cases,
   critical sizing under O-7, and consumer-corpus treatment. That report is
   itself reviewed before any formal evaluation is chartered.

A harness correction made after unsealing that changes any scored result is
a methodology finding. Re-runs on revealed cases are diagnostic only.

## 11. Custody and evidence artifacts

**Custody** follows the M4 method:

- a deterministic tar with a sealed `FILES.sha256`;
- encryption to the owner's OpenPGP key, as recorded in the M4 charter;
- owner verification of the ciphertext and archive integrity.

Cases and labels are sealed **separately**. Labellers never see matcher
output, and the scorer never sees labels before the harness is pinned.

**Artifacts:**

1. **This charter** (public).
2. **Freeze record** (public, metadata only). It contains:
   - the spec, declaration, rubric and memory SHA-256 values;
   - the case and label archive hashes;
   - counts per stratum and per family;
   - the ambiguity rulings;
   - the isolation statements;
   - the chronology.
3. **Harness PR** (public), pinned by commit and SHA-256.
4. **Pre-scoring record** (public), with the §5 pin.
5. **Pilot results record** (public, metadata only). It contains:
   - the gate outcomes P1–P10;
   - κ values and disagreement counts;
   - ambiguity rates;
   - observation-class counts;
   - every metric, labelled *methodology exercise output, not a reliability
     result*;
   - one row for every false block, missed block and unauthorized allowance,
     by opaque `case_id`, giving stratum, family and surface.

   No case source, rule text beyond the public spec, or rationale is
   published.
6. **Private evidence** (owner custody, outside the repository): per-case
   JSONL, raw labels, adjudication records and raw summaries.

## 12. Disclosures and limits

- **Blindness is partial.** The current matcher's failure classes are public
  (§7).
- **Session isolation, not organizational independence.** All roles are AI
  sessions under one owner. Errors may be correlated across a shared model
  family.
- **Synthetic, balanced corpus.** It establishes no population-level
  precision, false-block frequency or production failure probability (ADR-035
  §9).
- **CLI-level surfaces only.** Live Claude Code PreToolUse, Stop and shell
  hosts are not exercised. ADR-021 class-B shell writes are out of scope.
- **The simulated decision owner is a declaration, not canonical authority.**
  L2 in the pilot exercises the labelling procedure. It authorizes nothing.
- **Critical seeding is too small for assurance.** At 40 cases, zero failures
  still bound the failure probability only at ≈7.2% (ADR-035 §9). The pilot
  makes no critical-coverage claim.

## 13. Not authorized by this charter

- Pre-authoring, authoring, labelling, harness or scoring work. Each needs
  §10 authorization.
- The formal evaluation (at least 480 cases), critical assurance cases,
  consumer-corpus measurement, or any reuse of pilot cases as formal cases.
- Any production code, test, schema, CLI, matcher, retrieval, strict-mode,
  project-memory or CI change.
- Any amendment to ADR-035 or any other accepted ADR.
- Stages 2–5 of ADR-035, including authority declarations, v2, activation
  and the #879 migration.
- Any reliability, eligibility, enforcement or production claim from pilot
  results.
- Access to the private #879 evidence archive, the r2 commit `853c9b03`, held-out
  corpora or OA-DE-0 by any role other than the orchestrator.

## 14. Owner rulings (proposed; accepted on merge)

| ID | Ruling | Where reflected |
|---|---|---|
| S1 | The pilot is synthetic only. Consumer-corpus measurement is deferred to the formal evaluation | §4, §13 |
| S2 | The pilot has 120 cases, 20 per stratum, with an intended 10 positive and 10 negative per stratum | §4 |
| S3 | Pilot method-health floors: `AMBIGUOUS` ≤ 15% per stratum, and κ ≥ 0.40 per label and stratum. These are pilot-only and do not alter any ADR-035 threshold | §9 |
| S4 | L2 comes from a written simulated authority declaration that the owner approves before authoring | §6, §8 |
| S5 | Matcher metrics are computed against the unchanged thresholds but carry no pass/fail and support no claim | §1, §3 |
| S6 | Every barred session, including the ADR-035 drafting session, is excluded from every role except orchestrator | §7 |

## 15. Review history

- **Draft (2026-12-18).** Submitted for review.
