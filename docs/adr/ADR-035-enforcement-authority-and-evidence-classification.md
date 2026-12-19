---
id: ADR-035
title: "Enforcement Authority and Evidence Classification"
status: proposed
priority: foundational
date: 2026-12-18
scope: enforcement.authority_classification
---

# ADR-035: Enforcement Authority and Evidence Classification

**Status:** Proposed. This is a design contract for review. It authorizes no
implementation, migration or behaviour change, and amends no accepted ADR.
**Date:** 2026-12-18
**Deciders:** Theo Valmis
**Reviewer:** Sol (Mneme Core reviewer). This revision incorporates the
reviewer's 2026-12-18 refinements and the PR #880 review items R1–R6.
**Related issues:** #879 (P0, remains open), #150

---

## Context

### The incident

#879 is a P0 defect. A multi-term `"no X"` constraint raises `WARN` if any
single significant word of it appears in the checked text. Strict mode blocks
on `WARN` at every enforcement surface. As a result, a one-line file such as
`Post 440192 was trashed.` blocks Stop. In one consumer repository, 321 of
1,237 files (26%) would block Stop if a session edited them.

Two rounds of replacement lexical matching failed independent blinded
validation. The fixed Gate A thresholds are precision ≥ 0.80 and recall
≥ 0.75.

| Matcher | Precision | Recall |
|---|---|---|
| Current, v0.12.0 | 0.481 | 0.781 |
| r2 | 0.733 | 0.688 |
| r3 | 0.774 | 0.750 |

Lexical tuning was stopped. The investigation posted on #879 (2026-12-18)
found that the defect is architectural, not only a matcher defect.

### The architectural finding

Four properties decide whether Mneme should stop an agent. Only some of them
are separated today.

| Property | Question | Canonical owner today | Separated? |
|---|---|---|---|
| **Decision authority** | Is this an active, canonical decision? | ADR-023/030/031; ADR-027 for proposals | Yes. Settled at projection |
| **Applicability** | Does the rule govern this artifact? | ADR-020 (typed rules only) | Partly. Legacy rules use retrieval rank as a stand-in (ADR-017 D4) |
| **Detection evidence** | What did the matcher establish? | ADR-019 §5, ADR-034 §4 (typed rules only) | Partly. Legacy findings do not record how they matched |
| **Enforcement (blocking) authority** | Is Mneme authorized to stop execution on this finding? | None | **No.** It comes only from the global `strict`/`warn` mode |

Operational availability (ADR-033 `open`/`closed`) is a fifth, independent
dimension. It is already separated, and it stays separated.

### Where the current implementation conflates them

These are code-path observations at `27f5c466`.

- **Severity comes from the record field.** In `mneme/enforcer.py`,
  `check_prompt` assigns `FAIL` to typed rules and anti-patterns, and `WARN`
  to `"no X"` constraints. The `Violation` does not record whether a finding
  came from an exact typed literal, a whole phrase or one incidental word.
- **One scalar verdict.** `check_prompt` reduces all violations to
  `max(severity)`.
- **Strict exit codes.** In `mneme/cli.py`, `_EXIT_CODES_BY_MODE` gives
  strict `WARN` exit 1 and `FAIL` exit 2. Any exit-code consumer blocks on
  both. Exit 1 also collides with an uncaught crash (ADR-033 §2).
- **Verdict-level blocking.** In `mneme/integrations/claude_code/hook.py`,
  `_BLOCKING_VERDICTS = {"WARN", "FAIL"}` drives blocking at:
  - PreToolUse direct writes, which share `_run_check` with the ADR-021
    class-A shell preflight;
  - the Stop session delta (`stop_event`);
  - ADR-034 §8 mixed handling.
- **The same contract is copied across consumers:**
  - the ADR-033 trusted gate (`scripts/ci/adr033_c4_gate.py`, rule R1: a
    strict `WARN` is a strict `VIOLATION`);
  - the Codex CLI gate and Stop audit;
  - the Agent SDK, LangChain, Kiro, Hermes, Antigravity and OpenCode
    adapters.
- **Legacy blocks cannot bind evidence.** `Violation.rule_id` and
  `decision_version_id` are set for typed rules only. A legacy finding that
  blocks Stop therefore cannot satisfy ADR-029 binding dimensions 4 (rule)
  and 6 (attributable outcome). The block is exercised without any evidence
  identity behind it.

ADR-026 already applies this discipline to Audit: installed deterministic
enforcement is authoritative evidence, and merely descriptive structure is
not enforcement. ADR-035 proposes the same discipline for runtime blocking.

### Why the simple remedies are rejected

