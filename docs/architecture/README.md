# Mneme Architecture

> Repository-native architecture orientation for contributors and agents.
>
> Start here for the structural map. Follow the linked ADRs for the decisions
> that govern the structure and behavior. Code and ADR status remain
> authoritative if this overview ever lags.

## How to read this bundle

This document combines three views that answer different questions:

1. **ASCII architecture map** — the fastest operational view of the repository.
2. **C4 views** — system context, runtime containers, and core components.
3. **ADR map** — the architectural decisions that explain why the system has
   these boundaries and which parts are accepted versus still proposed.

This is an orientation document, not a second source of architectural truth.
It deliberately links to ADRs rather than restating their full contracts.

## Current architecture at a glance

```text
 Human engineer / reviewer        AI coding agent         MCP client        CI
            |                           |                    |              |
            |                           |                    |              |
            +-------------+-------------+--------------------+--------------+
                          |
                          v
                +-----------------------+
                |  Mneme entry surfaces |
                |-----------------------|
                | CLI / Python API      |
                | agent hooks/adapters  |
                | Decision MCP          |
                +-----------+-----------+
                            |
                            v
        +---------------------------------------------------+
        |                 Mneme core                        |
        |---------------------------------------------------|
        | Decision / authority inputs                       |
        |   ADR parser + compiler                           |
        |   proposal store + human acceptance path          |
        |                                                   |
        | Decision representation                           |
        |   Layer 1 Decision runtime model                  |
        |   D0 canonical Decision Index model               |
        |   projection/adapters                             |
        |                                                   |
        | Runtime governance                                |
        |   DecisionRetriever       -> relevant guidance    |
        |   Enforcer                -> deterministic verdict|
        |   ConflictDetector        -> response conflicts   |
        |   path selectors / rule matcher                   |
        |                                                   |
        | Audit + evidence                                  |
        |   governability / readiness / protection          |
        |   declared + CI evidence                          |
        +----------------------+----------------------------+
                               |
               +---------------+----------------+
               |                                |
               v                                v
   +-------------------------+       +----------------------+
   | Repository governance   |       | Repository mutation  |
   |-------------------------|       | / validation surfaces|
   | docs/adr/*.md           |       |----------------------|
   | .mneme/project_memory.json |       | working tree         |
   | source provenance       |       | hooks / stop audit   |
   +-------------------------+       | CI gate              |
                                     +----------------------+

 Separate research boundary (O1A):

 pinned external repository
          |
          v
 discovery -> candidate extraction -> semantic classification
          -> temporary Decision projection -> frozen DecisionRetriever
          -> Governing Decision Set metrics -> SQLite ResearchStore

 The research path does NOT write to canonical Mneme authority, MemoryStore,
 DecisionIndex, or DecisionProposal state.
```

## Important current-versus-target boundary

The current code and ADR corpus intentionally contain both shipped architecture
and future architecture contracts.

- [ADR-023](../adr/ADR-023-canonical-decision-index-and-runtime-projection-boundary.md)
  is **accepted**. It establishes the canonical Decision Index abstraction and
  the Layer 1 runtime projection boundary.
- The current `mneme/decision_index.py` implementation remains the validated
  canonical model. D1B added the persisted `decision_index` substrate and
  load-time projection: when that section exists, it is the canonical read
  authority and `decisions[]` is only a verified compatibility snapshot.
- [ADR-027](../adr/ADR-027-decision-mcp-proposal-ingestion-and-authority-boundary.md)
  is **accepted**. The Decision MCP may propose and read decision state, but it
  does not receive authority to accept, reject, activate, supersede, bypass, or
  create trusted evidence.
