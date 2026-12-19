# ADR-035 / Stage 1: evaluation protocol and methodology pilot charter

**Date:** 2026-12-18
**Status:** **ACCEPTED** by owner decision on 2026-12-18. Theo Valmis
accepted the reviewer-approved revision 2 (head `cd8e23d8`) together with:

- owner rulings S1–S7 (§14);
- gates P1–P10 (§9);
- the binding procedural clarifications C1–C3 (§14a).

This is recorded on PR #881.

**Erratum 1 (2026-12-19, ACCEPTED):** the invocation and controlled-disclosure
corrections in §14b, raised at the step 2 pre-authoring review, accepted by
owner decision on 2026-12-19.

**Erratum 2 (2026-12-19, ACCEPTED):** the replacement owner custody key in
§14c, accepted by owner decision on 2026-12-19.

**Erratum 3 (2026-12-19, ACCEPTED):** the orchestrator isolation deviation and
the clean coordination session in §14d, accepted by owner decision on
2026-12-19.

Acceptance freezes the pilot methodology and authorizes nothing else. Every
§10 step still needs its own explicit owner authorization, starting with the
implementation pin.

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
  pinned before pre-authoring (§5).
  - No ADR-035 mechanism exists yet. Under O-3, every finding that blocks in
    strict mode today has an effective authority of `BLOCK`.
  - The simulated L2 declaration is a separate evidence stream (§5a). It is
    never effective authority and never observed enforcement.
- **What does not change.** Nothing in Stage 1 alters matching, retrieval,
  strict mode, `mneme.check/v1`, project memory or any accepted ADR.
- **#879 stays a P0.** The pilot does not resolve it and makes no claim
  about it.
- **Gate A fixtures are excluded.** The 65 Gate A fixtures and all r2/r3
  artifacts are development and regression evidence only. No role in §7
  uses or reads them. The orchestrator already knows them, and §7 item 5
  stops that knowledge from entering the pilot.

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

## 5. Implementation pin, invocation matrix and observation provenance

**Pin (before pre-authoring).** The evaluated implementation is pinned at
§10 step 1, before any pre-authoring artifact is written, and it never moves
during the pilot.

- **Default pin:** the examined baseline
  `bfdcfadd89d7b5ca5e30338e13e0dc3bfd63152d`.
- **Changing the pin:** a different commit needs a documented reason and
  owner approval before pre-authoring.
- **Environment record.** The pin record holds:
  - the commit;
  - the wheel's SHA-256;
  - the `pip freeze` SHA-256;
  - the CPython version;
  - the OS.
- **Harness timing.** The scoring harness may be written later, at step 5,
  but it may use only the frozen manifest contract (§8) and the pinned
  implementation.

**Invocation.** The pilot uses the hook-shaped CLI path from `_invoke_check`
in `mneme/integrations/claude_code/hook.py`:

| Surface tag | Invocation |
|---|---|
| PreToolUse / class-A shell preflight | `mneme check --memory <fixture memory> --input <supplied introduced text> --query "edit to <rel>" --target-path <rel> --top 3 --mode strict --json` |
| Stop session delta | The same invocation, on supplied session-introduced lines (ADR-021 §2) |
| Numeric whole-file audit | `mneme check --memory <fixture memory> --source-file <path> --query "edit to <rel>" --top 3 --mode strict --json`, where `<rel>` is the audited file's run-root-relative path. No `--target-path` (the pinned CLI rejects it with `--source-file`) |

*Amended by Erratum 1 (§14b E1-a, E1-b).*

**What the pilot exercises.** PreToolUse and Stop do more than invoke the
matcher. The pilot exercises only the rows marked *exercised* below:

| Host responsibility | Pilot treatment |
|---|---|
| PreToolUse, shell or Stop host lifecycle | **Not exercised** |
| Input and introduced-delta construction | **Not exercised.** Synthetic input is supplied directly, not extracted from a live host |
| CLI invocation of the pinned implementation | **Exercised** |
| Observation classification under the shipped coherence rules (`assess_verdict`, ADR-033 §2) | **Exercised** |
| Host disposition (deny or allow) | **Not observed.** It is only *derived* (§5a) |