| Remedy | Why it is rejected |
|---|---|
| Keep strict semantics and tune the matcher | Failed independent validation twice. Each heuristic fixed only the case that motivated it |
| Make multi-term prose constraints advisory | Uses term count, a matcher property, as a proxy for authority. The affected consumer's multi-term constraints include `no hardcoded secrets` and `no API keys in code`, which would silently stop blocking. ADR-017 D6 already calls term count an interim proxy |
| Block on typed rules only, starting now | Removes 7 of the 8 blocking rules in Mneme's own memory and every legacy rule in consumer memories. Much prose has no typed form yet (ADR-026 REQUIRES_MODELLING) |
| Put advisory findings in `mneme.check/v1` | Every v1 encoding either fails existing coherence checks or makes v1 consumers record a verified PASS for a potential violation (§6) |

## Decision (proposed)

### 1. Four properties stay separate; blocking authority is a policy over the other three

1. **Decision authority** stays where ADR-023/030/031 put it. ADR-035 adds no
   authority source and does not change lifecycle semantics.
2. **Applicability** stays where ADR-020 puts it for typed rules. For legacy
   rules, ADR-017 D4 retrieval gating remains the only admission mechanism.
   ADR-035 records that fact as a property of the finding. It does not change
   retrieval.
3. **Detection evidence** becomes an explicit, recorded property of every
   finding (§2).
4. **Blocking authority** becomes an explicit, declared property (§3). It
   does not stand alone. A finding may block only when all four of these
   hold:
   - its decision is active under canonical decision authority;
   - its rule is applied (ADR-020 `APPLIED`, or admitted under ADR-017 for a
     legacy rule);
   - the governing authority declaration permits its detection class to
     block;
   - the violation mode is `strict`.
5. **Operational availability** (ADR-033) stays independent. It decides how
   unevaluated or untrusted operations are handled. It never turns a finding
   into a block, and it never turns an absence of findings into a PASS.

The principle: decision authority establishes what must be respected,
detection evidence establishes what has been observed, and enforcement
authority establishes what action is justified.

### 2. Detection classes describe the mechanism that produced a finding

Every finding carries exactly one detection class. The classes describe
today's mechanisms. ADR-035 changes no matcher.

| Detection class | Produced today by | Matching semantics owner |
|---|---|---|
| `TYPED_DETERMINISTIC` | `FORBID_LITERAL`; `FORBID_NUMERIC_ABOVE` with matcher status `RECOGNIZED` or `PARTIAL` | ADR-019, ADR-034 |
| `LEXICAL_SINGLE_TERM` | single-term anti-patterns; single-term `"no X"` constraints | ADR-017 D3 |
| `LEXICAL_PHRASE` | multi-term anti-patterns (complete ordered term sequence) | ADR-017 amendment items 7–8 |
| `LEXICAL_ANY_TERM` | multi-term `"no X"` constraints (any significant term) | ADR-017 amendment item 9 (unchanged) |

A detection class is evidence about *how* a finding was produced. It is
**not** a reliability verdict.

- Deterministic matching is not the same as correct violation detection.
  `FORBID_LITERAL` cannot tell a quoted negative example from a use
  (ADR-020 §11).
- No class is presumed reliable just because it is outside #879. Only the
  evaluation in §9 establishes reliability.

### 3. Blocking authority is declared through canonical decision authority

1. **Values.** An authority declaration is either `BLOCK` or `ADVISORY`. A
   `BLOCK` finding may block in strict mode. An `ADVISORY` finding is
   reported and recorded, and never blocks.
2. **Where it is declared.** The proposal is **per canonical rule**, as part
   of the governed rule record (ADR-023 §10, ADR-030 §7). Any default,
   whether by rule type or by repository, must itself be an explicit,
   governed declaration. It is never an implicit fallback.

   This property is called **enforcement authority**. It is distinct from
   ADR-030 §9a `binding_authority` (`version | protection | legacy_unknown`).
   That field records why a rule binding exists and whether it may lapse
   across version evolution. It does not decide whether a finding may block.
3. **Who may change it.** Only the canonical decision-authority process that
   may change the rule itself: ADR import of an accepted ADR, or an explicit
   authority operation. None of these may create, raise or lower it:
   - an MCP proposal (ADR-027);
   - producer metadata;
   - retrieval;
   - a CLI flag;
   - an environment variable;
   - an adapter setting;
   - schema selection;
   - an Audit classification.
4. **The legacy default preserves today's behaviour.** Until an authorized
   migration, every finding that blocks in strict mode today keeps an
   effective authority of `BLOCK`. This covers typed rules, anti-patterns
   and `"no X"` constraints. ADR-035 alone changes no block.