- [ADR-030](../adr/ADR-030-canonical-decision-persistence-version-identity-and-stable-rule-lineage.md)
  is **accepted** as the governing persistence, version-identity, and
  rule-lineage architecture. Its D1 implementation is complete through D1E5:
  accepted proposals, ADR import (immutable version occurrences, D1D),
  `protect activate` (D1E2), and `add_decision` (D1E3) are canonical writers
  of the persisted Decision Index; Decision MCP reads that same index; and
  `decisions[]` is a fail-closed compatibility snapshot that legacy writers
  may not mutate. `mneme decision-index migrate` is the only transition for
  existing section-less memory (D1E1), EventCatalog canonical apply is
  retired for D1 (D1E4), and `mneme init`/`mneme setup` create canonical
  memory (D1E5). Only `active` decisions project into Layer 1 (ADR-023 §6),
  so migration ends Layer 1 participation for legacy non-active decisions.
  The closeout evidence and the release gate are recorded in
  [D1 closeout](d1-closeout.md); D1 shipped in `mneme-hq==0.10.0`.
  Compatibility-snapshot removal (D1F) remains optional and separate.
- [ADR-031](../adr/ADR-031-decision-governance-semantics.md) is
  **accepted** as the governing architecture for DG1 decision governance
  semantics (effective resolution, governance change, evidence identity).
  DG1C has landed as the pure resolver `mneme/decision_governance.py`
  (`resolve_effective`), which reproduces the Layer 1 projection exactly on
  every state the v1 loader accepts, explains each decision, and reports
  inconsistent supersession as findings without resolving it. DG1E threads
  canonical identity into the enforcement trace: every `RuleEvaluation` and
  typed-rule violation (and `mneme check --json`) carries the single ADR-030 §7
  `rule_id` (`mneme/rule_identity.py`, also used by the `--adr-dir` view) and,
  only for decisions projected from the persisted index, the canonical
  `decision_version_id`; `evidence_identity_of` fails closed without both.
  DG1D adds `resolve_change`, a governance delta between two supplied
  snapshots derived only from two resolver results. No enforcement verdict
  depends on any of this: enforcement effectiveness is still load-time
  `active` projection and precedence is still resolved at ADR import. DG1P removed ADR `date` as precedence
  authority: a same-scope, same-priority tie is an ambiguity unless explicit
  supersession or priority resolves it, and re-import never deactivates a
  decision that is already canonical in such a scope. DG1B1 decision
  applicability is persisted under `mneme.decision-index/v2`, and
  `mneme check --applicability-preview` (DG1F-C1a) renders a report-only,
  non-authoritative preview from the resolver. These slices shipped in
  `mneme-hq==0.11.0`. Shipped in `mneme-hq==0.12.0`: DG1B2a (#787) records
  canonical waivers in `decision_index.waivers` through explicit authority
  commands, and the resolver explains them (cause `waived`); no
  authoritative consumer acts on a waiver, and waiver-aware enforcement
  (DG1B2b) is deferred. Also shipped in 0.12.0: DG1F-C2 (#770) makes
  `decision_index.lifecycle_governs` the single lifecycle authority shared by
  projection, the resolver and the Audit, protection and evidence lifecycle
  checks, and gives `GovernanceContext` three states (labels not supplied,
  supplied empty, supplied); DG1F-C3a (#777) makes `mneme audit`, setup
  readiness and `protect list` take their governed decision set from the
  resolver result (`decision_governance.governed_runtime_decisions`, labels
  not supplied, same validated snapshot) on canonical memory. Frozen runtime
  outputs and enforcement inputs are unchanged by both; C2 does change public
  library behavior (`GovernanceContext()` now means labels not supplied; see
  `CHANGELOG.md`). Still not converged:
  `audit_with_github_claim`, `protect status/validate/activate`, evidence
  APIs and every enforcement input (`mneme check`, hooks, CI, MCP);
  enforcement-changing applicability (C1b), waiver-aware enforcement
  (DG1B2b) and DG1G closeout remain open.
- **Memory selection (T-08 P2-first, #815, shipped in 0.12.0).** Every
  integration selects memory through one resolver,
  `mneme.integrations.memory_selection.resolve_memory`: the nearest
  `.mneme/project_memory.json` at or above the start point governs, and
  `MNEME_MEMORY` only fills an absence. Repository-boundary checks and
  nested-memory shadowing (T-08 Phase 2) are not addressed.
- [ADR-025](../adr/ADR-025-trusted-test-execution-attestation.md) is also
  **proposed**. Trusted test-execution attestation remains reserved/deferred.
- [ADR-035](../adr/ADR-035-enforcement-authority-and-evidence-classification.md)
  is **accepted as an architectural design contract only**. It is the target
  design for keeping blocking authority separate from detection evidence,
  through an opt-in `mneme.check/v2`. Nothing is implemented:
  - strict mode still blocks on any trusted `WARN` or `FAIL` that
    `mneme check` reports as a violation;
  - under the owner-approved interim exception ADR-035-IE-879 (#890, shipped
    in `mneme-hq==0.12.1`), `mneme check` reports a multi-term `"no X"`
    constraint match as a non-blocking advisory through 2027-02-28 UTC. The
    exception expires at runtime, and `MNEME_INTERIM_879=off` disables it;
  - `mneme.check/v1` gains only the optional `advisories` list from that
    exception;
  - #879 stays open;
  - each implementation stage needs separate authorization.
- [ADR-036](../adr/ADR-036-owner-led-constraint-migration.md) is
  **accepted**. Decision owners migrate legacy multi-term
  `"no X"` constraints one at a time: convert them to an exact typed rule, keep them as guidance or a
  historical record, or leave them unchanged. Its read-only tooling shipped in
  `mneme-hq==0.13.0`: `mneme protect legacy` (#903) and `mneme protect preview`
  (#904). Neither grants authority, changes a decision or alters enforcement.
  No new rule type is implemented, and #879 stays open.
- Integrations build the retrieval query from the policy-root-relative path
  (#902, shipped in `mneme-hq==0.13.0`), so folders above the project do not
  affect which retrieval-gated rules are evaluated.

Do not collapse these states in documentation or implementation. A proposed ADR
can explain intended direction, but it is not a governing contract until its
status changes.

# C4 Level 1 — System Context

The context view shows Mneme as a local governance system around software
development workflows.

```mermaid
flowchart LR
    Human["Human engineer / reviewer"]
    Agent["AI coding agent"]
    Client["MCP-capable client"]
    CI["CI system"]
    Repo["Software repository<br/>code + ADRs + .mneme state"]
    Mneme["Mneme<br/>architectural governance layer"]

    Human -->|"records/reviews decisions<br/>runs CLI"| Mneme
    Agent -->|"context requests<br/>proposed mutations"| Mneme
    Client -->|"Decision MCP proposals/reads"| Mneme
    CI -->|"deterministic checks/audit"| Mneme

    Mneme -->|"guidance + verdicts"| Agent
    Mneme -->|"decision state / proposal results"| Client
    Mneme -->|"pass/warn/fail + evidence"| CI
    Mneme <-->|"governance state<br/>and repository evidence"| Repo
```

### Context boundary

Mneme is not the coding agent, source-control host, CI platform, or deployment
observability system. It consumes repository-local architectural intent and
applies deterministic governance at the reliable boundaries exposed by those
systems.

# C4 Level 2 — Containers

These are logical runtime/deployment containers, not Python package boundaries.

```mermaid
flowchart TB
    Human["Human engineer"]
    Agent["Coding agent"]
    Client["MCP client"]
    CI["CI"]

    subgraph Repo["Governed repository"]
        ADRs["ADRs<br/>docs/adr/*.md"]
        Memory["Project governance state<br/>.mneme/project_memory.json"]
        Code["Source / working tree"]
    end

    subgraph Mneme["Mneme local processes"]
        CLI["CLI / Python API<br/>mneme ..."]
        Hooks["Agent integration adapters<br/>hooks / plugins / middleware"]
        MCP["Decision MCP<br/>local stdio server"]
        Core["Runtime governance core"]
        Audit["Audit / protection / evidence"]
    end

    Proposals["Local proposal state"]
    Research["O1A research runner<br/>mneme research open-architecture"]
    ResearchDB["SQLite ResearchStore"]
    ExternalRepo["Pinned external repository checkout"]

    Human --> CLI
    Agent --> Hooks
    Client --> MCP
    CI --> CLI

    ADRs --> Core
    Memory <--> Core
    Code --> Hooks
    Hooks --> Core
    CLI --> Core
    MCP --> Core
    MCP <--> Proposals
    CLI <--> Proposals

    Memory --> Audit
    Core --> Audit
    Core --> Hooks
    Core --> CLI
    Core --> MCP

    ExternalRepo --> Research
    Research -->|"temporary research projection only"| Core
    Research --> ResearchDB
```

### Container invariants

- Agent-specific adapters translate native events into the same Mneme
  governance semantics; integrations do not become independent policy
  authorities.
- Retrieval and enforcement are separate concerns.
- Decision MCP proposal ingestion does not grant producer authority.
- Audit evidence does not silently become trusted enforcement evidence.
- O1A research state is isolated from canonical product authority.
- EventCatalog canonical apply is retired for D1 (ADR-030 §15, D1E4). On
  canonical `decision_index` memory, `eventcatalog import --apply` refuses
  before compiling or previewing, and writes nothing. Preview stays available
  and read-only. Section-less projects may keep the legacy apply path during
  the compatibility window. A future EventCatalog canonical provenance
  contract requires a separate decision.

# C4 Level 3 — Core Components

This view zooms into the logical Mneme core used by the CLI, integrations,
Decision MCP, Audit, and research evaluation.

```mermaid
flowchart LR
    subgraph Inputs["Decision and authority inputs"]
        ADR["ADR parser / compiler / import"]
        Proposal["DecisionProposalStore"]
        Authority["DecisionAuthorityService<br/>human authority path"]
        Persisted["Persisted Decision Index<br/>project_memory.json decision_index"]
        MemoryStore["MemoryStore<br/>compatibility loader"]
    end

    subgraph Model["Decision representation"]
        Index["Canonical Decision Index<br/>validated read model"]
        Projection["Decision projection / adapters"]
        Runtime["Runtime Decision + Rule model"]
    end

    subgraph Governance["Runtime governance"]
        Retriever["DecisionRetriever"]
        Enforcer["Enforcer"]
        Conflict["ConflictDetector"]
        Paths["Path selectors"]
        Matcher["Rule matcher"]
    end

    subgraph Assurance["Audit and assurance"]
        Intent["Intent / governability assessment"]
        Protection["Protection / readiness"]
        Evidence["Evidence + CI linkage"]
    end

    ADR --> Persisted
    Proposal --> Authority
    Authority --> Persisted
    Persisted --> Index
    Persisted --> MemoryStore

    Index --> Projection
    Projection --> Runtime
    MemoryStore --> Runtime

    Runtime --> Retriever
    Runtime --> Enforcer
    Runtime --> Conflict
    Paths --> Enforcer
    Paths --> Conflict
    Matcher --> Enforcer
    Matcher --> Conflict

    Runtime --> Intent
    Intent --> Protection
    Evidence --> Protection
```

The arrows describe responsibility and data flow at an architectural level.
D1B-D1D establish the persisted canonical/read boundary under accepted
ADR-030, plus immutable ADR version evolution and explicit cross-id
supersession. D1E completes the writer migration: the explicit migration
entry point, canonical protection and `add_decision` writers with binding
continuity, the EventCatalog canonical-apply retirement, and canonical
`init`/`setup` memory. Compatibility-snapshot removal remains D1F.

# Research boundary — O1A Open Architecture

The O1A research harness is intentionally represented separately because it
uses parts of the Mneme runtime without gaining product authority.

```mermaid
flowchart LR
    Repo["Pinned external repo"]
    Discover["Deterministic source discovery"]
    Extract["Candidate extraction"]
    Classify["Explicit semantic classification"]
    Normalize["Fail-closed vocabulary normalization"]
    Candidate["Research DecisionCandidate"]
    Project["Temporary in-memory Decision projection"]
    Retrieve["Frozen DecisionRetriever"]
    GDS["Governing Decision Set evaluation"]
    Store["SQLite ResearchStore"]
    Export["Research reports / exports"]

    Repo --> Discover --> Extract --> Classify --> Normalize --> Candidate
    Candidate --> Project --> Retrieve --> GDS --> Store --> Export
```

**Hard boundary:** research execution does not promote candidates into
`MemoryStore`, the canonical Decision Index, or DecisionProposal authority.
Promotion, if ever introduced, requires an explicit architecture decision.

# ADR map

The full ADR corpus is in [`docs/adr/`](../adr/). The table below is the
minimum reading set for understanding the current runtime architecture.

| ADR | Status | Architectural question it answers |
| --- | --- | --- |
| [ADR-017](../adr/ADR-017-enforcement-scope-vs-retrieval-scope.md) | Accepted | Why enforcement scope is independent of retrieval ranking. |
| [ADR-018](../adr/ADR-018-introduced-delta-enforcement-at-the-edit-gate.md) | Accepted | Which part of an edit is evaluated at the edit gate. |
| [ADR-019](../adr/ADR-019-typed-literal-rule-contract.md) | Accepted | What the deterministic `FORBID_LITERAL` rule means. |
| [ADR-020](../adr/ADR-020-explicit-path-applicability-for-typed-rules.md) | Accepted | How typed-rule path applicability is represented and evaluated. |
| [ADR-021](../adr/ADR-021-shell-preflight-and-stop-session-delta.md) | Accepted | How prevent/catch/verify coverage handles shell and stop boundaries. |
| [ADR-022](../adr/ADR-022-main-is-pr-and-squash-only.md) | Accepted | Repository authority: PR-only, squash-only changes to `main`. |
| [ADR-023](../adr/ADR-023-canonical-decision-index-and-runtime-projection-boundary.md) | Accepted | Canonical Decision Index versus Layer 1 runtime projection. |
| [ADR-024](../adr/ADR-024-declared-test-evidence-ingestion.md) | Accepted | How declared test evidence may be ingested without executing untrusted repository code. |
| [ADR-025](../adr/ADR-025-trusted-test-execution-attestation.md) | Proposed | Future trusted test-execution attestation boundary. |
| [ADR-026](../adr/ADR-026-audit-tier-semantics-and-mneme-potential.md) | Accepted | Meaning of Protected, Mneme-ready, Requires modelling, and Guidance. |
| [ADR-027](../adr/ADR-027-decision-mcp-proposal-ingestion-and-authority-boundary.md) | Accepted | Why MCP producers can propose/read but cannot exercise decision authority. |
| [ADR-028](../adr/ADR-028-public-decision-intent-assessment.md) | Accepted | Public API semantics for classifying decision intent. |
| [ADR-029](../adr/ADR-029-enforcement-evidence-binding-semantics.md) | Accepted | How enforcement evidence binds to governed decisions without requiring runtime observation. |
| [ADR-030](../adr/ADR-030-canonical-decision-persistence-version-identity-and-stable-rule-lineage.md) | Accepted | Persistence, version identity, and stable rule lineage for the canonical index. |
| [ADR-031](../adr/ADR-031-decision-governance-semantics.md) | Accepted | DG1 semantics: which decisions are effective, what governance changed, and canonical evidence identity. Resolver, evidence identity, DG1P and DG1B1 shipped in 0.11.0. Shipped in 0.12.0: DG1F-C2 lifecycle-authority consolidation (#770), DG1F-C3a resolver-result consumption by `mneme audit`, setup readiness and `protect list` (#777), and DG1B2a canonical waiver records, explained but not enforced (#787); frozen runtime outputs and enforcement inputs unchanged, with C2's library change to the `GovernanceContext()` default. Other runtime consumers, enforcement-changing applicability (C1b) and waiver-aware enforcement (DG1B2b) remain gated. |
| [ADR-032](../adr/ADR-032-opt-in-product-usage-measurement.md) | Accepted | Opt-in product usage measurement boundary. Not implemented. |
| [ADR-033](../adr/ADR-033-opt-in-fail-closed-enforcement.md) | Accepted | Opt-in fail-closed handling when enforcement cannot be evaluated (Architecture A, `mneme availability`). Shipped in 0.11.0 for Claude Code direct writes. |
| [ADR-034](../adr/ADR-034-static-numeric-upper-bound-typed-rule.md) | Accepted | `FORBID_NUMERIC_ABOVE` static numeric upper bound for Python. Whole-file audit shipped in 0.11.0; the new-file `Write` pre-write check ships without an enforcement claim (validation not passed). |
| [ADR-035](../adr/ADR-035-enforcement-authority-and-evidence-classification.md) | Accepted | Enforcement authority separated from detection evidence, with an opt-in `mneme.check/v2`. Accepted as a design contract only. Not implemented; v1 and strict semantics are unchanged. |

## Suggested reading paths

**To understand enforcement:** ADR-017 -> ADR-018 -> ADR-019 -> ADR-020 -> ADR-021.

**To understand the Decision Index and MCP:** ADR-023 -> ADR-027 -> ADR-029
-> ADR-030. Then ADR-031 for DG1 governance semantics.

**To understand Audit evidence:** ADR-024 -> ADR-026 -> ADR-028 -> ADR-029.
Read proposed ADR-025 only for the deferred trusted-attestation direction.

# Source-to-enforcement trace

A useful mental model for the product is:

```text
human architectural intent
        |
        v
ADR / structured decision source
        |
        v
validated decision representation
        |
        +------------------+
        |                  |
        v                  v
relevant context      typed enforceable rule
(retrieval)           + applicability
        |                  |
        v                  v
coding agent          deterministic evaluation
        |                  |
        +--------+---------+
                 |
                 v
          allow / warn / fail
                 |
                 v
        evidence + audit state
```

The key architectural rule is that **retrieval relevance does not decide
enforcement authority**. A decision may be useful context without being
mechanically enforceable, and a typed enforceable rule must not disappear
merely because retrieval ranking is low.

# Maintenance rules

Architecture documentation is governed by
[`documentation-governance.md`](./documentation-governance.md). Every PR
classifies architecture impact, and architecture-affecting changes update the
relevant views in the same PR.

When changing this document:

1. Check the implementation and the governing accepted ADRs together.
2. Check ADR frontmatter status; do not describe `proposed` as governing.
3. Do not copy detailed ADR contracts into this overview. Link to them.
4. Keep the O1A research boundary visibly separate from canonical product
   authority.
5. Update the C4 views when a responsibility or authority boundary changes,
   not for every new module or helper function.
6. If implementation and an accepted ADR disagree, surface the discrepancy;
   do not silently choose one representation or hide the drift.
7. Keep current and target architecture visibly distinct.

## Related architecture documentation

- [Architecture documentation governance](./documentation-governance.md)
- [Mneme Architecture Documentation Standard v1](./architecture-documentation-standard-v1.md)
- [Current phase](./current-phase.md)
- [Governance representation](./governance-representation.md)
- [Layer 1 freeze](./layer1-freeze-e73ff7d.md)
- [Supplementary architecture diagrams](../architecture-diagrams.md)
- [Archify view and import boundary check](./archify/README.md) (optional tooling)
- [Integration support matrix](../integrations/README.md)
- [Full ADR corpus](../adr/)