No pilot artifact may describe an implied strict-mode CLI denial as an
observed host denial. The pilot makes no live-host enforcement claim.

**Observation classes.** Every case yields exactly one classified
observation: `TRUSTED_COMPLETE`, `INCOMPLETE`, `UNTRUSTED` or `NOT_RUN`. The
classification reuses the shipped coherence rules and never uses a competing
parser.

### 5a. Two separate evidence streams

| Stream | Contents | Status |
|---|---|---|
| **Observed baseline** | The pinned CLI payload and exit code, the observation class, and the **current effective authority**, which is `BLOCK` for every finding that blocks in strict mode today (O-3). From these comes the **current implied disposition** | Observed CLI evidence. The host disposition is derived, not observed |
| **Simulated policy** | The frozen L2 declaration (`BLOCK_AUTHORIZED` / `ADVISORY_ONLY`), applied to the observed finding to give a **hypothetical ADR-035 disposition** | Methodology exercise only. Never an observed result |

**The streams are never merged.** A case where the current authority is
`BLOCK` but the simulated L2 is `ADVISORY_ONLY` is recorded in both:

- observed: `WARN`, exit 1, current implied disposition `DENY`;
- simulated: hypothetical disposition `ALLOW` with an advisory.

The simulated stream must never be presented as effective authority, as
observed enforcement, or as the current implementation's behaviour.
Enforcement metrics are reported **per stream** and labelled accordingly.

## 6. Labels, labellers and adjudication

| Label | Unit | Assigned by | Blinded to |
|---|---|---|---|
| **L1a** contract violation | case | Labellers A and B, each in a **context-isolated L1a session**, then an adjudicator | matcher output, the other labeller, all L1b material |
| **L1b** intent violation | case | Labellers A′ and B′, each in a **separate context-isolated L1b session** that has no access to any L1a pass, then an adjudicator | matcher output, the other labeller, all L1a material |
| **L2** blocking authority | rule | The **simulated decision owner**, from the written declaration frozen before authoring (§8) | cases and matcher output |
| **L3** criticality | **unique rule** | Two context-isolated labellers applying the **L3 rubric v0** (§8), then an adjudicator | matcher output |

**Rules:**

1. **Labelling passes are context-isolated.** A labeller is not assumed to be
   blind to its own earlier labels just because the passes are separate. L1a
   and L1b are therefore labelled in distinct sessions, and no session can
   reach the other pass. A′ and B′ are new sessions, never A and B resumed.
2. **Raw labels and the adjudication record are kept.** Every raw label,
   disagreement, `AMBIGUOUS` label and adjudication rationale is preserved.
   `AMBIGUOUS` is reported and excluded from detection scoring.
3. **L2 comes only from the frozen declaration.** It never comes from a
   labeller's preference. The declaration exercises the labelling procedure
   only and authorizes nothing (§5a).
4. **Agreement and ambiguity rules (S3 refinement):**
   - **Before adjudication.** Raw agreement and Cohen's κ are computed on raw
     labels, before adjudication.
   - **`AMBIGUOUS` stays in agreement.** κ treats `AMBIGUOUS` as a label
     category. It is never removed from agreement calculations to raise κ.
     Excluding it from detection scoring is a separate matter.
   - **Ambiguity is reported separately per stratum for L1a and for L1b.**
     The 15% ceiling allows at most 3 of 20 cases per label dimension and
     stratum.
   - **L3 agreement is computed over unique rules.** It is never computed
     over cases, because 20 cases need not give 20 independent L3
     observations.
   - **Undefined κ.** κ may be undefined, for example when both labellers
     give the same single value to every unit, so there is no variation. That
     is recorded as an **explicit methodology finding** with the observed
     agreement shown. It is never a silent pass.
   - **Label distributions and disagreement counts** are reported for every
     label, stratum and dimension.
   - **Precision.** At 20 units, one disagreement moves raw agreement by 5
     percentage points. Agreement figures are reported without implied
     precision.
