---
id: ADR-036
title: "Owner-Led Migration of Legacy \"no X\" Constraints"
status: accepted
priority: normal
date: 2026-12-30
scope: enforcement.legacy_constraint_migration
---

# ADR-036: Owner-Led Migration of Legacy "no X" Constraints

**Status:** **Accepted.** Owner decision, 2026-12-30: Theo Valmis, recorded
on PR #900. Acceptance settles the approach only. It authorizes no
implementation or migration, and it does not resolve #879.
**Date:** 2026-12-30
**Deciders:** Theo Valmis
**Reviewer:** Sol (Mneme Core reviewer) asked for a revision of the first
draft. All five requested changes are applied. This text has not been
re-reviewed.
**Related issues:** #879 (P0, remains open), #150

---

## Context

Multi-term "no X" constraints match on any single word, which caused #879. The interim exception ADR-035-IE-879 makes them advisory until 2027-02-28. ADR-035 says the lasting answer is an owner-authorized migration, followed by live validation.

Development findings from 2026-12-30 (one reader, not validation evidence; the working data stays private because it covers a private consumer repository):

- Of ten real or representative rules, 4 convert fully to `FORBID_LITERAL`, 3 partly, 2 need prefix matching, and 1 is a historical note that no rule can express.
- That note caused 285 of the 362 matches (79%) in the original #879 investigation.
- On 1,268 commits of a consumer repository, the converted rules raised 9 flags. All 9 match the rule as authored. Three predate the decision and some may be accepted exceptions, so they are not nine established violations.
- The research does not establish complete protection or recall.

## Decision

### 1. The owner chooses an outcome for each constraint

| Choice | Result | Available |
|---|---|---|
| Convert to an exact typed rule | Blocks in strict mode, as typed rules do today | Now |
| Keep as guidance or a historical record | Stays readable, with no enforcement | Now, by rewording |
| Leave as legacy prose | ADR-035 O-2(c) and O-3 apply unchanged | Now |
| Convert to an advisory phrase rule (§3) | Reported, never blocks | Only after ADR-035 Stages 2 to 4 |

Every choice goes through the existing ADR authoring, validation and approval route. The same change removes or rewords the legacy constraint, so it does not keep matching on its own. Any coverage lost is written into the decision.

### 2. Migration help

- A read-only report lists legacy "no X" constraints and flags those that look like historical notes (for example, "was made"). The flag is a prompt to the owner, not a classification, and changes nothing.
- A preview shows what a proposed rule would match in the repository before approval.
- An agent may draft a rule. Mneme makes no model calls, and a proposal has no authority until approved (ADR-027).

This uses existing rule types only and does not wait for ADR-035's later stages.

### 3. Advisory phrase rules stay inside ADR-035

A future rule type, provisionally `MATCH_PHRASE`, would describe only how a phrase is matched. Whether it blocks or advises is a separate, governed declaration, so changing that never changes the rule's identity (O-8). It waits for `mneme.check/v2`, the activation prerequisites and the ADR-026 amendment. The advisory output in 0.12.1 is a temporary exception, not a foundation for it. This ADR does not authorize it.

### 4. After 28 February 2027

- Constraints nobody has migrated return to legacy blocking when the interim exception ends. Critical controls are not silently downgraded.
- The release that ships §2 announces the expiry and points to the report.
- On 1 February the owner reviews progress. If needed, one extension to 31 May 2027 is approved and released separately, before expiry.

## Consequences

- ADR-035 is not amended, and no rule is downgraded automatically.
- Owners who do nothing get the #879 behaviour back after expiry.
- #879 closes only after its own constraint is migrated by its owner and validated live.

## Alternatives rejected

- **Make all unconverted constraints warn-only.** Critical rules would lose blocking without anyone deciding it.
- **An advise-only rule type now.** It would tie authority to the rule type and bypass ADR-035's prerequisites.
- **More matcher tuning.** Already failed validation twice.

## Not in scope

- Prefix matching for known credentials (`FORBID_PREFIX`), which gets its own ADR.
- Linking decisions to tests, import-boundary, config-value and schema rules, and model-based checks.
- ADR-035 Stage 1 step 7.

## Related

- ADR-017: Enforcement Scope Is Independent of Retrieval Scope
- ADR-019: Typed Literal Rule Contract
- ADR-020: rule applicability
- ADR-027: Decision MCP proposal ingestion and authority boundary
- ADR-035: Enforcement Authority and Evidence Classification
- Issues #879 and #150