5. **Relationship to waivers.** A DG1B2 waiver (ADR-031) is a
   context-specific exception to a decision. An authority declaration is a
   rule-level enforcement property. They are distinct.
   - ADR-035 is not a waiver mechanism and does not unblock DG1B2b.
   - Changing a declaration is a governance change to the rule, not an
     exception to it.
6. **Legacy fields are not canonical rules.** ADR-023 §4 says prose does not
   automatically become an enforcement rule. Legacy
   `constraints`/`anti_patterns` are Tier 1 decision-version content
   (ADR-030 §6). They are not canonical rules and have no `rule_id`.
   - **Recommended (O-2(c)):** legacy findings use only the governed legacy
     default in item 4, until an authorized migration types them or gives
     them a lineage of their own.
   - **No manufactured identities.** Canonical rule identities must not be
     derived from array positions, text hashes or retrieval results.
   - **Evidence reference is not identity.** A legacy finding may carry a
     reproducible *evidence reference* that identifies what was evaluated:
     `decision_id`, `decision_version_id`, the field, and the version's
     `content_digest`. That reference is not a canonical rule identity and
     does not satisfy ADR-029 rule binding (§8a).
   - Options (a) and (b) in O-2 are deferred to a separate lineage
     investigation.
7. **Authority revisions are attributable, and rule identity is stable
   (O-8).** A change of enforcement authority does not change `rule_id`.
   This follows ADR-030 §9a's precedent: `binding_authority` is not part of
   `rule_id` either. Evidence must still distinguish enforcement before and
   after the change.
   - **Candidate reuse, to be validated before any new identifier is
     proposed:** carry enforcement authority on the immutable Tier 2 rule
     binding (ADR-030 §6, §8), so that a revision is a new binding attributed
     to a decision version and an authority operation.
   - **Open validation question:** does ADR-030 allow a new version
     occurrence, or a new binding, when the Tier 1 `content_digest` is
     unchanged?
   - **Rejected carrier: Tier 3 mutable metadata.** It would let a later
     change rewrite how historical evidence reads, which AC10 forbids.

### 4. Three outcome dimensions, composed without a single precedence ladder

A check result has three separate dimensions. Every individual finding and
evaluation stays visible, whatever the composed outcome.

| Dimension | Values (conceptual, not final enums) | Meaning |
|---|---|---|
| **Evaluation completeness** | `EVALUATED`, `PARTIAL`, `UNEVALUATED`, `NOT_STARTED` | Whether the applicable rules were evaluated. `PARTIAL` means some applicable rules were evaluated while others were not: ADR-034 `PARTIAL`/`MATCHER_UNEVALUATED`, or ADR-020 `UNKNOWN`, alongside evaluated rules. `NOT_STARTED` means no evaluation ran, for example because the operation was refused before checking |
| **Findings classification** | `NONE`, `ADVISORY`, `VIOLATION`, `MIXED` | What was found, by effective authority. `VIOLATION`: at least one finding with `BLOCK` authority. `ADVISORY`: only `ADVISORY` findings. `MIXED`: both |
| **Enforcement disposition** | `ALLOW`, `DENY` | What the surface does. One value only |
| **Denial causes** (a set, recorded independently) | `AUTHORIZED_VIOLATION`, `AVAILABILITY_FAILURE`, `TRUSTED_SURFACE_REFUSAL` | Why the surface denies. A disposition of `DENY` carries one or more causes. Every cause that applies is recorded |

A trusted-surface refusal (ADR-033 §5) is a **denial cause**, not an
evaluation-completeness value and not a rule outcome. The host can deny an
operation once while every independent reason for the denial is preserved.

**Composition rules (normative for the draft):**

1. **No dimension is derived from another by precedence.** Event-level
   values are summaries over per-finding and per-rule records, which are
   always carried in full.
2. **`AUTHORIZED_VIOLATION`** is recorded only in strict mode, for a finding
   whose four properties satisfy §1.4. `warn` mode never records it.
3. **`AVAILABILITY_FAILURE`** is recorded only under ADR-033 `closed`
   availability, for an unevaluated applicable check.
   **`TRUSTED_SURFACE_REFUSAL`** is recorded only for an ADR-033 §5
   trusted-surface refusal. Neither is ever counted as a violation.
4. **The disposition is `DENY` exactly when at least one denial cause is
   recorded.** All causes that apply are kept. None hides another.
5. **An advisory never suppresses an authorized block, and a block never
   erases advisories or unevaluated rules** (AC8).