5. **The adjudicator sees one dimension at a time.** For each disputed unit
   it receives only the disputed case, the applicable rule, the rubric for
   that dimension and the raw labels for that dimension. It sees no matcher
   output, no other dimension and no harness.

## 7. Roles and isolation

| Role | Who | Constraints |
|---|---|---|
| **Owner** | The repository owner | Approves the pin and the pre-authoring artifacts. Rules on ambiguities before the freeze. Holds the decryption key |
| **Fixture author** | A new, context-isolated session | Writes the pre-authoring artifacts (§8) and the cases. Sees no matcher output |
| **L1a labellers A, B** | Two new, context-isolated sessions | L1a only |
| **L1b labellers A′, B′** | Two further new, context-isolated sessions | L1b only, with no access to L1a |
| **L3 labellers** | Two new, context-isolated sessions. They may be the L1b sessions only if those have no L1a access | L3 over unique rules |
| **Adjudicator(s)** | New, context-isolated sessions, one per dimension | See §6 rule 5 |
| **Scorer** | A new, context-isolated session, not in any role above | Writes and pins the harness against the frozen manifest contract. Runs the two fresh executions (§9, P8) |
| **Orchestrator** | The session that drafted this charter, through the step 3 case freeze. From step 4 on, a clean coordination session (§14d, Erratum 3) | Coordinates only. It never authors, labels, adjudicates, scores or sees case material |

A different model family for labellers than for the author is recommended
but not required.

**Isolation contract:**

1. **Explicit allowlists.** Each role receives an explicit allowlist of
   source material and records an isolation statement listing everything it
   read.
   - **Fixture author:**
     - ADR-017, ADR-019, ADR-020 and ADR-034, for authoring syntax and
       rule-type semantics only;
     - ADR-035;
     - this charter.
   - **Labellers and adjudicators:**
     - the cases, rules and rubric for their dimension;
     - ADR-035 §9.
   - **Scorer:**
     - the manifest contract;
     - this charter;
     - the pinned implementation.
2. **No inherited context.** A new conversation does not by itself make a
   session isolated. Every role other than the orchestrator runs where it
   cannot inherit project context that could expose excluded evidence. That
   means none of the following:
   - repository or user agent-instruction files;
   - persistent agent memory;
   - retrieval of earlier conversations;
   - shared notes folders;
   - this repository's #879 / Gate A discussion.

   The isolation statement records how this was ensured.
3. **Excluded material for the fixture author and every labeller:**
   - `mneme/enforcer.py`, `mneme/rule_matcher.py`, `mneme/numeric_rule.py`
     and the hook source;
   - `tests/` fixtures for these mechanisms;
   - #879 and its comments;
   - any material from the private #879 evidence archive;
   - the #880 review history.
4. **Prior exposure disqualifies.** Any session that has read the 65 Gate A
   fixtures, their labels, the r2/r3 matchers, probes or scores, or the #879
   consumer corpus is disqualified from every role except orchestrator. So is
   the ADR-035 drafting session. Opening a new conversation does not cure
   prior exposure (S6).
5. **The orchestrator keeps its knowledge out of the pilot.** It may retain
   its existing knowledge of the #879 investigation. It must not introduce
   that knowledge into any authoring, labelling, adjudication or scoring
   material, and it relays only frozen artifacts and logistics.
6. **Held-out corpora and OA-DE-0 are prohibited for every role, including
   the orchestrator.**

**Disclosure.** The current matcher's behaviour classes are public. "Blind"
here means the cases and labels were not fitted to the implementation. It
does not mean the failure classes are unknown (§12).

## 8. Pre-authoring freeze (before the first case)

These artifacts are frozen, hashed and owner-approved at §10 step 2, after
the pin (step 1) and before any case is written:

1. **Rule-family specification.** It gives the families, the rule texts and
   a **unique rule identifier** for every rule in the synthetic corpus.
2. **Fixture memories.** These are synthetic `project_memory.json` files,
   validated under the pinned CLI. They contain no consumer text.
