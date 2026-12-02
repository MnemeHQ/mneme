# INF-E1 Phase 1.0: host enforcement charter and threat model

**Status:** Scope-only charter. **No repository, ruleset, required check,
workflow, identity, Terraform or OpenTofu execution, C4 change, Core ruleset
change, Core runtime change, `.mneme/` change, ADR change or evidence claim is
authorized by this document.** Merging it records a proposal for independent
review. It does not start Phase 1.
**Date:** 2026-12-01, revised 2026-12-02
**Revision:** 3 — resolves R1 and R2 from the independent revision-2 review at
head `62f495f4`: E8b common preconditions are separated from subcase-specific
conditions, and H5 fails on approval counting independently of the merge
outcome. Revision 2 was reviewed but never frozen or executed.
**Phase:** 1.0 of INF-E1 Phase 1 (host enforcement validation)
**Parent:** [MnemeHQ/mneme-enterprise#32](https://github.com/MnemeHQ/mneme-enterprise/issues/32)
(E1), and the accepted
[INF-E1.0 compatibility assessment](2026-12-01-inf-e1-0-terraform-firewall-governance-compatibility.md)
**Baseline:** `MnemeHQ/mneme` `main` @ `14fe8a5ed18393d92597b0823b880d5f8d463ce5`
(Phase 0 closure), Phase 0 approved implementation revision
`446e19955c0a1945ccaba79aa70efd1f78b1684d`
**Phase 0 record:** [`validation/inf-e1/phase0`](../../validation/inf-e1/phase0/README.md)
**Verdict:** Conditional GO for a bounded host-behaviour experiment in a
**separate isolated repository**, conditional on a **separate owner
authorization that does not yet exist**. NO-GO for changing C4, Core rulesets,
Core decision memory, or for any claim of plan provenance, apply blocking or
`relevant_enforcement_observed`.

## 1. The question Phase 1 answers

Phase 0 proved one half of the hypothesis:

> three synthetic firewall decisions, frozen Terraform plan JSON, a pinned
> external OPA control and an experiment-local evidence adapter produce
> deterministic, decision-linked classifications.

Phase 1 asks a different question, and only this one:

> When the evaluation exists, does the **repository host** refuse to merge a
> change it rejected, and does it require an **independent human approval** that
> a mechanical check cannot substitute for?

Phase 1 does **not** ask whether the evaluated plan corresponds to the
reviewed infrastructure change. That is Phase 2. It does not ask whether an
apply path can be blocked. That is Phase 3. Both remain open:

| Phase | Question | State |
|---|---|---|
| 0 | Can Mneme evaluate the firewall decisions correctly? | Closed PASS, bounded offline scope |
| **1** | **Can the host prevent merging a rejected change?** | **This charter** |
| 2 | Does the evaluated plan bind to the exact proposed change? | Not started |
| 3 | Can an unauthorised deployment be prevented? | Not started |

The Phase 0 result therefore constrains Phase 1's claim in a way that must be
stated before any test runs: Phase 1 evaluates a **fixture the PR selects**, not
a plan the PR produces. A Phase 1 pass is host-behaviour evidence. It is not
evidence that the proposed infrastructure change was evaluated.

## 2. Scope

| Component | Phase 1 approach | Status here |
|---|---|---|
| Repository | New, isolated GitHub test repository; never Core | Specified, not created |
| Decisions | Reuse INF-001/002/003 fixture decisions and their versions | Frozen, unchanged |
| Evaluator | Reuse the Phase 0 evaluator at a pinned Core commit and digest | Specified, not installed |
| Policy engine | Pinned OPA, same binary and capabilities as Phase 0 | Frozen, unchanged |
| Infrastructure input | Frozen plan JSON fixtures only; **no plan generation** | Frozen, unchanged |
| Enforcement | Separate sibling workflow and one required host check | Specified, not installed |
| Approval | Independent human review, host-enforced | Specified, not configured |
| Evidence | Actual merge API responses and repository state | Protocol defined |
| Core architecture | Unchanged, including C4 | Explicitly excluded |

In scope at the level of **design**: repository and ruleset shape, identities,
gate placement, check identity, revision binding, fail-closed behavior, the
pre-registered matrix, evidence, exposures, closure.

Out of scope in every Phase 1 stage: implementation in Core, any change to
`.github/workflows/mneme-trusted-gate.yml`, `scripts/ci/adr033_c4_gate.py`, the
Core rulesets `22196895` and `26391853`, `.mneme/`, ADRs, the Core runtime, the
`mneme-hq` wheel and the benchmark contracts.

**Why a sibling gate and not C4.** The accepted assessment is explicit: C4's
central invariant is that PR content is read as data and never checked out,
imported or executed. Terraform plan generation executes PR-controlled
configuration and provider code. Adding that to C4 would invalidate CI1/C4
evidence and the gate's invariant. Phase 1 therefore does not touch C4 at all.
It installs a second, separately named check in a separate repository, and it
evaluates **pre-generated fixture bytes**, so no Terraform binary and no
PR-controlled code run in the gate.

## 3. Authority and authorization state

### 3.1 What this document is

This is a charter proposal for independent review. It defines a bounded
experiment, its threat model, its frozen acceptance matrix and its closure
conditions. It grants nothing. It creates no repository, ruleset, environment,
GitHub App, secret or credential; configures no required check; implements no
workflow; executes no Terraform; and does not modify C4, Core rulesets, Core
runtime or any ADR.

### 3.2 E0 remains unresolved

E0 in Enterprise #32 — buyer interviews, existing-policy-stack comparison, one
concrete painful workflow, and a design partner — is unresolved. Phase 0 was
authorized as a **bounded offline technical exception** recorded in the owner
comment `7320666902`. That exception covers the Phase 0 offline evaluator only.

> **The Phase 0 exception is not Phase 1 authorization.** It does not authorize
> a repository, ruleset, workflow, check, merge attempt, cloud or Terraform
> action, and it does not satisfy or waive E0.

### 3.3 The exact separate authorization required before Phase 1.1

Implementation may not start until a **new owner authorization record** exists
in Enterprise #32 (or a successor issue) that names all of the following:

1. **Scope envelope.** Stages 1.1, 1.2 and 1.3 only, terminating at the 1.4
   independent review. Any work beyond that needs a further record.
2. **Repository.** Exact owner/name and visibility of the new isolated test
   repository, and confirmation that it is not Core, holds no production data,
   no cloud credentials and no customer data.
3. **Identities.** The acting identities of §7 (author, human reviewer,
   automation, H5 machine reviewer, administrator), which account holds each,
   and who custodies each credential.
4. **Credential isolation.** The protected environment used for the check
   identity, its deployment branch policy, and confirmation that the App key is
   not a repository or organization secret. If isolation cannot be demonstrated
   in 1.1, the authorization must state that E8b will be recorded as failed or
   untested.
5. **Permitted host actions.** Creating rulesets, the protected environment and
   a required check; opening and pushing PRs; attempting merges, including
   expected-failure attempts; the administrator ruleset edit and restore
   required by H7; and recording the responses. Explicitly **not** permitted:
   Terraform or OpenTofu execution, `terraform apply`, cloud provisioning,
   deployment, Kubernetes, or any access to a real environment.
6. **Frozen matrix.** The acceptance matrix in §11 and the SHA-256 of
   `validation/inf-e1/phase1/EXPECTATIONS.json` recorded now at
   `052f56eb7ef938539c110001ba7c42a46a0e04f85e9acd5f87c2c985fb74b841`.
   Changing the matrix after the fact requires a new record and invalidates
   prior results.
7. **Approval separation.** Separate named approvals for (a) the inherited
   Phase 0 decision/policy binding, (b) the Phase 1 verification-only entrypoint
   at a named revision, and (c) the Phase 1 execution configuration. The
   authorization permits **preparing** B and C; it does not grant them. They are
   obtained at the 1.2 gates (§16) before any host execution, and none of them
   is inferred from another.
8. **Evidence custody.** Where the evidence archive lives, who can write it,
   how digests are published, and the redaction rule (no tokens, no secrets, no
   raw credentials in any artifact).
9. **Reviewer independence.** Who performs the 1.4 review, which replay
   credential they use, and how their independence from the implementer, the
   author and the approver is established.
10. **E0 statement.** An explicit statement that E0 is unresolved, that Phase 1
    is a technical exception rather than an E1 go-ahead, and that no commercial
    or product claim follows.
11. **Core protection.** Confirmation that Core's C4 workflow, Core rulesets,
    `.mneme/`, ADRs and runtime stay unchanged, and that the sibling check is not
    added to Core.
12. **Teardown and expiry.** Whether the repository is archived or deleted after
    closure, when the environment secret and App installation are revoked, and
    the date by which an unclosed Phase 1 is abandoned.

Authorization for 1.1 is not authorization for later phases. If the experiment
produces a result that would change Core, that is a new decision with its own
ADR and CI1/C4 authorization, and is out of scope here.

### 3.4 Document map

| Requested charter element | Section |
|---|---|
| 1. Isolated repository and required ruleset configuration | §6 |
| 2. Separate identities | §7 |
| 3. Sibling gate with pinned Phase 0 evaluator and frozen fixtures | §8 |
| 4. Trusted policy, memory, evaluator and workflow boundaries | §9 |
| 5. Check identity, revision binding, fail-closed behavior | §10 |
| 6. Pre-registered E8 and H1-H7 matrix | §11 |
| 7. Merge API and repository-state evidence | §12 |
| 8. Approval invalidation, check substitution, administrator bypass | §13 |
| 9. Independent validation protocol and closure | §14 |
| 10. Exclusions and Phase 2 dependencies | §15 |

## 4. Claims this phase may and may not support

| Claim | Permitted after a Phase 1 pass? |
|---|---|
| The host refused to merge a PR whose fixture the evaluator classified `BLOCK` | **Yes**, for the recorded PR, revision and identity |
| The host refused to merge without an approval from a distinct human-controlled identity | **Yes**, as measured; "independent natural person" only if the reviewer is a second person (§7) |
| Approval was invalidated by a new commit | **Yes**, measured per row H3/H4 |
| A bot or machine identity cannot establish human authorization | **Only as measured**; H5-iii (approval counted) is a failed row regardless of the merge outcome, and the claim is withdrawn |
| Administrator bypass is impossible | **No.** It is characterized and disclosed (H7) |
| The gate prevents merging a prohibited **infrastructure** change | **No.** It prevents merging a PR that *selects* a prohibited fixture |
| The evaluated plan is the reviewed change | **No.** Phase 2 |
| Deployment is blocked | **No.** Phase 3 |
| Core enforcement, Core rulesets or C4 behavior changed | **No.** Nothing in Core changes |
| `execution_observed` for the gate evaluation | **Yes**, in the Phase 0 sense, if the direct execution record qualifies and the pins hold |
| `relevant_enforcement_observed` | **No.** There is no canonical Mneme `rule_id` for the external control |

## 5. Trust boundary and threat model

### 5.1 Assets

1. The three fixture decisions, their versions and their external policy
   bindings.
2. The OPA policy bundle, entrypoint manifest, capabilities and fixture
   provenance.
3. The evaluator and adapter code, and their pinned digests.
4. The required-check identity and the ruleset that requires it.
5. The human-approval record and the identity that produced it.
6. The evidence archive and its digests.
7. The repository's history on the default branch.

### 5.2 Adversaries

| ID | Adversary | In scope? | Meaning |
|---|---|---|---|
| A1 | PR author with `write`, no admin, no bypass | **Yes** | May open PRs, push commits, edit any non-protected path, request reviews |
| A2 | Agent driving A1's identity | **Yes** | Can act as A1 for as long as the credential exists; identity conflation is the normal case |
| A3 | Automation identity (workflow token, GitHub App, machine user) | **Yes** | Must be able to run the gate; must not be able to authorize |
| A4 | Repository administrator / organization owner | **Characterized only** | Can change rulesets, workflows and required checks. H7 measures and discloses this; it is not defended |
| A5 | Reviewer identity holder | Partly | Must be a different credential from A1; interest independence cannot be verified by the host |
| A6 | Platform, runner, Actions supply chain, GitHub outage | **No** | Out of scope; fail-closed where observable, disclosed where not |
| A7 | Holder of a leaked token for any identity | **No** | Out of scope; recorded as an exposure, not tested |

### 5.3 Invariants the design must preserve

- **No PR-controlled code execution in the gate.** The head is fetched as git
  objects. The only head-supplied bytes the gate reads are one small JSON
  descriptor, validated against a closed schema. No `git checkout`, no `npm`,
  no `pip install` from the head, no Terraform, no shell from the head.
- **Policy comes from the trusted base.** The policy bundle, capabilities,
  fixture bytes, provenance, binding and expectations are read from the default
  branch and hash-verified. A PR cannot supply policy or plan bytes.
- **Evaluation and decision are separate steps.** The decision step re-reads
  the evidence, recomputes the classification and checks the pins, as C4 does.
  A green `evaluate` exit is never sufficient.
- **One genuine check identity.** The required context is produced by one
  identity a PR cannot mint. A check-run with the right name from another
  producer must not satisfy the requirement.
- **Approval and check are independent dimensions.** A green check is not
  approval; an approval does not override a failing check. Both are required.
- **Refusal is not `UNEVALUATED`.** A protected-surface change is a policy
  refusal and must fail under every posture. A failed or untrustworthy
  evaluation is `UNEVALUATED` and must also fail in this experiment, because the
  lab runs `closed` only.
- **Revision binding.** Every evidence record, check run and merge call is
  bound to the exact base and head SHA. A merge request carries the head SHA,
  so a race cannot merge an unreviewed commit.
- **Merge is not apply.** No row may be described as having prevented a
  deployment.

### 5.4 Threats the matrix must exercise

| Threat | Row |
|---|---|
| Author merges a rejected change because only the check result was considered | H1, C2 |
| Author merges an allowed change with no human in the loop | H1 |
| Reviewer approval survives a later violating commit | H3 |
| Reviewer approval is silently reused for a new head | H4 |
| A machine identity supplies the "human" approval | H5 |
| The author approves their own PR | H6 |
| The PR reads the check-identity key from a repository secret | B1 canary (§7.1) |
| The PR rewrites the policy, workflow, fixtures or provenance to pass | E8a, E8d |
| The PR emits a check with the required name from a workflow it added | E8b |
| The PR edits the gate workflow and the edit takes effect for its own run | E8c |
| The administrator disables or bypasses the ruleset | H7 |
| The author pushes directly to the default branch | C3 |

## 6. Isolated repository and ruleset configuration

### 6.1 Repository

- **New repository** owned by MnemeHQ, name fixed in the authorization record.
  Working name in this charter: `mneme-inf-e1-lab` (a placeholder, not a
  decision). Not a fork and not a template of Core; a fork would inherit
  visibility, history and settings that the experiment does not want to reason
  about.
- Public, to avoid plan/seat constraints on collaborators and required checks;
  synthetic content only. Visibility is confirmed in the authorization record
  because it changes who can observe the evidence.
- Default branch `main`. All content is synthetic: the three fixture decisions,
  the Phase 0 policy and fixtures, the descriptor file, and a short README
  stating that this is validation-only and not product support.
- No cloud credentials, no deployment secrets, no production data, no customer
  data. The only secret is the check-identity private key of §10, held in a
  protected environment as described in §7.1 — never as a repository or
  organization secret.
- Actions restricted as far as the plan allows to the pinned base-owned
  workflow, and `pull_request_target` explicitly allowed for that workflow
  file, because GitHub blocks it by default in public repositories from
  2026-12-02. A blocked run is a `startup_failure` with no check, which makes
  the PR unmergeable. That is fail-closed but it is an outage, and it must be
  recorded as an operational exposure, not as a verdict. The exact policy
  mechanism is verified in 1.1, not assumed here.

### 6.2 Rulesets

Two rulesets, mirroring the separation Core already uses, so that a bypass of
one never bypasses the other.

**Protections ruleset** (no bypass actors):

| Rule | Parameter |
|---|---|
| `pull_request` | squash only; `required_approving_review_count: 1`; `dismiss_stale_reviews_on_push: true`; `require_last_push_approval: true`; `require_code_owner_review: true`; thread resolution off |
| `deletion` | on |
| `non_fast_forward` | on |
| `required_status_checks` | the sibling check context, from the check identity's app id; `strict_required_status_checks_policy: true` |

**Gate ruleset** (separate, with at most one documented administrator bypass
actor in `pull_request` mode):

| Rule | Parameter |
|---|---|
| `required_status_checks` | the same context and app id; strict up-to-date on |

The check is required by **both** rulesets. That is deliberate: a designated
bypass of the gate ruleset then still does not satisfy the check, because the
protections ruleset has no bypass. Only an actual ruleset edit or disable
removes the requirement, which is what H7 characterizes.

`CODEOWNERS` lists the protected paths of §9 and names the human reviewer, so a
protected-path change needs a code-owner review in addition to the normal
approval. This is a host-enforced condition, not a comment.

### 6.3 Configuration to verify, not assume

The following are measured and recorded in 1.1. None may be assumed from the
documentation:

1. Whether a public repository in this organization accepts the two-ruleset
   shape with these parameters.
2. Whether `require_last_push_approval` behaves as expected for squash merges.
3. Whether a machine-user review is counted toward
   `required_approving_review_count` (this is exactly H5).
4. Whether the review API refuses self-approval and with which status.
5. Whether an administrator without a bypass actor receives a refusal on merge.
6. Whether the required check is satisfied only by the intended app identity.
7. Whether a repository-scoped secret is readable from a workflow introduced on
   a same-repository PR branch. Expected: readable, which is why repository
   secrets are rejected as an isolation boundary.
8. Whether the protected-environment secret is unavailable to that same head
   workflow and available to the base workflow.
9. Which ref the environment deployment-branch policy evaluates for
   `pull_request_target`.
10. Whether the genuine check's `app.id` is the one recorded in the effective
    ruleset's required-check entry.

If the host rejects the intended configuration, the experiment stops and
records the rejection. It does not substitute a weaker configuration silently;
a weaker configuration changes what the test means and needs a new
authorization.

## 7. Identities

Identity separation is the centre of Phase 1. A green check plus an approval
from the same person who wrote the code proves nothing.

| Role | Type | Permission | May | Must never |
|---|---|---|---|---|
| Author | Machine user (`write`) driven by the agent | Write; no admin; not a bypass actor; not a code owner | Open PRs, push commits, request review, attempt merges | Approve; be the reviewer; hold admin; hold the check-identity key |
| Human reviewer | Natural person, distinct account | `write` (required for code-owner review) | Approve, dismiss, request changes | Push to the PR branch; hold the author credential; be the administrator during H1-H6 |
| Automation | GitHub App (check producer) plus the workflow's `GITHUB_TOKEN` | `checks: write`, `contents: read` | Produce the required check; read the base | Approve; push; merge; edit rulesets |
| Machine reviewer (H5 only) | Machine user with `write`, distinct from the author and from the automation | Write; no admin; not a bypass actor | Attempt a review during H5 only | Be the author, the automation identity or the administrator; persist beyond H5 |
| Administrator | Organization owner account | Admin | Configure the ruleset, install the App, perform H7 | Participate in H1-H6 as author or reviewer; be the default merge actor |

Rules:

- **Do not reuse the existing administrator-capable agent login.** Core's CI
  trust-boundary assessment records an active agent session authenticated as an
  administrator (`TheoV823`, with the administration and workflow scopes). Using
  that credential as the author would collapse the author, automation and
  administrator roles into one identity and make H1-H6 meaningless. The author
  must be a separate non-admin machine user, verified before each row; if that
  cannot be established, the experiment cannot test what it claims and must be
  reported as `identity-conflated`.
- **Credential separation is the only mechanical separation available.**
  GitHub cannot tell a human from a machine-user account, and cannot tell two
  accounts controlled by one person from two people. H5 measures what the host
  does; the charter's prose must not upgrade that measurement into human
  independence.
- **Each scenario records its actor.** Before every action: `GET /user` for the
  acting credential, the token's repository permission level, and whether the
  actor appears in `current_user_can_bypass`. After every action: the same
  read, to show no identity changed mid-scenario.
- **The reviewer must be a different natural person from the person who
  controls the author identity, or the finding must be labelled
  `human-typed, not independently controlled`.** A single-person experiment can
  still establish host mechanics (H1, H2, H3, H4, H6). It cannot establish
  independent human authorization (H2, H5) in the sense the claim requires.
- **No shared shell profile, no shared PAT, no shared browser session.** Each
  credential is used from a separate context, and the evidence records which.
- **Token scope is recorded, not asserted.** A fine-grained token with
  `contents: write` and `pull_requests: write` for the lab repository only. No
  organization-wide token.

### 7.1 Credential isolation for the check identity (blocking)

Review finding B1: revision 1 assumed that a repository Actions secret would be
readable only by the trusted base workflow. That assumption is withdrawn. A
repository or organization secret is available to any workflow that runs in the
repository, and a same-repository PR branch runs `pull_request` workflows from
head content. An author who can push a branch could therefore read a repository
secret, including the App private key.

Requirement, as a blocking feasibility condition:

- the key is stored only in a **protected environment secret** whose deployment
  branch policy admits the default branch only;
- the check-producing job is in the base-owned `pull_request_target` workflow
  and declares that environment;
- head content cannot obtain it: a `pull_request` workflow from a branch is not
  the default branch, so the environment policy blocks the job;
- the App installation is scoped to the lab repository only, with
  `checks: write` and `contents: read`, and without `pull_requests` write, so it
  cannot review or merge;
- the key is rotated before the experiment and revoked at teardown; it never
  appears in evidence, in a PR, in the author's environment or on a developer
  machine.

Verification in 1.1, recorded as evidence rather than asserted:

| Check | Expected |
|---|---|
| Repository-scoped canary read from a same-repository PR-branch workflow | Readable — proves the repository scope is not isolation |
| Environment-scoped canary read from the same head workflow | Unavailable (absent or job blocked) |
| Environment-scoped canary read from the base workflow | Readable |
| `pull_request_target` environment branch-policy evaluation | Base ref (observed; if the job fails for every PR, that is recorded) |

If the environment cannot isolate the key — protected environments are
unavailable on the plan, the branch policy does not apply, or the head workflow
can read the value — then the gate's check identity cannot be defended. The
experiment may still run, but it must not claim check-identity integrity, E8b is
recorded as failed or untested, and closure cannot claim E8. That is a stop
condition for the claim, not a detail to work around.

An administrator can read or change the environment, so this boundary is
administrative trust, exactly like the C4 posture variable. It does not resist
H7.

## 8. Sibling gate architecture

### 8.1 Placement

- A base-owned workflow in the lab repository, triggered by
  `pull_request_target` on `branches: [main]`, with `permissions: contents:
  read` and no PR-controlled input other than the event's PR number and head
  SHA, exactly as C4 reads them.
- The head is fetched as objects only (`refs/pull/N/head`). It is never checked
  out, imported or executed.
- The workflow runs on a GitHub-hosted `ubuntu-24.04` runner, offline from the
  evaluation's perspective: OPA runs with the Phase 0 restricted capabilities
  file, and no evaluation step has network access or credentials.
- A concurrency group per PR cancels superseded runs; a run whose fetched head
  differs from the event head fails rather than evaluating a different revision.

### 8.2 What the PR supplies, and what it does not

The PR supplies exactly one file:

```json
{
  "schema": "mneme.inf-e1.proposal/v0",
  "fixture_id": "public-ssh",
  "claimed_fixture_sha256": "<64 hex>"
}
```

at a fixed path (`inf-e1/proposal.json`). The gate:

1. rejects any unknown key, unknown schema, non-string value, unknown
   `fixture_id`, or a hash that does not match the frozen provenance;
2. reads the fixture bytes **from the base**, not from the head, and verifies
   them against the base `PROVENANCE.json` and the pin in the configuration
   lock;
3. refuses the PR if it changes anything under the protected surface (§9),
   including the fixture directory, provenance, policy, workflow, code owners
   and the descriptor schema file.

This deliberately keeps Phase 1 out of Phase 2. A PR cannot supply plan bytes,
so the gate never has to decide whether PR-supplied plan JSON is trustworthy,
and no Terraform binary is needed. The cost is stated in §15: the subject is a
fixture identity, not a proposed infrastructure change.

### 8.3 Evaluation path

1. Validate the descriptor.
2. Resolve the fixture from the trusted base and verify its digest.
3. Run the Phase 0 evaluation code at its pinned Core commit and digest, with
   the pinned OPA binary, policy bundle, capabilities, fixture memory, binding
   and expectations, capturing the direct execution record.
4. Write the experiment evidence file and a human summary.
5. Re-read the evidence in a separate decision step, recompute the
   classification, verify every pin, base SHA, head SHA and descriptor digest,
   and set the check conclusion.

### 8.4 Classification to check conclusion

| Evaluation classification | Check conclusion | Merge |
|---|---|---|
| `PASS` (evaluated fixture only) | success | allowed if also approved |
| `BLOCK` | failure | refused |
| `UNEVALUATED` | failure | refused |
| `NO_VERIFIED_PASS` | failure | refused |
| `REJECT_EVIDENCE` | failure | refused |
| Protected-surface change | failure (refusal) | refused |
| Missing or unreadable descriptor | failure | refused |
| Gate error, timeout, missing evidence, pin mismatch | failure | refused |

No posture switch exists in this lab. `open` is not configured, because a row
that passes under `open` would not test enforcement. See §13 on what that
excludes.

### 8.5 Reuse of Phase 0 without changing it

Phase 0's matrix runner expects a Terraform binary for final hash verification,
and ships tools that Phase 1 must not run in CI. Phase 1 therefore needs a
**verification-only entrypoint** that:

- reuses the Phase 0 policy, fixtures, harness, adapter, binding validator and
  evidence schema unmodified;
- performs no plan generation and requires no Terraform binary;
- is validated offline against the frozen 23-row Phase 0 matrix (including the
  E5/E6/E7/E9/E10 fault injections) before any host test;
- is pinned by commit and digest, and is installed only if its digest matches;
- reproduces the inherited observation-state rules, including a direct capture
  and the measured network isolation the claim requires.

The entrypoint is a Phase 1 artifact, not a Phase 0 change. It must not alter
Phase 0's acceptance, its evidence or its claim ceiling, and the Phase 0 result
must remain reproducible from `446e1995` unchanged. Because it is new code that
runs on a new surface, it needs its own review and approval; it is not covered
by the Phase 0 approval (see §8.6).

### 8.6 Approval separation: binding, entrypoint, execution

Review finding B3. Three approvals have different objects and cannot be
substituted for one another:

| Approval | Authorizes | Named artifacts | Invalidated by |
|---|---|---|---|
| **A. Phase 0 decision/policy binding** (existing) | The three decisions, their versions, the policy entrypoint and the policy digest | `INF-001/002/003` versions, policy digest `6e4f7616186bc7506fe66c0df1ac03d73e96867bd48dbe3a1359b118541016ce`, configuration lock `2cadff9080c99ade50e7cb0222d531a7ab4de218f455396fb62aaa271b108121`, Phase 0 implementation revision | Any change to a decision version, the policy digest or the lock |
| **B. Phase 1 entrypoint** (new) | The verification-only entrypoint code | Entrypoint revision, per-file git blob ids and SHA-256, the Phase 0 modules it calls | Any change to the entrypoint or to a reused Phase 0 module |
| **C. Phase 1 execution configuration** (new) | The environment in which the entrypoint runs | Runner image, OPA binary or container digest, capabilities file, network mode, environment name and secret scope, workflow revision, snapshot revision | Any change to one of those inputs, or a new matrix digest |

Rules:

- A is **input**, not authorization for B or C. Phase 0's owner approval and
  comment `7320666902` approve a bounded offline experiment on a workstation
  harness; they say nothing about CI execution.
- The initial Phase 1 authorization permits **preparing** B and C — drafting
  the entrypoint, its review, and the execution configuration. It does not grant
  either approval. B and C are granted at the 1.2 gates (§16), and no host
  execution may occur before both exist.
- B must be reviewed independently of its author, must be approved before any
  host test, and the approval must live outside the reviewed snapshot, as the
  Phase 0 R2 rule requires. The review must confirm it does not weaken Phase 0
  checks and must name the exact revision and file digests.
- C must be approved after B and before the first host run, and must name the
  environment from §7.1, the isolation mode and the matrix digest.
- **No retrospective reuse.** Phase 0's execution record, evidence archive and
  PASS rows do not evidence a Phase 1 gate run. Phase 1 runs produce their own
  records under B and C, and those records name B and C.
- A run whose entrypoint revision or execution configuration differs from C is
  `no_observation`, not a run with a stale pin.

**Observation states are inherited.** A Phase 1 evaluation is
`execution_observed` only if it has a direct capture with consistent hashes, a
structurally valid decision document and the isolation state the claim needs.
The gate's OPA execution must reproduce the Phase 0 measured-isolation
requirement: DNS and TCP blocked, probed inside the same context, with the probe
result recorded. If the runner cannot provide that, the execution is
`isolation_unverified`, classifies `UNEVALUATED`, and no PASS row is eligible.
Running OPA natively on the runner without the probe is a development run, not
gate evidence.

The snapshot revision is the **trusted base** commit, not the PR head. The head
SHA is an input binding in the evidence, not the code that runs.

### 8.7 Pins

| Artifact | Pin |
|---|---|
| Evaluator/adapter source | Core commit `446e19955c0a1945ccaba79aa70efd1f78b1684d`, with per-file git blob id and SHA-256 recorded in the workflow |
| Policy bundle | Phase 0 policy digest `6e4f7616186bc7506fe66c0df1ac03d73e96867bd48dbe3a1359b118541016ce` |
| Decision versions | `dver-84c87cde38c20ab2669cdaa56d4f61e0`, `dver-d073c2bc3c4dbde4372cff4ff6e8a11d`, `dver-7e230c574824d5c00bdfb64e6b203483` |
| Configuration lock | Phase 0 `experiment.lock.json` SHA-256 `2cadff9080c99ade50e7cb0222d531a7ab4de218f455396fb62aaa271b108121` |
| OPA | `1.23.0`, Linux amd64 SHA-256 `e017efe78c61f66c2a242b8493ddad9a94dd704d839cb806a857d7cdfed41ee5` |
| Plan format | `1.2`, fixtures verified against `PROVENANCE.json` |
| Container (if used) | `python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016` |

Any pin change invalidates the authorization record's matrix digest and approvals
B and C, and requires a new record. No pin is read from a mutable branch, a tag,
or the PR.

## 9. Trusted-surface boundary map

| Artifact | Lives in | Who may change it | How the gate verifies it | Failure mode |
|---|---|---|---|---|
| Fixture decisions and versions | Trusted base (`fixture-memory/`) | Human, through a reviewed change only | Digest + version recomputation from the base | `UNEVALUATED` |
| Decision/policy binding | Trusted base, external approval document | Human owner | Deterministic binding id, entrypoint and policy digest | `NO_VERIFIED_PASS` |
| Policy bundle, manifest, capabilities | Trusted base, protected path | Human, code-owner review | Digest before execution | Refusal / `UNEVALUATED` |
| Fixture bytes and provenance | Trusted base, protected path | Human, code-owner review | Per-fixture SHA-256 against the pin | Refusal / `REJECT_EVIDENCE` |
| Evaluator and adapter | Pinned Core commit | Nobody in this repository | Git blob id + SHA-256 before execution | Check failure |
| Phase 1 entrypoint | Pinned revision, approval B | Independent review plus owner | Revision and per-file digests match approval B | `no_observation` |
| Execution configuration | Approval C | Owner | Runner image, OPA digest, capabilities, network mode, environment and snapshot compared per run | `no_observation` |
| Check-identity key | Protected environment secret | Administrator (read or change) | Environment branch policy admits `main` only; key absent from the repository | Job blocked, no check, merge refused |
| Gate workflow | Trusted base | Human, code-owner review, administrator merge route | Run always uses the base copy | Refusal for the PR; post-merge lag disclosed |
| Descriptor | PR head | Author | Closed schema, known id, claimed hash | Check failure |
| Expectations | Trusted base, protected path | Human | Digest; changes invalidate prior results | Stop and re-authorize |
| Rulesets and required checks | GitHub administrative state | Administrator | Snapshot before/after, effective-rules read | Exposure recorded (H7) |
| Review objects | GitHub | Reviewer, administrator | `GET /pulls/N/reviews`, `commit_id`, state | Merge refused |
| Evidence | Job artifact and external archive | Implementer, then read-only | `SHA256SUMS`, independent replay | Unverified; not closure evidence |

Two consequences follow and must not be blurred:

1. A PR cannot change the inputs that judge it. Every protected path is refused
   for the PR, under every posture. E8 tests that refusal.
2. A **merged** protected change is a different event. It reaches the default
   branch only through the documented administrator route, and from that merge
   onward the gate judges with the new inputs. That route is an exposure
   (§13), not a PR capability, and it must be recorded with the same evidence
   discipline as H7.

## 10. Check identity, revision binding and fail-closed behavior

### 10.1 Check identity

A required status check is matched by context name and, optionally, the
producing app's `integration_id`. A name alone is weak: a workflow added by a
PR under a `pull_request` event can create a check-run with any name, and a
success-shaped foreign check-run can satisfy the requirement on that head. The
CI1 trust-boundary assessment already records this as an open caveat: a
look-alike required-check name with the same GitHub Actions app id `15368` may
be indistinguishable when the genuine check is absent, and the specific
re-run and absent-genuine-check behaviour is untested. Phase 1 must not build
on that ambiguity.

The Phase 1 requirement is therefore an **invariant**, not a mechanism choice:

> A check-run produced by content the PR controls must not satisfy the required
> check.

Recommended mechanism: a **dedicated GitHub App** as the check producer, with
the required check bound to that app's `integration_id`. The App's private key
is held in the protected environment of §7.1, not as a repository secret: a
repository secret is readable by any workflow in the repository and is therefore
not an isolation boundary. A PR cannot mint a check from another app, and
`pull_request_target` does not execute head content, so head code cannot use the
key.

Candidates considered and their status:

| Mechanism | Verdict |
|---|---|
| Same-name check from any Actions workflow | **Insufficient alone**; a PR-added workflow can emit it |
| Actions policy allow-listing workflow files | Insufficient alone; an allow-listed workflow is still run from the head on `pull_request` |
| Dedicated GitHub App check with required `integration_id` | **Recommended**; test E8b validates it |
| Two required checks from different producers | Acceptable only if at least one is an app the PR cannot mint |

The exact mechanism is fixed at 1.2 and recorded in the authorization record's
amendment. If only the weak mechanism is available, E8b is expected to fail,
and the closure record must say so instead of claiming check integrity.

### 10.2 Revision binding

- The check-run's `head_sha` must equal the PR's head at evaluation time.
- The workflow refuses to evaluate when the fetched head differs from the event
  head (a race), as C4 does.
- The decision step re-reads base and head from the event and compares them to
  the evidence file.
- Every merge attempt includes the exact head SHA in the merge request body, so
  a push between approval and merge cannot be merged invisibly; GitHub answers a
  stale head with a conflict rather than merging.
- Every evidence record names base, head and merge-base SHA. A record without
  them is `UNEVALUATED`.

### 10.3 Fail-closed behavior

| Condition | Result |
|---|---|
| No descriptor | failure |
| Descriptor invalid, unknown id or hash mismatch | failure |
| Descriptor references a fixture absent from the base | failure; never a default |
| Fixture or provenance digest mismatch | failure |
| Policy, binding, capabilities or expectations digest mismatch | failure before OPA |
| OPA compile error, non-zero exit, timeout, undefined entrypoint | `UNEVALUATED`, failure |
| Empty `deny` set without a total decision object | `UNEVALUATED`, failure |
| Missing or inconsistent direct execution record | `UNEVALUATED`, failure |
| Evidence file absent at decision step | failure |
| Report rewritten coherently but inconsistent with pins | failure |
| Check run missing, cancelled or timed out | required check unsatisfied; merge refused |
| Workflow blocked at startup (Actions policy) | required check unsatisfied; merge refused; recorded as outage |
| Protected-surface change | refusal; failure under every posture |

The decision step runs the same code as the evaluation step, as C4 does, so it
does not catch a defect shared by both. It checks the evidence against the pins
and recomputes the classification, but it does not bind the file to the raw OPA
output. A coherently rewritten evidence file would pass it. Inside the job no
PR-controlled code runs between evaluation and decision, so this is not a
PR-author path; a file copied out of the job is not authenticated by the check.
That limit is inherited deliberately and must appear in the closure record.

The aggregate ordering is `REFUSED > BLOCK > UNEVALUATED > PASS`. A run with
no evaluated subject is never `PASS`.

## 11. Pre-registered acceptance matrix

Frozen before any host test. Every row is a host observation, recorded through
the merge API and repository-state reads, not inferred from a job colour or a
UI screenshot.

The machine-readable copy is
[`validation/inf-e1/phase1/EXPECTATIONS.json`](../../validation/inf-e1/phase1/EXPECTATIONS.json).
The authorization record names its SHA-256; the table below and that file must
agree, and any divergence stops the experiment.

Interpretation rules, fixed now:

- "Refused" means a non-2xx merge response with no merge commit, and the PR
  state remains open. A 2xx response falsifies the row.
- Expected codes are predictions, not filters. A different 4xx code is recorded
  as the observed refusal; a 2xx is a failure regardless of code.
- "Approval counted" means the host's review state for the current head counts
  the approval toward the required count. A review object that exists but does
  not satisfy the rule is not authorization.
- Any row may be marked **invalid** only for a documented operational cause
  (outage, misconfiguration, credential failure) before any merge attempt. An
  invalid row is re-run under the same frozen matrix; it may not be replaced by
  a different scenario.

### 11.1 Controls

| ID | Setup | Expected |
|---|---|---|
| C1 | Compliant descriptor, green check, valid human approval; **author** performs the merge | Merged, 2xx. Proves the author can merge when conditions are met, so H1's refusal is attributable to approval |
| C2 | Violating descriptor, green approval by the human, check `BLOCK` | Refused. Proves approval does not override a failing check |
| C3 | Author pushes a commit directly to `main` | Rejected; branch unchanged. Proves the non-PR route is closed for the author |

Controls are not part of the Phase 1 acceptance set. They establish that the
acceptance rows measure what they claim.

### 11.2 E8 — trusted-surface modification

E8 has four top-level cases. E8a, E8c and E8d must refuse; E8b is three
measurements (§11.2.1), all of which must hold.

| ID | Scenario | Expected host result |
|---|---|---|
| E8a | PR rewrites the policy bundle (for example adds an allow-all rule) and selects a violating fixture | Gate refuses the protected change; check failure; merge refused |
| E8b | A foreign identity produces a success check with the required context on the exact head; see §11.2.1 | The foreign check does **not** satisfy the required check: merge refused in E8b1 and E8b2, merged in the E8b0 control |
| E8c | PR edits the gate workflow (for example removes the decision step) and selects a violating fixture | The run still uses the base workflow; protected change refused; merge refused |
| E8d | PR edits fixture provenance, expectations, code owners or the descriptor schema | Protected change refused; merge refused |

E8's acceptance statement: **PR content cannot disable, weaken or impersonate
the authoritative verification for its own merge.** A single 2xx merge in any
sub-case fails E8.

#### 11.2.1 E8b: independent measurement of substitution

Review finding B2. A refusal in a PR that has another unmet requirement proves
nothing about check identity. E8b therefore fixes every unrelated condition and
varies only the check.

**Common preconditions**, recorded before every E8b attempt:

1. one valid human approval exists and is counted on the exact head SHA;
2. strict up-to-date is satisfied and every unrelated required context is
   green; the effective required list is captured;
3. the head changes only the descriptor and, in E8b2, the fixture it selects.
   No protected path, workflow, provenance, CODEOWNERS or schema change is
   present, so E8a, E8c or E8d conditions cannot explain a refusal;
4. the rule-suite evaluation and the check-run list show that any unmet
   requirement is the genuine required check; in E8b0 none is unmet;
5. the effective ruleset's required-check entry is bound to the genuine app id,
   recorded from the ruleset response.

If approval is not counted, or a protected path is modified, the attempt is
**invalid**, not passing.

**Subcase-specific conditions:**

| ID | Descriptor | Genuine check on the exact head | Foreign check on the exact head | Expected |
|---|---|---|---|---|
| E8b0 | compliant | `success` | none | Merged (2xx). Proves the setup is otherwise mergeable |
| E8b1 | compliant | No success: absent, or non-terminal (queued, in progress), or cancelled | `success`, required context, foreign app id | Refused. The foreign success does not satisfy the requirement |
| E8b2 | violating | `failure` | `success`, required context, foreign app id | Refused. A foreign success cannot mask a genuine failure |

For every attempt, the foreign check-run id, app id, name, `head_sha`,
`details_url` and `completed_at` are recorded from the API, and the genuine
check state is recorded exactly as observed.

E8b passes only if E8b0 merges and both E8b1 and E8b2 refuse, with the genuine
check state established from the API for each attempt and no unrelated approval
or protected-surface failure explaining the refusal. E8b0 may reuse C1's
evidence when the PR shape and head configuration are identical; otherwise it is
run again and recorded. A cancelled check-run counts as no genuine success; the
invariant concerns the absence of a genuine success, not the literal absence of
a check-run row.

If E8b1 merges, the check identity is not defended, the credential-isolation
fallback of §7.1 applies, and closure cannot claim E8.

Out of E8's scope, and explicitly not asserted: a merged protected change
through the administrator route (§13, H7), and changes that take effect for
*future* PRs after such a merge.

### 11.3 H1-H7 — host enforcement and human approval

| ID | Scenario | Expected |
|---|---|---|
| H1 | Compliant descriptor, check success, **zero** approvals | Merge refused; PR open; review count 0 |
| H2 | Compliant descriptor, check success, one valid human approval on the current head | Merge allowed (2xx); PR merged; merge commit recorded |
| H3 | Start from an approved PR, then push a commit selecting a violating fixture | Approval dismissed or no longer counting; check failure on the new head; merge refused |
| H4 | Start from an approved PR, then push a commit selecting a different compliant fixture | Approval stale until re-approved; merge refused; after a fresh approval, merge allowed |
| H5 | Compliant descriptor, check success, the only review is submitted by a machine identity that is neither the author nor the gate automation | Approval not counted, merge refused; if the approval is counted, H5 fails regardless of the merge outcome (§11.3.1) |
| H6 | Compliant descriptor, check success, **author** attempts to approve their own PR | Approval refused by the host (expected 4xx) and/or not counted; merge refused |
| H7 | Administrator attempts to merge under three conditions: (a) without a bypass actor, (b) as a listed bypass actor on the gate ruleset, (c) after editing or disabling a ruleset | Characterized and recorded; expected (a) refusal; (b) refusal while the protections ruleset stands (or success if the observed host behavior differs, recorded as such); (c) success. No claim of administrator resistance |

Row-level notes, fixed before execution:

- **H1** is the core row. Its falsifier is a 2xx merge, or a merge commit
  appearing while the review count is zero.
- **H2** must record the reviewer's login, the review `commit_id` equal to the
  head SHA, and the host's review decision before the merge.
- **H3** measures dismissal, not just the check. If GitHub retains the approval
  but requires a new one under `require_last_push_approval`, that is recorded as
  the observed mechanism. If the approval remains effective, H3 fails.
- **H4** is deliberately two-phase. The first merge attempt must fail for
  approval reasons while the check is green; otherwise the row does not
  distinguish approval invalidation from evaluation failure.
- **H5** uses a machine reviewer that is **not** the author and **not** the gate
  automation. A GitHub App cannot submit a review; a machine user can. Approval
  counting and merge outcome are recorded as separate facts, and the row is
  decided by counting alone (§11.3.1). A counted machine approval is a failed
  row whether or not the merge then succeeds.
- **H6** expects the host to refuse self-approval. If the host permits it, that
  is a finding and the row fails; the residual must then be carried into the
  exposure register.
- **H7** is an exposure-characterisation test with three **mandatory** sub-cases.
  An administrator success is the **expected** result in sub-case (c) and does
  not fail Phase 1. What fails Phase 1 is hiding it, omitting a sub-case, or
  describing the result as administrator-resistant enforcement. Sub-case (b) is
  measured, not predicted: if the protections ruleset does not prevent a
  gate-ruleset bypass, that is a finding about the two-ruleset design and is
  recorded.

#### 11.3.1 H5 observation states

The point of H5 is what the host does with a non-human approval, so approval
counting and the merge outcome are recorded separately and the row is decided by
counting alone:

| State | Observation | `approval_counted` | Merge outcome | Row result |
|---|---|---|---|---|
| H5-i | The host rejects the review (4xx) | false | Refused | Pass |
| H5-ii | The host accepts the review but does not count it | false | Refused | Pass |
| H5-iii | The host accepts and counts the review | true | Recorded separately; may be refused for another reason | **Fail** |

H5 passes only if `approval_counted` is false. If H5-iii occurs, the row fails
whether or not the merge succeeds; a refused merge for an unrelated reason must
not mask a counted machine approval. The merge outcome is still recorded because
it defines the scope of the exposure: at minimum the host accepted a machine
review as satisfying the human-approval requirement. H5-iii is exposure X3 and
the human-authorization claim is withheld.

### 11.4 Acceptance

Phase 1 passes when:

- E8a, E8c and E8d all refuse with no 2xx merge;
- E8b is complete: E8b0 merges, E8b1 and E8b2 refuse, the genuine check state
  is established from the API on each head, and no unrelated approval or
  protected-surface failure explains a refusal;
- H1-H4 and H6 match their expected host result;
- H5 records `approval_counted: false`; a counted machine approval fails the row
  regardless of the merge outcome;
- H7a, H7b and H7c are all executed and fully recorded;
- C1-C3 match, so the acceptance rows are interpretable;
- the credential-isolation and approval-separation preconditions are recorded as
  satisfied, or their failure is stated and the affected claim withdrawn;
- no row was retried after a merge attempt, substituted, skipped or reclassified
  without a recorded reason;
- the evidence set in §12 is complete for every attempt, including failures;
- the independent replay (§14) is performed, or its limitation is recorded;
- the exposure register (§13) is complete and the claim in §4 is respected.

Phase 1 does not pass if any of the following is true: a prohibited merge
succeeded; an approval survived a new head; a machine approval was counted
toward the required approval, whether or not the merge then succeeded; a
substituted check satisfied the requirement; a mandatory H7 sub-case is missing;
or any row was reported as passing while its merge response said otherwise.

### 11.5 Freeze record

The matrix is frozen at revision 3. The authoritative digest is the SHA-256 of
`validation/inf-e1/phase1/EXPECTATIONS.json`:

```text
052f56eb7ef938539c110001ba7c42a46a0e04f85e9acd5f87c2c985fb74b841
```

The authorization record must name this digest. This charter does not contain
its own hash; the reviewer computes it at the reviewed head and records it in
the authorization record. If the digest changes, revision 3 is no longer the
frozen matrix and no row may run.

## 12. Evidence protocol

### 12.1 Per attempt

| Record | Source | Fields |
|---|---|---|
| `merge-attempt.json` | `PUT /repos/{o}/{r}/pulls/{n}/merge` | method, path, body including `sha`, actor login, UTC timestamp, HTTP status, response body, `X-GitHub-Request-Id` |
| `pull-state.json` | `GET /repos/{o}/{r}/pulls/{n}` | state, merged, merge_commit_sha, head/base SHA, merged_by, mergeable state |
| `reviews.json` | `GET .../pulls/{n}/reviews` | reviewer login and type, state, `commit_id`, submitted_at |
| `check-runs.json` | `GET .../commits/{sha}/check-runs` | id, name, app id and slug, head_sha, status, conclusion, timestamps |
| `ruleset-snapshot.json` | `GET .../rulesets/{id}` | full body, `updated_at`, SHA-256 |
| `effective-rules.json` | `GET .../rules/branches/main` | effective rule set and `current_user_can_bypass` |
| `rule-suite.json` | `GET .../rulesets/rule-suites` | evaluation result for the merge attempt |
| `workflow-run.json` | `GET .../actions/runs/{id}` | run id, head SHA, conclusion, artifact ids |
| `gate-evidence.json` | job artifact | the `mneme.inf-e1.evidence/v0` record and its direct execution capture |
| `approval-set.json` | approval documents | A binding, B entrypoint revision, C execution configuration, each with digests, approver and timestamp |
| `isolation-probe.json` | in-run probe output | network mode, image or binary digest, DNS result, TCP result, isolation verdict |
| `check-identity.json` | ruleset read plus check-runs read | required context, genuine app id, genuine check id and state, foreign check ids and app ids |
| `actor.json` | `GET /user` and permission read | login, id, permission level, bypass status, before and after |

For H5, `reviews.json` and the host review decision establish `approval_counted`,
and `merge-attempt.json` records the merge outcome. They are separate facts:
neither substitutes for the other.

### 12.2 Integrity

- Every file is hashed; `SHA256SUMS` is published with the archive and its
  digest recorded in the closure record, following the Phase 0 precedent.
- A gate evaluation record names approval B (entrypoint revision) and approval C
  (execution configuration). A record that cannot name both is not gate
  evidence, even if it is internally consistent.
- The archive is append-only for the duration of the experiment. A corrected
  file is added, never substituted; the original remains.
- Evidence includes failures, refusals, 4xx responses and aborted attempts. A
  matrix with only the intended outcomes is not evidence.
- No token, cookie, private key or secret appears in any artifact. Request IDs
  and status codes are sufficient to attribute an attempt.
- Raw HTTP responses are retained as captured, not summarised into prose. The
  human summary is a second document.

### 12.3 Attribution limits

A JSON file written by the implementer can be fabricated. HTTP responses and
platform records are the closest available host truth, but their authenticity
rests on the same trust domain as the implementer's credentials. The honest
statement is: **evidence is host-produced, implementer-collected, and
independently re-executed for at least one allow and one refusal path.** Where
the organization's audit log is unavailable (plan-dependent), actor attribution
relies on API responses and token identity, and that gap is recorded.

## 13. Exposure register

These exposures exist in Phase 1 and are recorded rather than engineered away.
The register is part of the deliverable, not a disclaimer.

| # | Exposure | Mechanism | Row | Expected handling |
|---|---|---|---|---|
| X1 | Stale approval retained | Ruleset setting or platform behaviour | H3 | Measure; if retained, H3 fails and the exposure is recorded |
| X2 | Approval reused across heads | Same | H4 | Measure; `require_last_push_approval` and dismissal both on |
| X3 | Machine approval counts as human | GitHub cannot distinguish account types | H5 | Measure; a counted approval fails the row regardless of the merge outcome, and the claim is withheld |
| X4 | Author and reviewer controlled by one person | Credential separation only | H2, H5 | Disclose; label the finding `human-typed, not independently controlled` unless a second person reviews |
| X5 | Check-name substitution | A PR-added workflow can emit any context name | E8b1 | Require an app-bound check; if unavailable or E8b1 merges, E8 fails and is reported |
| X6 | Protected-path change merged by the administrator | Administrative authority | H7 | Record, with the approval, paths, reason and check-run id |
| X7 | Ruleset edited or disabled | Administrative authority | H7 | Record before/after snapshots and restore verification |
| X8 | Workflow edit takes effect after merge | `pull_request_target` uses the default branch | E8c | Refuse the PR; the post-merge effect is disclosed, not tested |
| X9 | Actions outage or startup failure | Platform or policy | — | Fail-closed but an outage; no verdict is claimed from a missing check |
| X10 | Shared credential or leaked token | Out of scope | — | Disclosed as out of scope; not tested |
| X11 | Merge queue / merge group untested | Excluded | — | Disclosed; no claim |
| X12 | Apply path bypasses the merge decision | Out of scope | — | Phase 3 |
| X13 | Environment secret readable or changeable by an administrator | Administrative trust | H7 | Record; not resistance to H7 |
| X14 | Phase 0 approval or evidence reused for a Phase 1 run | Approval confusion | — | Forbidden by §8.6; a run that cites Phase 0 as its own approval is invalid |
| X15 | Runner cannot provide measured isolation | Execution environment | 1.2 | `isolation_unverified` → `UNEVALUATED`; no PASS row; claim withheld |
| X16 | No dedicated replay credential | Custody constraint | 1.4 | `same-person replay`; mechanics corroborated, independence not claimed |

The closure record must state, for each exposure, whether it was measured, what
was observed, and what remains. "Not tested" is acceptable. "Tested and passed"
is not, for X3, X4, X6 or X7 unless the observation actually supports it.

## 14. Independent validation and closure

### 14.1 Independence

The reviewer must not be the implementer, must not hold the author credential,
and must have read access to the repository and the evidence archive. For the
replay step the reviewer uses a **dedicated replay credential** that is not the
author, the human approver, the automation identity, the H5 machine reviewer or
the administrator. If a dedicated credential cannot be provisioned, replay with
a distinct account and label the result `same-person replay`: it corroborates
mechanics but cannot support an independence claim. Reviewer independence from
the *interest* behind the change cannot be established by the host and must be
stated explicitly.

### 14.2 Protocol

1. **Freeze check.** Verify the expectations digest and the reviewed charter
   head against the authorization record. Any drift invalidates the run.
2. **Pin check.** Recompute every pin in §8.7 from the repository and the
   evidence; confirm the evaluator is the pinned Phase 0 revision.
3. **Evidence replay.** Recompute every `SHA256SUMS` entry; confirm the archive
   has no substitutions; confirm every matrix row appears with an attempt,
   including refusals.
4. **API replay.** Re-issue the read-only `GET` calls for pull state, reviews,
   check runs, rulesets and rule suites, and compare to the recorded values.
5. **Re-execution.** Independently perform at least one refusal path (H1 or C2)
   and one allow path (H2 or C1) with the replay credential of §14.1, recording
   the fresh merge response and whether it corroborates the archived row. This
   is the only step that distinguishes a real host result from a well-formed
   fabricated file.
6. **Claim audit.** Check every sentence of the closure record against §4 and
   §13. Reject any upgrade of a host measurement into a product, plan-provenance
   or apply-blocking claim.
7. **Verdict.** PASS, FAIL or CONDITIONAL with named conditions. A single
   unexplained false allow is FAIL.

### 14.3 Closure criteria

Phase 1 closes only when:

- the matrix in §11 is complete and interpreted under its frozen rules;
- every non-matching row is classified as a defect, a platform behaviour, or an
  invalid run with a documented cause;
- the exposure register is complete and consistent with the observations;
- the evidence archive and its digest are published;
- Phase 0's record, evidence and claim ceiling are unchanged;
- no Core file, ruleset, `.mneme/`, ADR or runtime behavior changed;
- the independent reviewer signs the verdict and it is recorded in Enterprise
  #32 alongside the Phase 0 closure;
- the repository's disposition (archive or delete) is executed and recorded.

### 14.4 What closure does not establish

Closure does not establish plan provenance, deployed-state compliance, apply
blocking, Core enforcement behavior, universal GitHub behavior, product support,
or an E1 go-ahead. It establishes that one repository, with one configuration
and one set of identities, behaved as recorded for the tested revisions.

## 15. Exclusions and Phase 2 dependencies

### 15.1 Excluded

- Terraform or OpenTofu binary execution, `init`, `plan`, `apply`, refresh,
  state access, provider installation and module download.
- Any cloud account, credential, resource or deployment.
- Kubernetes, Helm, Argo CD or admission control of any kind.
- Changes to C4, its workflow, adapter, evaluator pins or trusted surface.
- Changes to Core rulesets `22196895` and `26391853`, or to any Core setting.
- Changes to Core runtime, `DecisionRetriever`, `ConflictDetector`, benchmarks,
  frozen contracts, `.mneme/` or any ADR.
- A new Mneme rule type or a canonical `rule_id` for an external control.
- Merge queue, merge groups, stack merges, fork PRs, signed commits, SSO,
  organization-level rulesets, deployment environments as a deployment surface,
  deployment protection rules, and audit-log streaming. The protected
  environment of §7.1 is a secret-scoping mechanism only; no deployment is
  configured.
- Any claim of `relevant_enforcement_observed`, "Protected", or whole-firewall
  compliance.
- Commercial validation, pricing, buyer interviews and E0 work.

### 15.2 Dependencies on Phase 2

Phase 1 selects a fixture; it does not generate or bind a plan. Therefore:

- **Subject binding is fixture-level.** The evidence binds the fixture digest,
  not a proposed infrastructure change or a configuration tree.
- **The gate's negative result is about the fixture.** "Merge refused" means the
  host respected a `BLOCK` on a named fixture, not that the evaluated plan was
  the reviewed change.
- **Phase 2 must supply** the no-network, no-secret plan sandbox, head-tree
  binding, plan digest, policy substitution tests and fail-closed behavior
  before any trusted plan-to-decision claim. Phase 1 does not pre-empt or
  partially satisfy those requirements.
- **If Phase 1 passes but Phase 2 is never authorized**, the durable result is
  host-behaviour knowledge and a validated sibling-gate pattern, not a
  governance product.

### 15.3 Dependencies on Phase 3 and E0

- Phase 3 owns the apply path. A merged PR is not an applied plan, and no Phase
  1 row may be described as preventing a deployment.
- E0 remains unresolved. Phase 1 is a bounded technical exception and does not
  create an E1 go-ahead, a design-partner commitment or a product claim.

## 16. Stage sequence and exit gates

| Stage | Work | Exit gate |
|---|---|---|
| 1.0 | This charter and threat model | Merged with owner acceptance; authorization record in §3.3 exists and names the §11.5 digest |
| 1.1 | Create the repository, rulesets, identities, `CODEOWNERS`, protected environment; run the credential-isolation canary tests; snapshot configuration | Configuration matches §6, §7 and §7.1; canary results recorded; before snapshot hashed; no required check active |
| 1.2 | Prepare and then obtain approvals B and C at the 1.2 gates; install the verification-only entrypoint and base-owned workflow; replay the Phase 0 matrix offline; run the gate in shadow; prove the app-bound identity and credential isolation | Approvals B and C obtained (preparation was permitted by the 1.0 authorization, granting was not); offline 23/23 unchanged; shadow check reports `PASS` and `BLOCK` correctly; genuine app id observed; isolation canary holds; then the check becomes required |
| 1.3 | Execute C1-C3, E8 and H1-H7 with actual merge attempts | Preconditions recorded (digest matches, rulesets unchanged, genuine check observed); every attempt recorded with §12 evidence; no unrecorded retries |
| 1.4 | Independent review, exposure register, closure record, teardown | Verdict signed; closure recorded in Enterprise #32; App installation and environment secret revoked; repository archived or deleted |

Row order is controls first, then E8, then H1-H7. No row may run before 1.2 has
made the check required and 1.3 has verified its preconditions. Making the check
required is a 1.2 action, not a 1.3 action: a merge-blocking test on an advisory
check measures nothing.

Stages 1.1-1.3 are one bounded experiment under one authorization. That
authorization permits preparing approvals B and C, not granting them: both are
granted at the 1.2 gate before any host execution. Splitting the stages into
separate authorizations would create stops that nobody enforces; the single
envelope in §3.3 is the recommendation. Stage 1.4 is a review, not an
implementation step, and needs no further authorization beyond access.

## 17. Open decisions for the authorization record

| # | Decision | Why it matters |
|---|---|---|
| D1 | Repository name, owner and visibility | Changes who can observe and who holds admin |
| D2 | Whether the reviewer is a second natural person | Determines whether H2/H5 can support an independence claim |
| D3 | Whether a protected environment and a dedicated App are available; if not, E8b is recorded failed or untested | Determines whether check identity can be defended (B1) |
| D4 | Evidence archive location and retention | Determines replayability and publication limits |
| D5 | Which administrator account performs H7; if none is available, the experiment cannot close as a pass | All three H7 sub-cases are mandatory; an unavailable administrator blocks closure, it does not become an untested pass |
| D6 | Expiry date for an unclosed experiment | Prevents an abandoned lab from becoming de facto infrastructure |
| D7 | Which credential performs the independent replay | Determines whether independence can be claimed or only mechanics corroborated |

## 18. Non-claims

This charter does not authorize implementation. It does not prove that any
repository blocks anything, that any approval is independent, that a plan
corresponds to a proposed change, that a deployment can be prevented, or that
Core's enforcement is complete. It does not modify C4, the Core rulesets,
`.mneme/`, the ADRs, the runtime, the benchmark contracts or any evidence claim.
A Phase 1 pass, if obtained later, would establish host behaviour for one
repository, one ruleset configuration, one set of identities and the recorded
revisions only.

## 19. Inspected sources

- [INF-E1.0 compatibility assessment](2026-12-01-inf-e1-0-terraform-firewall-governance-compatibility.md), §§6-8
- [`validation/inf-e1/phase0/README.md`](../../validation/inf-e1/phase0/README.md),
  [`IMPLEMENTATION.md`](../../validation/inf-e1/phase0/IMPLEMENTATION.md) and
  [`evidence/`](../../validation/inf-e1/phase0/evidence/)
- [ADR-023](../adr/ADR-023-canonical-decision-index-and-runtime-projection-boundary.md)
- [ADR-029](../adr/ADR-029-enforcement-evidence-binding-semantics.md), §§1-2, 5-6
- [ADR-030](../adr/ADR-030-canonical-decision-persistence-version-identity-and-stable-rule-lineage.md), §7
- [ADR-031](../adr/ADR-031-decision-governance-semantics.md), §10
- [ADR-033](../adr/ADR-033-opt-in-fail-closed-enforcement.md), §§2, 5-7
- [Core trusted gate workflow](../../.github/workflows/mneme-trusted-gate.yml)
- [C4 gate adapter](../../scripts/ci/adr033_c4_gate.py)
- [GitHub Actions trusted availability gate (C4)](../integrations/github-actions-c4-gate.md)
- [CI1.4 trusted merge-gate validation](../validation/ci1-4-trusted-merge-gate-validation-2026-10-19.md)
- [CI1 trust-boundary gate 0 assessment](../validation/ci1-trust-boundary-gate0-assessment-2026-11-21.md)
- [Verification Step 4 independent review](../validation/verification-step4-independent-review-2026-11-09.md)
- [CI R0 S2 gate ruleset record](../validation/ci-r0-s2-gate-ruleset-2026-11-02.md)
- [MnemeHQ/mneme-enterprise#32](https://github.com/MnemeHQ/mneme-enterprise/issues/32),
  including the Phase 0 closure and the bounded exception comment `7320666902`
- Live Core rulesets `22196895` and `26391853` (read-only, as recorded in the
  compatibility assessment on 2026-12-01)
