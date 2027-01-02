# Mneme — Current Roadmap

> **Current roadmap — January 2027.** Status as of 2027-01-01; latest release `mneme-hq==0.13.0`.
>
> The original [April 2026 adoption and enhancement roadmap](./2026-04-24-adoption-and-enhancement-roadmap.md) is retained as historical context. It describes the path from an early working implementation to a usable developer tool. Mneme has moved beyond that stage: the core enforcement mechanism and several native agent integrations now ship. This file is the current operational roadmap.

## Current phase

**External validation and adoption.**

The central question is no longer whether Mneme can implement architectural enforcement. The current question is whether that control layer produces repeatable value on real repositories, with external developers and design partners, across the AI coding surfaces teams already use.

The roadmap therefore prioritizes evidence, pilots, and interoperability over adding integrations for their own sake.

## NOW — prove the wedge

### P0 — Resolve the `"no X"` false-blocking defect ([#879](https://github.com/MnemeHQ/mneme/issues/879))

A multi-word `"no X"` constraint matches on any single significant word, so strict mode blocked benign files. Two replacement lexical matchers failed independent validation, and the investigation found an architectural cause: nothing records whether a finding is allowed to block. Accepted [ADR-035](../adr/ADR-035-enforcement-authority-and-evidence-classification.md) is the design contract for fixing that.

**Shipped in 0.12.1, as a stop-gap.** Matches from multi-word constraints are advisory in `mneme check`. Genuine violations of those constraints stop blocking too. The [interim exception](../plans/2026-12-20-adr-035-interim-exception-879.md) applies through **2027-02-28 UTC**; from 2027-03-01 installed versions block again without an upgrade.

| ADR-035 stage | Scope | Status |
|---|---|---|
| 0 | ADR review and owner rulings | Complete |
| 1 | Evaluation protocol and pilot | Pilot run and results recorded ([results](../validation/2026-12-31-adr-035-stage1-pilot-results-record.md)); step 7 not authorized |
| 2–4 | Authority and identity contract, v2 representation, policy activation | Not authorized |
| 5 | #879 corrective migration and live validation | Not authorized |

**Accepted approach for the lasting fix.** [ADR-036](../adr/ADR-036-owner-led-constraint-migration.md): each constraint's owner converts it to an exact typed rule, keeps it as guidance or a historical record, or leaves it unchanged. In the original investigation, 285 of 362 matches came from one constraint that records past work and is not a rule.

| Next step | Status |
|---|---|
| Read-only report of legacy `"no X"` constraints (`mneme protect legacy`), and a preview of an edited decision file (`mneme protect preview`) | Shipped in 0.13.0 |
| Owner migrates the constraint behind #879, followed by live validation | Done; [results on #879](https://github.com/MnemeHQ/mneme/issues/879#issuecomment-8293794736) |
| Progress review, and a decision on one extension to 2027-05-31 | Due 2027-02-01 |
| `FORBID_PREFIX`: a separate ADR for credentials with a known fixed prefix. It complements a secret scanner and does not replace one | Not drafted |

#879 stays open. ADR-035, ADR-036, and building either one do not resolve it on their own.

### P0 — Design partners and real-repository pilots

Use real projects to validate whether recorded architectural decisions prevent meaningful drift during AI-assisted development.

**Evidence sought**

- first-attempt architectural compliance;
- functional completion;
- unrequested scope expansion;
- setup and maintenance friction;
- whether teams retain Mneme after the initial evaluation.

### P0 — Architecture Audit as an acquisition and evidence surface

Use the Architecture Audit Workspace to identify which existing architectural decisions are mechanically governable and where enforcement gaps remain.

The Audit consumes the authoritative core `assess_governability()` result. It must not grow a second policy model in the UI.

### P0 — Reproducible architecture-compliance benchmark

Extend the existing benchmark discipline toward externally legible comparisons of architectural compliance across coding-agent workflows.

Prefer frozen fixtures, deterministic scoring, clear treatment/control boundaries, and explicit separation of functional completion from architectural compliance.

### P0 — Four-layer decision-conformance validation