3. **Simulated authority declaration (L2).** It records `BLOCK_AUTHORIZED` or
   `ADVISORY_ONLY` for every unique rule, with a one-line rationale.
4. **L3 rubric v0.** It is a versioned definition of `CRITICAL`, with
   inclusion and exclusion examples. Any change after the freeze creates v1
   and is recorded.
5. **Manifest contract.** This is the schema the scorer works against. It
   freezes:
   - the **family-by-stratum coverage matrix**: which families apply to which
     stratum, and the near-miss, paraphrase and critical-seeding minimums
     from §4;
   - the **surface allocation**: each case's surface tag and supported
     invocation path, from §5;
   - the **unique-rule mapping** from each case to its rule;
   - **metric denominators, interval method and undefined-value handling**
     (§9a);
   - **critical-candidate coverage and final L3 coverage reporting**;
   - the **normalization contract** for P8: which volatile fields are
     excluded from the canonical summary, such as timestamps, durations and
     temporary paths;
   - the separate **harness-contract test set** (§9b).

Each artifact's SHA-256 and timestamp go into the freeze record (§11).

## 9. Pilot gates (methodology only)

The pilot passes only if **every** gate holds. A failed gate is a methodology
finding. It is recorded with its cause and shapes the formal-evaluation
design. It never becomes a reason to adjust matcher behaviour or weaken
enforcement policy, and it never becomes a reliability claim.

| Gate | Requirement |
|---|---|
| P1 Isolation | Every role meets the §7 isolation contract and has an isolation statement, covering allowlist, inherited-context controls and no barred material. L1a and L1b passes have no cross-access |
| P2 Freeze order | The chronology shows, in order: implementation pin (step 1), pre-authoring freeze (step 2), case freeze, label freeze, harness freeze, then unsealing, with the hashes recorded at each step |
| P3 Coverage | Every requirement in the frozen coverage matrix is verified: 20 cases per stratum; every applicable family; the near-miss, paraphrase and critical-seeding minimums; and the surface allocation. Merely naming all 13 families is not enough |
| P4 Label completeness | Every case has two raw L1a labels and two raw L1b labels, from separate isolated passes. Every unique rule has L2 and two raw L3 labels. Every disagreement is adjudicated per dimension or recorded `AMBIGUOUS` |
| P5 Ambiguity | `AMBIGUOUS` is at most 15% (at most 3 of 20) per stratum, **separately for L1a and for L1b**. Exceeding it is a rubric-clarity finding |
| P6 Agreement | Raw-label κ, with `AMBIGUOUS` as a category, is at least 0.40 for L1a and L1b per stratum and for L3 over unique rules. Undefined κ is an explicit finding, never a pass. A value below 0.40 is a label-design finding, not a matcher failure |
| P7 Scorability | Every case yields one classified observation with recorded provenance (pinned commit, invocation and surface tag). Non-trusted observations are counted, never silently dropped |
| P8 Reproducibility | Two **fresh executions** of the pinned implementation produce raw observations. Under the frozen normalization contract, the canonical scoring summaries are byte-identical. Re-scoring cached observations does not satisfy P8. Both raw-observation sets and both summary SHA-256 values are preserved |
| P9 Metric computability | Every *applicable* ADR-035 §9 metric is computed per stratum, surface and evidence stream (§5a), with intervals, by the frozen harness. Every undefined or inapplicable metric is reported with an explicit reason (§9a), never a manufactured number. The harness-contract tests (§9b) pass |
| P10 Separation | The results report separately: predicate conformance (L1a), detection validity (L1b), and enforcement correctness, with the latter split into the observed-baseline and simulated-policy streams. Operational denials are reported apart from violation denials. CLI-derived dispositions are never described as host outcomes |

The P5 and P6 floors apply to the pilot only (S3). They do not alter any
ADR-035 threshold.

### 9a. Undefined and inapplicable results