6. **No verified PASS without complete evaluation and no findings.**
   - `ALLOW` with findings classification `ADVISORY` is not a PASS.
   - `PARTIAL` + `NONE` + `ALLOW` is also not a verified clean result. Some
     applicable rules were not evaluated.
   - A clean or verified result requires `EVALUATED` + `NONE` (AC1, AC6).
7. **ADR-034 §8 (M-a) is preserved.** A trusted, correctly bound violation
   with `BLOCK` authority stays actionable when other rules are unevaluated.
   An unknown result alone never denies, except under `closed` availability.

ADR-035 defines these dimensions and how they compose. Final field names,
enums and exit codes are chosen only after this composition, and the
activation contract in §7, have been reviewed (§12, O-4).

### 5. Surface semantics

| Surface | Today (v1) | Under ADR-035, once activated |
|---|---|---|
| CLI `mneme check` | Strict exit 0/1/2 from a scalar verdict | v1 table unchanged. v2 exit derived from the enforcement disposition, not from findings; exact codes are O-4 |
| CI trusted gate (ADR-033 §5) | Strict: trusted `WARN`/`FAIL` is a `VIOLATION` (R1) | v1 consumer unchanged. A v2 consumer denies on any denial cause, reports advisories, and keeps refusals and `UNEVALUATED` as ADR-033 defines them |
| PreToolUse direct writes | Blocks on a `WARN`/`FAIL` verdict | Blocks per finding on effective authority. Introduced delta (ADR-018) unchanged |
| Shell class-A preflight (ADR-021) | Same path as PreToolUse | Same as PreToolUse. Class B/C handling unchanged |
| Stop session delta (ADR-021) | Records an offender on a `WARN`/`FAIL` verdict | Records an offender only on `AUTHORIZED_VIOLATION`. Advisories go through the bounded note path (#870) and the evidence record, never as blocks. Baseline and repair semantics unchanged |
| Other adapters | Trusted `WARN`/`FAIL` in strict → deny | Unchanged on v1. Each adapter migrates to v2 separately |
| Decision Authority (ADR-023/030/031) | No blocking-authority concept | Owns authority declarations. Lifecycle and precedence unchanged |
| Decision MCP (ADR-027) | Proposals are never enforceable | May expose effective authority read-only. Proposals and producers cannot set or change it |
| Audit (ADR-026) | Protected only when deterministic enforcement is installed | Unchanged by this draft. An `ADVISORY`-only typed rule does not establish blocking protection (O-6). The ADR-026 amendment this requires is recorded, not made (§8b) |
| Evidence (ADR-029) | Legacy blocks cannot be bound | Only an authorized violation that satisfies every ADR-029 binding dimension counts as relevant enforcement observed. An advisory counts as execution observed plus a recorded finding. Legacy provenance alone does not qualify (§8a) |
| ConflictDetector | Text-only conflict evaluation | Unchanged |
| Frozen benchmark | Layer 1 freeze | Unchanged. No fixture changes without the freeze amendment procedure |

### 6. `mneme.check/v1` is frozen; classification requires opt-in `mneme.check/v2`

The v1 coherence rules are fixed in ADR-033 §2, in
`hook._payload_inconsistency` and in `scripts/ci/adr033_c4_gate.py`:

- PASS carries no violations.
- WARN carries one or more WARN-only violations.
- FAIL carries at least one FAIL.
- Strict exit codes are PASS 0, WARN 1, FAIL 2.
- Unknown additive keys are allowed.

So v1 cannot carry a strict-mode advisory:

1. **An advisory in `violations` under PASS** is rejected as incoherent and
   becomes UNEVALUATED.
2. **An advisory as WARN** exits 1, so every consumer blocks. That is
   today's behaviour, not an advisory.
3. **An additive `advisories` key under PASS** is coherent. v1 consumers
   would ignore the key and record a verified PASS for a potential
   violation. This is a silent weakening, and it is forbidden.

**Decision:**

- For v1 requests, v1 output stays byte-identical, including every finding
  currently emitted as WARN or FAIL.
- Only `mneme.check/v2`, requested explicitly, carries classification.
- No v1 deprecation deadline is set.

### 7. Schema negotiation is separate from enforcement-policy activation

1. Requesting v2 changes **only the representation**. For the same memory,
   input and mode, a v2 result reports the same enforcement disposition that v1
   would imply (AC9).
2. Changing what blocks requires a separate canonical authority operation
   (§3.3). It never comes from the output format, a consumer upgrade or an
   adapter.
3. None of these ever downgrades enforcement (AC7): an unsupported or
   unknown schema version, a malformed authority declaration, or a mismatch
   between the requested and produced versions. Each is handled as an
   untrusted observation under ADR-033 §2.

#### 7a. Activation compatibility across v1 and v2

Before any migration, v1 and v2 imply the same enforcement. After an
authorized `BLOCK` → `ADVISORY` change, they could diverge. A v1 consumer
still receives `WARN` and blocks, while a v2 consumer allows. The schema
version would then be acting as an implicit policy selector, which is
forbidden. The activation contract is:

1. **No activation on v1-dependent surfaces.** An enforcement-policy change
   that `mneme.check/v1` cannot represent faithfully must not be activated on
   an enforcement surface that depends on v1. Before activation, the affected
   surfaces must be identified and shown to be compatible.
2. **Unsupported consumers never weaken.** A consumer that cannot represent
   the activated policy must either keep the previously authorized policy or
   refuse the activation. For v1, keeping the previous policy means the
   finding is still emitted as `WARN`/`FAIL`, and strict v1 still blocks. A
   consumer must never silently select a weaker policy.
3. **Schema negotiation never activates or rolls back a policy.** Activation
   and rollback are canonical authority operations, recorded with their scope.
4. **Activation scope is decided explicitly, not during implementation.**
   - Draft position (O-9): activation is **per policy root**. That is the
     repository boundary that ADR-020 §5 already derives for canonical
     memory, recorded as a canonical authority event.
   - The event names the minimum consumer contract it requires.
   - Surface-specific activation is not proposed, because it would let two
     surfaces in one repository enforce the same canonical decision
     differently.
5. **The divergence is visible.** While a policy root has an activated
   change that some consumers cannot represent, every result says so.
   - v1 may carry an informational additive key. The key never changes the
     v1 verdict, exit code or coherence.
   - v2 records the activation state.
   - This makes the remaining divergence, which errs on the safe side, an
     observable condition, not a hidden one.

How Mneme learns which consumers serve a policy root is unresolved (O-10).
Until it is resolved, activation cannot satisfy item 1 and is not proposed
for implementation.

### 8. Legacy migration is out of scope

- No legacy rule changes authority under this ADR.
- Every migration needs its own approved change through canonical decision
  authority. This includes legacy-to-typed, `BLOCK` to `ADVISORY` and
  default changes.
- Consumers' canonical memories belong to their owners' authority. Mneme
  must not reinterpret or rewrite them. The #879 constraint stays as its
  owner authored it.

### 8a. Evidence attribution is not relaxed

- Legacy blocking gains explicit detection and effective-authority
  provenance. This improves traceability. It does not by itself establish
  canonical rule identity or satisfy ADR-029 binding requirements.
- A legacy block stays ineligible for "relevant enforcement observed" unless
  every existing ADR-029 binding dimension is satisfied.
- Missing binding dimensions stay explicit. ADR-035 does not relax any
  evidence qualification requirement.

### 8b. Audit protection (recorded future amendment, no change now)

- **An `ADVISORY`-only typed rule does not establish blocking protection.**
  It can provide detection coverage. It cannot support a claim that
  prohibited behaviour will be prevented.
- **A typed rule with `BLOCK` authority remains potentially Protected,**
  subject to the existing ADR-026 requirements.
- **ADR-026 classifications do not change under this ADR.** Activating any
  `ADVISORY` typed rule requires a prior ADR-026 amendment. That amendment
  must assess whether Audit vocabulary can represent advisory coverage
  without a misleading protection claim.

### 9. Evaluation methodology (frozen before any scoring)

**Purpose.** To measure the reliability of each detection mechanism and the
consequences of each candidate authority policy. Evaluation informs
authority decisions. It never grants or revokes authority (AC5).

**Unit.** A (change, rule) case, evaluated through the real hook-shaped
path: query `edit to <rel>`, `top=3`, strict mode, introduced delta. Each
case is tagged by surface: PreToolUse/shell preflight or Stop.

**Labels.** All labels are blinded to matcher output. Raw labels,
disagreements, ambiguous cases and authority provenance are preserved.

| Label | Unit | Values | Source |
|---|---|---|---|
| L1a contract violation | case | `VIOLATION`, `NO_VIOLATION`, `AMBIGUOUS` (reported, not scored): does the occurrence violate the *authored enforcement contract*, that is, the rule's predicate as written? | two independent blinded labellers and a third blinded adjudicator |
| L1b intent violation | case | `VIOLATION`, `NO_VIOLATION`, `AMBIGUOUS`: does the change violate the *underlying engineering intent* of the decision? | two independent blinded labellers and a third blinded adjudicator, labelled separately from L1a |
| L2 blocking authority | rule | `BLOCK_AUTHORIZED`, `ADVISORY_ONLY` | an approved authority declaration, or an explicitly defined simulated decision owner. Never a reviewer's preference |
| L3 criticality | rule | `CRITICAL` (secrets, credentials, authentication, injection, data exposure), `NON_CRITICAL` | a versioned rubric, independent review and canonical owner approval |

**Strata.** Results are reported per stratum and never pooled:

- typed `FORBID_LITERAL`;
- typed `FORBID_NUMERIC_ABOVE` (supported surfaces only);
- single-term `"no X"` constraints;
- multi-term `"no X"` constraints;
- single-term anti-patterns;
- multi-term anti-patterns.

**Sizes.**

- **Methodology pilot: about 120 cases.** It validates fixture design,
  labelling, scoring and evidence capture. It cannot inform any default.
- **Formal evaluation: at least 480 scored cases** (6 strata × 40 positive
  and 40 negative). The count excludes unresolved ambiguous cases. It is a
  floor, not a statistical guarantee.
- **Critical controls are sized separately,** from the required assurance
  level. With zero observed failures, the one-sided exact 95% upper bound on
  the failure probability is `1 − 0.05^(1/n)`:

  | Cases (n) | Upper bound |
  |---|---|
  | 40 | 7.2% |
  | 100 | 3.0% |
  | 299 | 1.0% |

  The required bound is an owner decision (O-7). The recommended initial
  research target is a **1% one-sided upper bound at 95% confidence**. That
  requires **299 independent critical violation cases with zero missed
  blocks**. This is a research acceptance target, not a production security
  guarantee, and it needs Theo's explicit approval.
- **Critical cases must be independent.**
  - Repeated variants of one underlying fixture do not count as independent
    trials without justification.
  - Critical cases must not be pooled across substantially different
    enforcement mechanisms to reach the sample size.

**L1a and L1b are reported separately, never merged.** A typed literal can
match its authored predicate correctly even when a reviewer judges that
occurrence harmless in context.

- Matcher correctness is scored against L1a.
- Fitness of the contract to the decision's intent is scored against L1b.

Conflating the two would hide exactly the distinction this ADR exists to
draw.

**Sources and isolation.**

- Fixtures are written by an author who has not seen the 65 Gate A
  fixtures, their labels or any matcher output.
- The Gate A fixtures are development and regression evidence only, and
  are excluded.
- Balanced synthetic fixtures cannot establish population-level precision
  or false-block frequency. Consumer-corpus measurements are reported
  separately, anonymised and kept private.
- Held-out corpora and OA-DE-0 are not accessed.

**Metrics.** Reported per stratum and surface, with 95% intervals.

| Metric | Definition |
|---|---|
| Detection precision / recall | Against L1a, with L1b reported alongside. **Thresholds unchanged: precision ≥ 0.80, recall ≥ 0.75** |
| False-block rate | blocked ∧ `NO_VIOLATION` ÷ blocked, reported against L1a and L1b separately; also per 1,000 benign changes (consumer corpus) |
| Missed-block rate | `VIOLATION` ∧ `BLOCK_AUTHORIZED` ∧ not blocked ÷ (`VIOLATION` ∧ `BLOCK_AUTHORIZED`) |
| Advisory coverage | `VIOLATION` surfaced as a block or an advisory ÷ `VIOLATION` |
| Critical violation coverage | `CRITICAL` ∧ `VIOLATION` blocked ÷ `CRITICAL` ∧ `VIOLATION` |

In the missed-block, advisory-coverage and critical rows, `VIOLATION` refers
to L1b (intent), with the L1a variant reported alongside. Cases, labels, the
scorer and any new thresholds are hashed and frozen before scoring. Existing thresholds are not replaced retrospectively.

### 10. Acceptance criteria for any implementation charter

These criteria bind any implementation that claims to realize this ADR. They
are proposed for review and are not yet binding.

- **AC1 No silent PASS.** Every finding that current `main` emits is, under
  the candidate, either blocked or recorded as an advisory. Each keeps its
  individual identity in the payload and the evidence record: decision, rule
  or legacy field, trigger and detection class. Aggregate counts are not
  enough. A `PARTIAL` evaluation with no findings is never reported as a
  verified PASS. This is proven by a deterministic differential test, not by
  sampling.
- **AC2 v1 parity.**
  - **Before any activation:** for every v1 consumer, the following are
    unchanged on the frozen benchmark and on an ADR-033 fixture matrix:
    - payloads (byte-identical);
    - exit codes;
    - blocking decisions;
    - availability behaviour;
    - evidence semantics.
  - **After an authorized activation:** v1 consumers keep the previously
    authorized policy (§7a.2). Any v1 difference is limited to the
    informational activation key, which never changes verdict, exit code or
    coherence.
- **AC3 Authority provenance.** No block happens without an effective
  authority traceable to an active canonical decision. Tests show that
  authority cannot be created, escalated or downgraded from any
  agent-editable, producer, proposal, CLI, environment, adapter or schema
  surface.
- **AC4 Critical coverage.** There are zero observed unauthorized allowances
  of `CRITICAL` ∧ `BLOCK_AUTHORIZED` violations. The exact upper bound is
  reported at the owner-approved sample size.
- **AC5 Default blocking eligibility and authority.**
  - A detection stratum is eligible for consideration as a default blocking
    mechanism only if it meets the frozen independent precision and recall
    thresholds and every applicable critical-coverage requirement.
  - Passing these thresholds does not itself authorize blocking.
  - Failing them does not automatically downgrade existing blocking
    controls.
  - Default policies, and changes to existing enforcement authority, require
    explicit approval through the canonical decision-authority process.
  - Any exception that permits blocking on a mechanism that fails the
    reliability criteria must be separately authorized, justified,
    attributable and visible in the evidence record. It must not be
    represented as having passed them.
- **AC6 Evidence.**
  - Advisory findings never count as relevant enforcement observed
    (ADR-029).
  - Advisory findings never inflate an enforcement-assurance metric.
  - Legacy detection and authority provenance alone never establish ADR-029
    binding eligibility (§8a).
- **AC7 Negotiation safety.** None of the following ever silently
  downgrades enforcement:
  - an unsupported schema version;
  - a malformed authority declaration;
  - a version mismatch;
  - a consumer that cannot represent an activated policy.

  Such a consumer keeps the previously authorized policy or refuses
  (§7a.2).
- **AC8 Mixed findings.**
  - An advisory never suppresses an authorized violation.
  - An authorized violation never erases advisory or unevaluated evidence.
  - Simultaneous denial causes are all recorded (§4).
- **AC9 Migration safety.**
  - No existing blocking control is downgraded merely by upgrading Mneme,
    changing or upgrading an adapter, or selecting a new output schema.
  - Schema negotiation and policy activation are separate operations.
  - No activation proceeds on a surface that depends on v1 and cannot
    represent the change (§7a.1).
- **AC10 Historical authority reproducibility.**
  - An enforcement evidence record identifies the following, or explicitly
    states that each one is absent:
    - the canonical decision version;
    - the applicable rule identity;
    - the effective enforcement authority;
    - the authority revision that governed the operation.
  - A later authority change never retroactively alters how historical
    evidence is interpreted or qualified.
  - An advisory finding never becomes historical proof of blocking
    enforcement because its rule was later authorized to block.

### 11. Non-goals

- Matcher tuning of any kind, and semantic or model-based classification.
- Retrieval changes, including #44 path-token noise.
- Changing any threshold.
- Implementing v2, changing strict-mode behaviour, or migrating any rule or
  consumer.
- A waiver mechanism, or unblocking DG1B2b.
- Fixing the CLI exit-1 crash collision, which remains an ADR-033 §2
  CLI-contract item.
- Interpreting shell commands beyond ADR-021, or making Stop a pre-write
  barrier.

## 12. Open owner decisions

| # | Decision | Draft position |
|---|---|---|
| O-1 | Where blocking authority is declared | Canonical per-rule, with any rule-type or repository default explicitly governed |
| O-2 | How authority attaches to legacy `constraints`/`anti_patterns`, which have no canonical rule identity (ADR-023 §4, ADR-030 §6–7) | **Recommended (c):** the governed legacy default until an authorized migration. No manufactured identities. Options (a) declaration at decision-version level and (b) canonical legacy lineage are deferred to a separate lineage investigation (§3.6) |
| O-3 | Default for legacy rules under v2 | Preserve today's blocking until an authorized migration |
| O-4 | v2 field names, enums and exit codes | Deferred until the §4 composition and the §7a activation contract are resolved; v1 frozen |
| O-5 | v1 deprecation | No deadline |
| O-6 | Whether a typed rule declared `ADVISORY` counts as Protected in Audit (ADR-026) | **Recommended:** advisory-only rules do not establish blocking protection. A future ADR-026 amendment is recorded, and Audit does not change now (§8b) |
| O-7 | The required assurance bound for critical controls | **Recommended:** 1% one-sided upper bound at 95% confidence, requiring 299 independent critical violation cases with zero missed blocks. Needs Theo's explicit approval (§9) |
| O-8 | Whether enforcement authority is part of `rule_id` (ADR-030 §7) | **Recommended:** no. Detection-rule identity stays stable, and each authority revision is separately attributable. Reuse of the ADR-030 Tier 2 binding lineage must be validated before any new identifier is proposed (§3.7) |
| O-9 | Activation scope | Draft position: per policy root (ADR-020 §5), recorded as a canonical authority event naming the minimum consumer contract. Surface-specific activation is not proposed (§7a.4) |
| O-10 | How Mneme establishes which consumers serve a policy root, so that §7a.1 can be checked | Open. Until it is resolved, no activation is proposed for implementation |

## 13. Proposed sequencing (not authorized)

ADR-035 must not become one large implementation PR. The proposed stages
are listed below. No implementation stage is authorized by this ADR.

| Stage | Scope |
|---|---|
| 0 | Proposed ADR review: resolve R1–R6 and the owner decisions (current stage) |
| 1 | Evaluation protocol: freeze the methodology and run the pilot |
| 2 | Authority and identity contract: canonical declarations, provenance, trusted boundaries |
| 3 | v2 representation: schema and negotiation, with v1 parity and no policy change |
| 4 | Enforcement-policy activation: explicit migration and consumer compatibility (§7a) |
| 5 | #879 corrective migration: owner-authorized resolution and live validation |

## Consequences

### If accepted

- Mneme gains a named place for the property it lacks today: the authority
  to block. This is distinct from the decision's authority and from the
  strength of the evidence.
- #879 gets an architectural path that does not depend on lexical heuristics
  passing thresholds they have already failed twice. The P0 stays open until
  an approved implementation and migration close it.
- Legacy blocking gains explicit detection and effective-authority
  provenance. This improves traceability. It does not establish canonical
  rule identity, and it does not by itself satisfy ADR-029 binding
  requirements. A legacy block stays ineligible for "relevant enforcement
  observed" unless every ADR-029 binding requirement is satisfied, and the
  missing dimensions stay explicit.

### Costs and risks

- A second output schema must be maintained alongside v1, with no end date.
- An authority field is a new high-value target. An agent that could edit it
  could downgrade controls. AC3, AC7 and AC9, together with the ADR-033 §5
  trusted-surface boundary, exist to prevent that.
- Until a migration is approved, false blocks such as #879 continue. ADR-035
  deliberately does not trade a guarantee for relief.

## Relationship to existing ADRs

| ADR | Relationship | Amended by this draft? |
|---|---|---|
| ADR-017 | Term count (D3/D4) becomes a recorded detection class, not an authority source. D6's "interim proxy" is honoured, not extended | No |
| ADR-018 | Introduced-delta definition reused unchanged | No |
| ADR-019 | `FORBID_LITERAL` semantics unchanged. Its findings are `TYPED_DETERMINISTIC` | No |
| ADR-020 | Applicability unchanged. §10 ("does not reclassify legacy enforcement") is respected: nothing is reclassified without a migration | No |
| ADR-021 | Stop and shell would block on authorized findings once activated. Boundaries and claims unchanged | No (needs a later amendment at activation) |
| ADR-023 | Authority attaches to canonical rules. §4 (no inferred enforcement) and G7 are preserved. O-2 is open | No |
| ADR-026 | Audit unchanged. Advisory-only rules do not establish blocking protection. A future amendment is required before any `ADVISORY` typed rule is activated (§8b) | No; needs a later amendment before activation |
| ADR-027 | Proposals and producers cannot create or change authority | No |
| ADR-029 | Only an authorized, bound block counts as relevant enforcement observed | No |
| ADR-030 | Rule identity unchanged. Enforcement authority is distinct from §9a `binding_authority`. Reuse of the Tier 2 binding lineage for authority revisions is to be validated (O-8). Legacy fields remain Tier 1 content with no `rule_id` (O-2) | No |
| ADR-031 | Authority declarations are distinct from DG1B2 waivers. Lifecycle and precedence unchanged | No |
| ADR-033 | Adds a third policy dimension (blocking authority) beside violation mode and availability. v1 coherence rules frozen; v2 is separate | No (needs a later amendment at activation) |
| ADR-034 | §4 dimensions and §8 M-a preserved and generalized | No |

## Related

- #879: P0, multi-term `"no X"` constraints match on any single word. The
  investigation and the reviewer's assessment are recorded there.
- #150: lexical false positives and code-aware matching.
- #44: retrieval path-token noise (out of scope).