Validate the **existing** governance model end to end: **Governance → Guidance → Enforcement → Verification**. This is a cross-cutting acceptance test for the current benchmark, DG1, integration and CI assurance work, **not** a fifth layer, a new policy engine, or DG2 scope.

| Layer | Question | Existing work |
|---|---|---|
| **Governance** | Which decisions are authoritative? | Decision Index (ADR-023, ADR-030), decision governance (ADR-031, DG1) |
| **Guidance** | What should the agent do? | Decision retrieval and context injection before work (ADR-017) |
| **Enforcement** | Are prohibited changes prevented or rejected? | Two distinct checkpoints: **pre-mutation** (agent-host hooks and adapters) and **CI checks** (CI1, the trusted gate). They evaluate different subjects at different points, and their verdicts are never conflated |
| **Verification** | Can we prove what was evaluated and enforced? | ADR-029 binding assessment ([#761](https://github.com/MnemeHQ/mneme/pull/761) audit) |

Evidence records are produced across all layers. Verification is a claim-assessment capability, not an evidence-capture or storage subsystem: it assesses those records for binding completeness under ADR-029 and states which claims they support. It never decides which decisions are authoritative; that is Governance.

A process or ADR-acknowledgment marker may be useful workflow evidence, but must not count as proof that code conforms to an architectural decision.

**Minimum reproducible test**

- Freeze one sample repository, one human-reviewed decision and one verified typed rule. Test both a compliant change and an ADR-acknowledged change that still violates the actual constraint.
- Demonstrate the supported pre-mutation boundary really prevents a forbidden mutation; where a host lacks a blocking seam, explicitly report detection-only or **unevaluated** rather than claiming protection.
- Independently check the resulting change through CI. Record whether the CI result uses the same applicable decision and rule revision, and distinguish warn from blocking mode.
- Include a valid scoped exception, an invalid/expired exception, benign-change controls, missing/stale decision binding and unavailable current-byte cases.
- Produce decision-linked evidence: effective decision and source/version, target scope, rule lineage, enforcement surface, evaluated input/revision, verdict, reasons and limitations. Measure architectural compliance **and** functional completion, false blocks and setup friction.

**Exit evidence:** a repeatable trace showing permitted work succeeds, a documented-but-noncompliant change is caught at each *supported* control point, and a complete record of unevaluated or unsupported surfaces. Reuse the production governance trace (#282), DG1 tracker (#497) and separate CI1 enforcement-assurance tracker (#540). Do not claim universal mutation coverage or directly compare an external product without a reproduced baseline.

#### Bounded Verification slice (P0, OSS; four steps recorded)

**Purpose:** Verify, rather than merely capture, the decision-linked evidence from pre-mutation enforcement and CI, using ADR-029's six binding dimensions and D1/DG1 decision-version and rule identity.

**Recorded:** the [completeness audit](../validation/adr029-evidence-completeness-audit-2026-11-08.md), [Agent SDK and LangChain mapping](../validation/verification-agent-sdk-langchain-mapping-2026-11-09.md), [negative controls](../validation/verification-step2-negative-controls-2026-11-09.md), [frozen two-checkpoint fixture](../validation/verification-step3-e2e-fixture-2026-11-09.md) and [independent review](../validation/verification-step4-independent-review-2026-11-09.md). The review recommends **closing the slice with conditions**, which any citation of it must carry:

1. Relevant enforcement observed is claimed only on the pre-write numeric-rule path, and only when the consumer compares the full identity tuple, subject digest and `mneme_version`. Literal-rule evidence stays at execution observed.
2. CI checkpoint evidence comes from the pinned `0b74d410` evaluator, not from a release. `verify-report` does not re-check the report's memory or subject fields.
3. Observations O-1 and O-3 remain open.
4. Nothing here is a live-host, GitHub Actions or attestation claim.

**Not in this slice:** literal-rule relevance, enforcing the identity comparison inside `relevant_enforcement_per_rule`, and re-pinning the CI evaluator. Each needs its own reviewed charter.

**Ownership and boundaries:** fully **public OSS Core**: evidence semantics, identity/provenance binding, completeness assessment and reproducible validation. Organization-wide evidence collection, cross-system reconciliation, retained fleet history and fleet analytics remain enterprise decision operations. No Core runtime, CLI, DecisionRetriever, ConflictDetector, frozen benchmark or enforcement-behavior changes are authorized by this roadmap entry. If the mapping exposes a missing runtime field or requires an API change, stop and seek a separate reviewed charter and Layer 1 freeze amendment as applicable.

### P0 — Decision Index authority completion (D1)

D0 is shipped: Mneme has a canonical, source-independent Decision Index boundary with Layer 1 runtime projection parity.

**D1 is complete and shipped in `mneme-hq==0.10.0`.** D1B-D1E made that boundary the actual durable authority: canonical persistence, load-time projection, authority-path cutover, immutable version evolution, ADR re-import, explicit supersession, stable rule lineage, canonical protection and `add_decision` writers, the explicit `mneme decision-index migrate` transition, and canonical `init`/`setup`. Evidence and the release gate are recorded in the [D1 closeout](../architecture/d1-closeout.md). Retiring the compatibility snapshot (D1F) remains optional and separate.

The invariant D1 established, and that DG1 builds on, is:

```text
source / proposal
      ↓
canonical Decision Index
      ↓
authoritative lifecycle + version + rule lineage
      ↓
Layer 1 projection
      ↓
retrieval / enforcement / Audit / evidence
```

See accepted [ADR-023](../adr/ADR-023-canonical-decision-index-and-runtime-projection-boundary.md) and [ADR-030](../adr/ADR-030-canonical-decision-persistence-version-identity-and-stable-rule-lineage.md).

## NEXT — strengthen the product surface

### P1 — DG1: Decision governance semantics (post-D1)

**DG1-S, the semantic foundation, is closed** ([ADR-031 §11a](../adr/ADR-031-decision-governance-semantics.md), [closeout evidence #838](https://github.com/MnemeHQ/mneme/pull/838)). DG1 and DG1G stay open ([#497](https://github.com/MnemeHQ/mneme/issues/497)).

**Released:**

- the governance contract, effective-decision resolver, change resolution and canonical evidence identity;
- decision applicability under `mneme.decision-index/v2` with an explicit v1 → v2 migration (DG1B1);
- the report-only applicability preview (C1a, 0.11.0);
- one lifecycle-authority rule (C2) and resolver-result consumption by `mneme audit`, setup readiness and `protect list` (C3a), both in 0.12.0;
- canonical waiver records (DG1B2a, 0.12.0). Waivers are **recorded and explained only**: no enforcement path acts on them.

**Open:** waiver-aware enforcement (DG1B2b) and enforcement-changing applicability (C1b), both deferred until there is a trusted context source; `audit_with_github_claim`; `protect status/validate/activate`; evidence APIs; enforcement inputs; explanation output; the deferred precedence reason; and dependencies G1–G3, owned by CI1 (#540) and T-08. No runtime consumer changes which decisions it enforces until a chartered, freeze-amended increment says so.

DG1 defines a public, versioned semantic contract for:

- decision authority and authority source;
- decision scope and applicability, while preserving the distinction from typed-rule applicability;
- precedence and deterministic effective-decision resolution;
- lifecycle and supersession;
- provenance and source evidence;
- explicit exceptions / waivers and their authority;
- enforceability and rule lineage;
- enforcement/evidence linkage; and
- deterministic explanation of why a decision is effective for a given context.

The target question is:

```text
Given the decisions known to Mneme,
which authoritative decisions govern this context,
which do not,
and why?
```

DG1 is **public OSS in full**: the semantic contract, canonical records, deterministic effective and change resolution, applicability, precedence, waivers, evidence identity, and explanation surfaces all belong to the core.

The publication boundary is: **OSS owns decision execution; enterprise owns decision operations at organizational scale.** Neither DG1 nor DG2 becomes that operations layer. These stay outside the OSS core:

- automated discovery of decisions in organizational sources;
- continuous synchronization with those sources;
- cross-system identity, reconciliation and deduplication;
- authority or relationship inference, including from enterprise roles or directory systems;
- organization-wide identity, RBAC/SSO and delegated governance;
- retained organization-wide evidence history;
- hosted multi-tenant governance, approval/admin workflows, fleet propagation; and
- organization-wide analytics/control-plane behavior.

**Shared resolution contract:** as DG1 runtime convergence is accepted, CLI, hook, CI, MCP retrieval/explanation and evidence should consume one versioned authority/applicability result rather than independently interpreting documents or policy. Track exact decision/rule revision, repository binding and supported override semantics. Distinguish `ALLOW`, `DENY`, `UNEVALUATED` (or the existing contract's equivalent explicit outcomes); never turn missing context, unavailable policy, or a retrieval hint into a positive enforcement verdict. Changes to behavior remain gated by the accepted ADR and Layer 1 freeze amendment process.

### P1.5 — DG2: deterministic decision federation (public OSS)

Once DG1 semantics are stable, extend the same governance resolver across more than one known decision source or repository. Learn from existing federation designs, but federate **Mneme decision authority**, not merely files or Markdown corpora.

DG2 is public OSS and must be production-capable for multi-repository software factories, not a reference model. It federates **known** decision sources deterministically:

```text
declared organization-level decisions
        ↓
declared platform / domain decisions
        ↓
repository decisions
        ↓
authorized exception / waiver
        ↓
effective decisions for this context
```

Required properties include stable source identity/namespaces, pinned source revisions, provenance-preserving inheritance, deterministic ambiguity failure, explicit override/exception chains (ADR-031 waiver semantics), and one governance resolution result consumed by retrieval, enforcement and explanation (the ADR-031 resolver, never a second policy engine). Retrieval ranking remains non-authoritative under ADR-017.

"Bounded" describes the architecture (a finite set of declared sources at pinned revisions, a deterministic graph), never a limit on what OSS may do. The enterprise boundary begins where Mneme would have to discover, reconcile, infer, synchronize or administrate organizational decision truth rather than resolve declared sources.

### P1 — Architecture Review Skill

Evolve the existing Claude Code `mneme` Skill into a clearer executable architecture-review interface over existing Mneme capabilities.

The intended workflow is:

```text
project decisions / ADRs
        ↓
relevant context
        ↓
proposed or pending change
        ↓
Mneme check / review / governability evidence
        ↓
structured architecture review
```

**Constraint:** the Skill is an interface over Mneme retrieval and deterministic enforcement. It must not become a second policy engine or substitute model judgment for `mneme check` verdicts.

Initial work should reuse the shipped `/mneme:context`, `/mneme:check`, `/mneme:record`, and `/mneme:review` surfaces before adding new runtime behavior.

**First protected change onboarding:** package one short, maintained example that starts with a reviewed decision, activates an existing verified typed rule, then shows an allowed and a prohibited change with their actual enforcement/evidence output. Optimize for a first useful architectural protection outcome, not install completion or a new multipurpose coding harness. Label curated/example decisions separately from automatically discovered decision candidates; verify the workflow under a pinned supported integration and show any unsupported host mutation path.

### P1 — Source-independent decision ingestion contract

Core keeps the public, source-independent path from existing decision records into Mneme: the proposal-ingestion contract (ADR-027), provenance, and the explicit authority transition into the canonical Decision Index. Any source adapter, first-party or third-party, builds on that contract. A source never declares itself authoritative.

Keep ingestion separate from enforcement semantics: source adapters import decision evidence and intent; the Mneme core owns decision authority, lifecycle, representation, rule compilation, and governance.

Automated discovery and continuous synchronization of organizational sources (for example wikis, ticketing and chat systems) are enterprise decision operations, not core runtime work, and are not tracked on this roadmap.

**Candidate for Decision Reconstruction ([#841](https://github.com/MnemeHQ/mneme/issues/841), not authorized).** Show the reviewer when a found statement reads like a historical record, and suggest how the decision could be checked: an existing rule, a test, a missing rule type, or not at all. Both are suggestions for a person to confirm. Neither grants authority or creates a rule.

Do not assume another review/context platform's Confluence, Jira, Slack, Notion, or monitoring connections are a reusable Mneme ingestion API unless an explicit supported data contract is validated.

### Decision MCP consumer + proposal-ingestion surface (shipped; consumer validation open)

The local Decision MCP server (`mneme decision-mcp`) ships six tools over the canonical Decision Index: four reads and two non-authoritative proposal methods. It requires canonical memory and is not its own decision store or enforcement engine.

The six tools are:

```text
decision.propose
decision.propose_batch
decision.get
decision.search
decision.applicable_to
decision.trace
```

A proposal is never enforceable. Generic MCP producers may provide decision text, rationale, provenance, context, and scope hints, but may not activate enforcement, mark decisions Protected, create verified evidence, create exceptions, supersede Active decisions, or bypass Mneme review/lifecycle controls.

The intended producer flow is:

```text
external architecture system
        ↓
Decision MCP proposal
        ↓
human review / Mneme authority step
        ↓
canonical Decision Index
        ↓
Architecture Audit / modelling
        ↓
Rule + applicability
        ↓
Enforcement / evidence
```

Proposal state is separate from canonical decision lifecycle. It supports `proposed -> accepted` or `proposed -> rejected`, but acceptance is a Mneme-owned authority action and is not exposed as a generic producer mutation.

Proposal ingestion must be idempotent by stable producer/source/version identity. Preserve decision context available **at creation time** (known rationale, rejected alternatives, reversibility/exit cost, intended scope and provenance), alongside evidence reconstructed later. Both are non-authoritative until the explicit human-reviewed Mneme authority transition. Capture is not autonomous promotion or a second authoritative store. Semantic similarity may flag likely duplicates for review but must not auto-merge canonical decisions.

Use `sagarika29/ai-system-architect` as the first producer-workflow compatibility test. Do not add Sagarika-specific logic to the Decision Index/MCP core.

This surface remains distinct from the generic hosted MCP / HTTP control plane listed under Deferred. A local OSS implementation may expose proposal ingestion and retrieval over the Decision Index kernel; cross-repository federation of known decisions is DG2 (public OSS). Organization-wide persistence, source discovery and reconciliation, RBAC/SSO, multi-tenant governance, and hosted control-plane behavior remain outside the core.

See accepted [ADR-027](../adr/ADR-027-decision-mcp-proposal-ingestion-and-authority-boundary.md) and issue #362.

### P1 (parallel) — Code Mode orchestration and software-factory interoperability (CM-01)

Maintain **Code Mode as a parallel, optional Decision MCP consumer integration** for orchestration efficiency, programmable decision-context composition, and software-factory interoperability. This workstream supports—not gates or replaces—the Decision Index, `DecisionRetriever`, `ConflictDetector`, deterministic enforcement, or independent architecture benchmarks. See [CM-01 tracker #640](https://github.com/MnemeHQ/mneme/issues/640).

**Recorded status (2026-10-25):**

- **S1-A1:** merged local OSS compatibility experiment using a sandboxed QuickJS executor and the four read-only Decision MCP methods. M7 demonstrated data-dependent `search → get → trace` composition within one Code Mode execution with output parity; model-turn, token and end-to-end efficiency gains are **not yet measured**.
- **P0-01:** genuine MCP cancellation defect reproduced; original **FAIL** preserved with independently verified evidence, merged in [PR #633](https://github.com/MnemeHQ/mneme/pull/633) (`adf50933`).
- **P0-01-F1:** isolated per-call cancellation correction **PASS** (20/20 checks in each of two local runs); independent evidence verification **VERIFIED** (32 static and 5 reproduction checks, zero discrepancies). F1 evidence is merged in [PR #642](https://github.com/MnemeHQ/mneme/pull/642) at `f8591102` and remains independently **VERIFIED**. Its 50 ms cleanup grace is a tested-environment result, not a cross-platform guarantee. The original P0 FAIL remains unchanged. **S1-A2 stays blocked** until separately authorized.
- **CM-01-B0-M:** model-free mechanical benchmark **PASS** (39/39 checks in each original run), merged in [PR #650](https://github.com/MnemeHQ/mneme/pull/650) at `34d75bec`. The original evidence manifest `94dd0ee381fba2e9775634e0fc8f005dfeb59c9b874fd022227c6fcb92ed17ac` is preserved and supplemental raw-transport verification is **VERIFIED** (98/98). B0-M is mechanical only: model turns, tokens, model-visible context and efficiency remain **not measured**. **B0-A is not authorized.**

- **B0-A design (2026-10-25):** the design documents are merged as proposals, not frozen preregistration. **D1-C is blocked**, and no model call, evaluator or host implementation is authorized.

**Sequential gates (authorize one at a time):**

1. **Complete.** F1 verified evidence was recorded in [PR #642](https://github.com/MnemeHQ/mneme/pull/642) at `f8591102`, preserving frozen S1-A1/P0 files, hashes and the original failure.
2. Benchmark direct MCP versus Code Mode on pinned, representative read-only decision workflows. Measure **model turns, tokens/context transferred, wall-clock latency, MCP requests, correctness/decision identity, error recovery, and cleanup**; retain a no-benefit outcome if overhead outweighs gains.
   - **Mechanical foundation complete:** B0-M is merged in [PR #650](https://github.com/MnemeHQ/mneme/pull/650) at `34d75bec`; original verdict PASS (39/39 in each run), supplemental verification VERIFIED (98/98), original evidence manifest preserved. B0-M used 24 deterministic synthetic decisions and does not establish B0-A dataset adequacy or sample size.
   - **Next authorization:** B0-A remains unauthorized. Before model API calls, finalize its primary metric, sample size, model selection, approved endpoint/budget and evidence plan. B0-M does not demonstrate model-mediated benefit.
3. Evaluate one portable agent-orchestrator/software-factory reference integration only after the benchmark shows a defensible benefit. Validate reliable cancellation, method allowlisting, argument checks, parity, and host isolation. No support or production-readiness claim from local compatibility alone.
4. Reassess MCP capability gaps as DG1/DG2 and decision-linked evidence mature (for example effective-decision explanations, protection/evidence reads, version history, or read-only conflict findings). **Prefer composition of existing tools** first; any new MCP method requires an independent, versioned ADR-027 authority/capability review and protocol validation.

**Architectural constraints:** ADR-023 keeps the Decision Index canonical; ADR-027 freezes the **current six-tool** MCP capability inventory (four reads and two non-authoritative proposal methods). Code Mode cannot accept/activate/supersede decisions, grant waivers, create trusted evidence, or become a second resolver/enforcer. Existing CLI, hook, CI and direct MCP flows remain authoritative and usable without Code Mode. No implication of server-side execution termination, hosted Workers compatibility, mutation enforcement, or universal sandbox/process isolation.

### P1 — Reference review consumer validation

Validate one external review system against the shipped Decision MCP surface. CodeRabbit is a strong candidate because its current product supports custom MCP context during code review.

The experiment should test whether the consumer can retrieve applicable Mneme decisions and use them as authoritative review context while Mneme continues to own deterministic pre-action enforcement.

This is a compatibility/reference integration, not a dependency. Mneme must continue to operate independently through its existing agent, CLI, hook, and CI surfaces.

Do not add CodeRabbit-specific logic to the Decision Index or enforcement core.

### P1 — Explainable enforcement and observable coverage

Improve the existing Audit, enforcement evidence and readiness reporting without duplicating the Core evaluator. A blocked change should identify the actual violated decision/rule and offer a compliant path or an authorized, scoped waiver route—not an untracked bypass. Expose coverage and **negative space**: applicable decisions evaluated and not evaluated, failed and passed checks, supported pre-mutation versus CI-only detection, benign false blocks, waiver validity, stale policy and unsupported operations. Process-marker compliance and retrieval success are distinct from semantic conformance.

Use version-pinned decisions and rule/evaluator contracts across supported surfaces. Maintain a tested compatibility matrix, explicit timeout/failure behavior and rollback guidance; do not silently alter active enforcement via tool updates. This work refines the existing four layers (especially Enforcement, at both its pre-mutation and CI checkpoints, and Verification) and builds on CI1 (#540), rather than adding a new layer.

### P1 — Decisions protected by tests (candidate, not authorized)

Many architectural decisions describe behaviour, which a test can check and a text rule cannot. In a one-reader development sort of the 100 public Open Architecture Batch 01 decisions, 58 needed a behaviour test, 15 needed a rule type Mneme does not have, 9 worked at least partly with today's typed rules, and 18 were not code rules. This is a planning signal, not validation evidence.

Today a declared test is shown in the Audit but never counts as protection ([ADR-024](../adr/ADR-024-declared-test-evidence-ingestion.md)). Reaching Protected needs trusted proof that the test ran, which [ADR-025](../adr/ADR-025-trusted-test-execution-attestation.md) describes and defers.

Next question: is reviving ADR-025 worth more than adding rule types? Take it up after #879.

### CI1 — trusted decision-enforcement merge gate (status)

The trusted gate is a required check on Core's `main` as bounded dogfooding, with a pinned evaluator that is older than the current release ([gate documentation](../integrations/github-actions-c4-gate.md)). The [trust-boundary assessment](../validation/ci1-trust-boundary-gate0-assessment-2026-11-21.md) records **no Gate 0 PASS**; an evaluator dependency pin update is open ([#877](https://github.com/MnemeHQ/mneme/issues/877)). Tracker: [#540](https://github.com/MnemeHQ/mneme/issues/540).

### P1 — Migration-aware Architecture Audit

Extend the existing Audit workflow for long-running migrations and modernization, where legacy and target architectures coexist and path applicability matters.

Do not create a separate migration product unless pilot evidence justifies it.

### P1.5 — Deep Agents capability POC

Run the pinned Deep Agents validation already described in the integration roadmap. Determine whether filesystem mutation tools expose a reliable pre-mutation seam and whether nested/subagent behavior preserves the governance boundary.

Promotion requires evidence; no support claim before the capability gate passes.

## RESEARCH — evidence before integration

### P2 — Further typed rules

The same sort suggested three candidates: required config values or file formats (9 decisions), import or dependency boundaries (4), and required functions (1). Each needs its own ADR and a real pilot need before work starts.

### P2 — Shared terms for the Audit and Open Architecture profiles

Open Architecture profiles list `controls` that were observed in a project. The Audit sorts decisions into Protected, Mneme-ready, Requires modelling and Guidance. Readers meet both.

- **Consider sharing:** the meaning of Guidance, and a "suggested check" for each decision, labelled as Mneme's suggestion.
- **Keep out of profiles:** Protected, enforced and coverage claims. The [publication contract](../research/open-architecture/oa-mvp-publication-contract.md) rejects them because an observed control is not proof of enforcement.

This needs an owner-approved contract version. Published profiles do not change until then.

### P2 — Slack Code and shared multi-agent constraints

Investigate whether a shared coding workspace can consume one project architectural contract across multiple coding agents and sessions.

The question is not generic workspace governance. It is whether Mneme can remain the architectural-control layer while the harness coordinates agents, permissions, and collaboration.

### P2 — AWS AgentCore benchmark

Retain the existing AgentCore experiment: use AgentCore as a controlled multi-agent execution substrate for architecture-compliance benchmarking before deciding whether a deeper product integration is justified.

### P2 — Salesforce Skills interoperability

Test whether Mneme adds measurable project-specific architectural compliance when Claude Code is already using Salesforce's domain Skills.

Candidate treatment structure:

```text
A  Claude Code + Salesforce Skills
B  Claude Code + Salesforce Skills + Mneme review/context workflow
C  Claude Code + Salesforce Skills + Mneme workflow + deterministic hook
```

Measure architecture compliance, functional completion, and scope expansion.

**This is an interoperability experiment, not a Claudeforce integration claim.** Do not add Salesforce or Claudeforce to the support matrix until Mneme has actual validation evidence or maintained adapter code.

### P2 — Claude Managed Agents revisit

The completed M0 is **PARTIAL** and remains evidence-only.

Revisit only if Anthropic exposes one or more of the missing control surfaces identified by the validation:

- current workspace bytes at approval time;
- a filesystem-local confirmation/evaluation handler;
- a blocking completion/Stop-equivalent boundary.

## DEFERRED — wait for evidence or user pull

- EventCatalog graph enrichment beyond the validated retrieval-only boundary, until there is a jointly useful hypothesis.
- Shared policy packs.
- Generic hosted MCP / HTTP control plane. This does **not** include the narrow Decision MCP consumer/proposal surface described above.
- Broad SaaS administration, billing, or account surfaces.
- Higher-level policy DSL beyond the current typed-rule path.
- Deeper integrations that do not expose a reliable mutation or verification seam.

## Shipped foundation

The roadmap assumes the following foundation is already delivered:

- deterministic decision retrieval and project memory;
- ADR compiler / precedence path;
- strict/warn enforcement;
- typed `FORBID_LITERAL` rules;
- explicit path applicability;
- introduced-delta enforcement and prevent → catch → verify integration model;
- authoritative governability assessment;
- read-only ADR lifecycle reconciliation;
- enforcement-quality benchmark discipline;
- native integrations for Claude Code, Claude Agent SDK, Google Antigravity, Codex CLI, LangChain/LangGraph, and Kiro CLI v3;
- validated Paperclip compatibility;
- experimental Hermes integration;
- evidence-only Claude Managed Agents validation;
- EventCatalog retrieval-only ADR ingestion and effectiveness validation;
- Architecture Audit Workspace vertical slice;
- local Decision MCP server with six tools;
- canonical Decision Index persistence, version identity and rule lineage (0.10.0);
- `FORBID_NUMERIC_ABOVE` numeric rule and opt-in fail-closed availability for Claude Code direct writes (0.11.0);
- memory precedence that `MNEME_MEMORY` cannot override once a memory is discovered (0.12.0).

**Landed but not promoted to support:**

- OpenCode adapter, Experimental (0.12.0);
- Open Architecture publication contract, library only (0.12.0);
- offline PR architecture feedback renderer and comment planner (repository only);
- INF-E1 Phase 0 offline infrastructure-plan evaluator (repository only).

For current support claims, always use [the canonical integration support matrix](../integrations/README.md), not this roadmap.

## Roadmap rules

1. **Evidence before promotion.** A planned or experimental surface does not become supported because an adapter looks feasible.
2. **Reuse the core.** Integrations translate transport and lifecycle events into existing Mneme semantics; they do not copy retrieval or enforcement logic.
3. **External validation outranks integration count.** A real design-partner result is more valuable than another unvalidated adapter.
4. **Keep retrieval separate from enforcement.** Context, Skills, RAG, source ingestion, and proposal ingestion can improve what the agent/system knows; deterministic rules decide what Mneme can mechanically govern.
5. **Preserve decision authority.** External systems may consume authoritative Mneme decisions or propose candidate decisions, but they do not become the authoritative Decision Index or determine acceptance, lifecycle, rule compilation, or enforcement semantics.
6. **No speculative platform expansion.** Hosted/team/org layers wait for user pull and evidence from the current wedge.

## Related

- [Current phase](../architecture/current-phase.md)
- [ADR-023: Canonical Decision Index and Runtime Projection Boundary](../adr/ADR-023-canonical-decision-index-and-runtime-projection-boundary.md)
- [ADR-027: Decision MCP Proposal Ingestion and Authority Boundary](../adr/ADR-027-decision-mcp-proposal-ingestion-and-authority-boundary.md)
- [ADR-031: Decision Governance Semantics](../adr/ADR-031-decision-governance-semantics.md)
- [ADR-035: Enforcement Authority and Evidence Classification](../adr/ADR-035-enforcement-authority-and-evidence-classification.md)
- [ADR-036: Owner-Led Migration of Legacy "no X" Constraints](../adr/ADR-036-owner-led-constraint-migration.md)
- [Canonical integration support matrix](../integrations/README.md)
- [Historical April 2026 roadmap](./2026-04-24-adoption-and-enhancement-roadmap.md)
- [Changelog](../../CHANGELOG.md)