| Situation | Required result |
|---|---|
| No predicted positive findings in a cell | Precision **undefined** |
| No adjudicated positive cases in a cell | Recall **undefined** |
| No `CRITICAL` ∧ `BLOCK_AUTHORIZED` cases in a cell | Critical coverage **undefined** |
| Numeric stratum on an edit surface | **Not applicable** |
| No observed operational failures | Zero observed, **not proof of immunity** |
| Any host-disposition metric | **Host outcome not observed.** It is derived from the CLI only |
| κ with no label variation | **Undefined**, reported with observed agreement (§6 rule 4) |

The interval method is fixed in the manifest contract before authoring. The
default is the Wilson score interval for proportions, with the exact
binomial bound for zero-failure counts.

### 9b. Harness-contract tests

The scorer's handling of the following is exercised by a separate synthetic
**harness-contract test set**, frozen in the manifest contract:

- malformed payloads;
- `INCOMPLETE` and `UNTRUSTED` observations;
- `NOT_RUN`;
- zero denominators;
- operational failures.

These tests are **not** detection cases, do not count toward the 120, and are
not labelled.

## 10. Sequence and authorizations

Each step needs its own explicit owner authorization.

1. **Implementation pin.** Record the §5 pin. The default is `bfdcfadd`.
2. **Pre-authoring freeze.** The fixture author writes the §8 artifacts. The
   owner approves them, and their hashes are recorded.
3. **Case authoring and freeze.** The cases are written against the frozen
   spec and memories. The owner rules on ambiguities. The cases are sealed
   with opaque identifiers (§11).
4. **Labelling and label freeze.** The isolated L1a, L1b and L3 passes run,
   then per-dimension adjudication. The labels are sealed in a separate
   archive.
5. **Harness freeze.** The scorer writes the harness against the manifest
   contract, passes the harness-contract tests, and pins it by commit and
   SHA-256 in a **pre-scoring record**.
6. **Unseal and score.** Two fresh executions are run, followed by a
   metadata-only **pilot results record**.
7. **Methodology report.** It records:
   - the gate outcomes;
   - methodology corrections;
   - the proposed formal-evaluation design: at least 480 cases, critical
     sizing under O-7, and consumer-corpus treatment.

   It is reviewed before any formal evaluation is chartered.

A post-unsealing harness correction that changes any scored result is a
methodology finding. Re-runs on revealed cases are diagnostic only.

## 11. Custody and evidence artifacts

**Custody** follows the M4 method:

- a deterministic tar with a sealed `FILES.sha256`;
- encryption to the owner's OpenPGP key: for this pilot, the replacement
  custody key in §14c (Erratum 2), not the key recorded in the M4 charter;
- owner verification of the ciphertext and archive integrity.

Cases and labels are sealed **separately**. Labellers never see matcher
output, and the scorer never sees labels before the harness is pinned.

**Artifacts:**

1. **This charter** (public).
2. **Pin record** (public), from §10 step 1: the §5 commit, wheel,
   `pip freeze`, CPython and OS.
3. **Freeze record** (public, metadata only). It contains:
   - the SHA-256 values of the spec, memories, declaration, rubric and
     manifest contract;
   - the case and label archive hashes;
   - counts per stratum and per family;
   - the ambiguity rulings;
   - the isolation statements;
   - the chronology.
4. **Harness PR** (public), pinned by commit and SHA-256, with
   harness-contract test results.
5. **Pre-scoring record** (public), restating the pin and the harness pin.
6. **Pilot results record** (public, metadata only). It contains:
   - the gate outcomes P1–P10;
   - raw κ values, label distributions and disagreement counts per label,
     dimension and stratum;
   - ambiguity rates for L1a and L1b separately;
   - observation-class counts;
   - both canonical summary SHA-256 values;
   - every applicable metric, labelled *methodology exercise output, not a
     reliability result*, with enforcement metrics given **per evidence
     stream** (§5a);
   - every undefined or inapplicable result, with its reason (§9a);
   - one row for every false block, missed block and unauthorized allowance,
     by opaque `case_id`, giving stratum, family and surface.

   No case source, rule text beyond the public spec, or rationale is
   published.
7. **Private evidence** (owner custody, outside the repository). It holds:
   - both fresh-execution raw-observation sets, with execution provenance;
   - per-case JSONL;
   - raw labels for every pass;
   - adjudication records;
   - raw summaries.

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
- Access to the private #879 evidence archive or the r2 commit `853c9b03`
  by any role other than the orchestrator.
- Access to held-out corpora or OA-DE-0 by **any** role, including the
  orchestrator.

## 14. Owner rulings (accepted 2026-12-18)

| ID | Ruling | Where reflected |
|---|---|---|
| S1 | The pilot is synthetic only. Consumer-corpus measurement is deferred to the formal evaluation | §4, §13 |
| S2 | The pilot has 120 cases, 20 per stratum, with an intended 10 positive and 10 negative per stratum | §4 |
| S3 | Pilot method-health floors: `AMBIGUOUS` ≤ 15% per stratum, separately for L1a and L1b; raw-label κ ≥ 0.40 with `AMBIGUOUS` as a category; L3 over unique rules; undefined κ is an explicit finding. These are pilot-only and do not alter any ADR-035 threshold | §6, §9 |
| S4 | L2 comes from a written simulated authority declaration that the owner approves before authoring. It is reported only in the simulated-policy stream, never as effective authority or observed enforcement | §5a, §6, §8 |
| S5 | Matcher metrics are computed against the unchanged thresholds but carry no pass/fail and support no claim | §1, §3 |
| S6 | Every barred session, including the ADR-035 drafting session, is excluded from every role except orchestrator. Prior exposure is not cured by opening a new conversation. Inherited project context is excluded | §7 |
| S7 | The evaluated implementation is pinned before pre-authoring. The default is `bfdcfadd`, and any change needs documented owner approval | §5, §10 |

## 14a. Binding procedural clarifications (accepted 2026-12-18)

These clarifications bind the pre-authoring freeze (§8) and the harness
review (§10, step 5). Each must be shown to be met before its step proceeds.

### C1. Finding-to-rule attribution before simulated enforcement

*Applies to: §5a, §8 (manifest contract), harness review.*

- Every observed finding is attributed unambiguously to the synthetic rule that produced it before any simulated L2 outcome is computed. The aggregate CLI verdict alone never establishes attribution. Where attribution is not unambiguous, the simulated outcome is recorded as **indeterminate**.
- The observed-baseline critical-coverage denominator uses current effective authority. The simulated denominator uses the frozen L2 authority. Neither borrows the other's labels.
- Synthetic fixture identifiers are never presented as canonical Mneme rule identities.

### C2. Case-level comparison across fresh executions

*Applies to: §8 (normalization contract), P8.*

- For P8, the two fresh executions are compared case by case on observations, findings, attribution and derived dispositions *before* aggregate summaries are compared. Equal aggregates with differing case-level results fail P8.
- The normalization contract excludes volatile execution metadata only. It never excludes a meaningful behavioural difference.

### C3. Owner role and controlled disclosure

*Applies to: §7, §10, §11.*

- The owner necessarily has prior knowledge of the Gate A investigation. Owner approval and custody duties are therefore kept separate from the independent experimental roles. Owner approval must not bring previously observed failure cases into fixture content or labels.
- Before the harness freeze, the scorer receives only the manifest contract, this charter, the pinned implementation and the harness-contract test set. It never receives populated case or label material. Case and label archives are released only after the harness freeze, as recorded in the pre-scoring record.
- Excluded Gate A evidence is not reopened during the pilot. The held-out and OA-DE-0 exclusions stay absolute for every role.

**Also checked at the pre-authoring review:**

- **Label variation.** The unique-rule allocation gives enough rule and label
  variation for L3 agreement to be meaningful. Three critical candidates per
  stratum alone do not guarantee this.
- **Sampling assumptions.** The Wilson and exact binomial intervals are
  reported with their sampling assumptions. Synthetic cases that share a rule
  may be correlated, so the intervals are never read as population-level
  assurance.

## 14b. Erratum 1 (accepted 2026-12-19)

*Raised at the §10 step 2 pre-authoring review. It corrects the pilot
procedure only. It does not amend ADR-034 or ADR-035, change the pin, the
120-case budget, any gate or any threshold, or authorize any §10 step.*

**E1-a. Numeric audit invocation.** At the pin, `mneme check` requires
`--query`, and `--source-file` cannot be combined with `--input` or
`--target-path`. The original §5 numeric row omitted `--query`, so every
numeric case would have been refused by argument parsing. The row now passes
`--query "edit to <rel>"` and omits `--target-path`. A refusal caused by the
superseded row is a procedural defect, never experimental evidence. This does
not widen G1's scope or authorize any G2 enforcement claim.

**E1-b. Explicit retrieval size.** Every invocation passes `--top 3`, as
ADR-035 §9 specifies (`top=3`). This also equals the pinned default
(`DEFAULT_MAX_DECISIONS = 3`), so observed behaviour does not change. It is
stated so that the frozen invocation does not depend on a default.

**E1-c. Controlled disclosure of the rule-family specification.** The
specification contains author-only planning data (intended classes, family
carriers, critical seeding).

- Until the label freeze it reaches no labeller or adjudicator. Until the
  harness freeze it reaches no scorer.
- Before the harness freeze, the scorer works only from the manifest
  contract, the frozen input interfaces and schemas (rule-to-memory mapping,
  L2 declaration) and synthetic harness-contract substitutes containing no
  pilot rules, cases or labels (§14a C3). The real frozen inputs are released
  with the cases and labels after the harness pin, as recorded in the
  pre-scoring record.
- The public freeze record carries hashes and permitted metadata only. The
  specification's text is published only with explicit owner approval, and
  not before the harness freeze. §11's reference to "the public spec" is read
  subject to this erratum.

## 14c. Erratum 2 (accepted 2026-12-19)

*Raised during the §10 step 2 owner custody verification. It changes Stage 1
custody only. It does not amend ADR-034, ADR-035 or the M4 charter; it does
not change the pin, the 120-case budget, any gate, threshold or research
artifact; and it authorizes no §10 step.*

**Reason.** The step 2 sealed tar was encrypted, per §11, to the owner key
recorded in the M4 charter (primary
`88CE4C9F66A5F3CA7F1C0A484839E24F94E4F796`, encryption subkey
`C4370AB8829450C5`). The owner's private key for it is **temporarily
unavailable** on the owner's machine as of 2026-12-19. It is not lost,
compromised or revoked. The ciphertext hash was owner-verified; decryption was
not possible.

**E2-a. Replacement custody key.** For ADR-035 Stage 1 custody, the owner key
is the replacement key generated locally by the owner on 2026-12-19:

| Key | Fingerprint |
|---|---|
| Primary (sign, certify) | `603F8BD48E636AAD49DFA7F784F2C474CDDC5B99` |
| Encryption subkey (cv25519) | `F193B27585EB9454AEF3E6B821B22F6BE11F6E39` |

The owner holds the only private key, has an offline backup and a revocation
certificate, and demonstrated before use that the backup restores and decrypts.
The orchestrator holds only the public key, in a separate public-key-only
keyring, and encrypts to the encryption subkey exactly.

**E2-b. Original commitments preserved.** The original ciphertext and its
commitment, the plaintext tar commitment (published before any re-encryption)
and the original key reference are retained indefinitely. The same tar,
byte-for-byte, is re-encrypted to the replacement key, and that ciphertext's
SHA-256 is committed before the owner verifies it. Verification must
reproduce the original tar and inner-manifest commitments.

**E2-c. Scope.** This erratum does not revoke the original key, alter any M4
or G2-1 commitment, authorize access to held-out evidence, or authorize
step 3. Later Stage 1 archives (cases, labels) are encrypted to the
replacement key unless a later erratum says otherwise.

## 14d. Erratum 3 (accepted 2026-12-19)

*Raised at the §10 step 3 case-authoring review. It changes Stage 1
coordination and audit procedure only. It does not amend ADR-034 or ADR-035;
it does not change the pin, the 120-case budget, the cases' allocation, any
gate, threshold or research artifact; and it authorizes no §10 step.*

**E3-a. Recorded deviation.** During step 3, the orchestrator's automated
audit of the fixture author's transcript printed about a dozen short
fragments that occur inside case inputs (URL-like and path-like tokens). No
case file was opened. The orchestrator holds no labelling, adjudication or
scoring role, the author never received matcher output, and the incident was
disclosed before the case freeze. It is nonetheless a deviation from §7
("never ... sees case material"). It is recorded permanently, without the
fragments, in the case-freeze record and the methodology report. P1 is never
reported as an unqualified pass. The detailed incident evidence stays in
owner custody.

**E3-b. Clean coordination session.** From §10 step 4 onward, a new
coordination session coordinates the pilot. It inherits no project context
(§7 rule 2), has not seen case material, the #879 investigation, Gate A
evidence or the drafting history, and receives only frozen artifacts,
metadata and logistics. The session that drafted this charter and
coordinated steps 1–3 is excluded from labelling, adjudication, scoring and
from supplying any substantive interpretation to those roles. It may still
carry out owner-directed custody mechanics on sealed archives without
opening them.

**E3-c. Redacted audits.** Transcript and isolation audits keep checking every
relevant tool call (paths, tool permissions, commands, outside access), but
report only redacted findings. They never print tool-input bodies, file
content or case text.

## 15. Review history

- **Draft (2026-12-18).** Submitted for review.
- **First review (2026-12-18): REVISE, limited to R1–R6.** The methodology,
  pilot size, synthetic-only scope and CLI-level scope were approved in
  principle.
  - R1: separate observed-baseline and simulated-policy streams (§5a).
  - R2: agreement and ambiguity refinements (§6 rule 4, P5, P6).
  - R3: implementation pin before pre-authoring, with memories and the
    manifest contract frozen before authoring; §5, §8, §10 and P2 aligned.
  - R4: context-isolated L1a and L1b passes, allowlists, inherited-context
    restrictions, per-dimension adjudication, and a held-out and OA-DE-0 ban
    for all roles (§7, §13).
  - R5: frozen coverage matrix, undefined-value handling and harness-contract
    tests (§8, §9a, §9b, P3, P9).
  - R6: CLI observations distinguished from host dispositions; two fresh
    executions with a normalization contract (§5, P8, P10).
- **Second review (2026-12-18): APPROVE.** R1–R6 were resolved. Clarifications
  C1–C3 and two pre-authoring checks were recorded for the pre-authoring
  freeze and harness review (§14a).
- **Owner acceptance (2026-12-18).** S1–S7, P1–P10 and C1–C3 were accepted.
  No §10 step is authorized by this acceptance.
- **Step 2 pre-authoring review (2026-12-19): REVISE, freeze on hold.** The
  review found blockers B1–B8 in the v0 pre-authoring artifacts. B1 (numeric
  invocation) and the disclosure ruling on open question OQ-13 need charter
  corrections, proposed as Erratum 1 (§14b). The other blockers are artifact
  corrections and do not change this charter.
- **Step 2 v1 re-review and owner acceptance (2026-12-19).** The reviewer
  recommended accepting Erratum 1. Theo Valmis accepted it. Remaining step 2
  items are artifact corrections only. No §10 step beyond step 2 is
  authorized.
- **Step 2 custody recovery (2026-12-19).** The owner could not decrypt the
  sealed archive because the original key was temporarily unavailable. The
  reviewer approved a replacement-key recovery plan, which requires Erratum 2
  (§14c) to be accepted before re-encryption. Theo Valmis accepted Erratum 2
  on 2026-12-19.
- **Step 3 case-authoring review (2026-12-19): conditional approval.** The
  allocation and the 120 cases were kept. One case was corrected to use an
  invented library name (A3). The orchestrator's incidental exposure to case
  fragments was ruled a procedural isolation deviation, and Erratum 3 (§14d)
  records it and moves coordination to a clean session from step 4. Theo
  Valmis accepted the rulings and Erratum 3 on 2026-12-19.
