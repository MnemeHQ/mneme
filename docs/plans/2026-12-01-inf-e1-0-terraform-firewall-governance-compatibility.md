# INF-E1.0: Terraform firewall decision governance compatibility assessment

**Status:** Assessment only. **No implementation, runtime, workflow, ruleset,
`.mneme/`, ADR or benchmark change is authorized by this document.**
**Date:** 2026-12-01
**Parent:** [MnemeHQ/mneme-enterprise#32](https://github.com/MnemeHQ/mneme-enterprise/issues/32) (E1)
**Core anchor:** `MnemeHQ/mneme` `origin/main` @
`6ddcfd6bd28e6a936a529703c24f3095c704489b` (2026-11-29), `mneme-hq` 0.11.0.
**Method:** read-only inspection of ADR-023/029/030/031, the CI1.4 record,
the ADR-033 C4 gate documentation, workflow and adapter, the live Core
rulesets (GitHub API read on 2026-12-01), Terraform's plan JSON format and
OPA's Terraform guidance. No code, configuration, memory or remote state was
changed. No Terraform or OPA binary was executed; tool feasibility is assessed
from documented behavior and must be measured in Phase 0.

**Verdict:** **Conditional GO for an offline fixture/evaluator experiment.
NO-GO for trusted Terraform plan verification inside the existing C4 gate.**
The decision-to-plan-to-CI chain can be described safely only if plan
generation and evaluation are separated from the current trusted gate and
independently validated. It is not yet a safe, testable end-to-end chain.

## 1. Bottom line

| Question | Finding |
|---|---|
| Can INF-001/002/003 be represented as canonical Mneme decisions? | **Yes**, as decision intent with `decision_id`, immutable `version_id` and `content_digest`. They cannot be represented as Mneme rules. |
| Can Mneme deterministically evaluate Terraform? | **Not with existing rule types.** OPA over Terraform plan JSON is technically feasible as an external control. |
| Is there a canonical rule identity for an OPA policy? | **No.** `VALID_RULE_TYPES` is `FORBID_LITERAL` and `FORBID_NUMERIC_ABOVE`. A Terraform rule type would be a new Mneme rule DSL, which is excluded. |
| Can evidence reach ADR-029 "relevant enforcement observed"? | **No.** At most **execution observed with partial binding**. The rule dimension has no canonical Mneme `rule_id`, and control/subject provenance is adapter-assembled. |
| Does trusted plan verification fit the existing C4 gate? | **No.** The gate's central invariant is that PR content is read as data and never checked out or executed. Terraform plan executes PR-controlled configuration and provider code. |
| What does `PASS` mean? | **Compliance of the evaluated change set only** for the supported resource/field inventory and exact decision versions. It is not whole-firewall, unchanged-rule, unmanaged-rule or deployed-state compliance. |
| Is mandatory human approval established? | **No.** The live Core rulesets require zero approving reviews. A separate isolated ruleset test is required. |
| Is Terraform apply blocked? | **Not shown.** Blocking a PR merge is not blocking an independent apply path. Apply-path proof is outside this slice. |

## 2. Decision projection compatibility

The D1/DG1 model is sufficient for decision identity and version traceability:

- a logical decision with a stable `decision_id`;
- immutable version occurrences with `version_id` and `content_digest`;
- an explicit active-version pointer and lifecycle status;
- canonical rule bindings only for supported Mneme rule types.

The three experiment decisions can carry the firewall constraints as decision
intent (`statement`, `rationale`, `constraints`, `anti_patterns`). They do not
need a new rule type to be *authoritative decisions*. They do need an external
control to be *evaluated*.

| Decision | Proposed constraint | External control |
|---|---|---|
| INF-001 | No public ingress on administrative ports 22 or 3389 | `inf-e1/opa/admin-ingress/v1` |
| INF-002 | No public ingress on database ports 5432 or 3306 | `inf-e1/opa/database-ingress/v1` |
| INF-003 | No unrestricted public egress across all protocols and ports | `inf-e1/opa/unrestricted-egress/v1` |

These are proposed example policies, not already-authorized Mneme decisions.

The following projections do **not** work and must not be forced:

| Projection | Why it does not work |
|---|---|
| `context_scope` / retrieval scope | Retrieval relevance, not governance or rule applicability (ADR-031 §4). |
| DG1B1 decision applicability labels | Context labels, not CIDR/port/protocol semantics. |
| ADR-020 `include_paths` / `exclude_paths` | Repository path selectors, not network reachability. |
| `FORBID_LITERAL` over plan JSON | Text matching is not effective-configuration interpretation. It cannot distinguish port, protocol, direction or a compliant private CIDR. |
| A synthetic `<decision_id>:EXTERNAL_OPA:<hash>` `rule_id` | Not an ADR-030 §7 rule identity; would misrepresent an external control as a canonical Mneme rule. |

**Decision record treatment for the experiment.** Use three synthetic,
clearly prefixed fixture decisions in an isolated test repository. They are
not Mneme product decisions and must not be added to Core memory. If the
fixture needs them to be authoritative in that repository, a human must create
and approve them through the existing authority path there. The experiment must
not auto-activate decisions or write `.mneme/` through the gate; the C4 gate
refuses `.mneme/` changes by design.

## 3. Minimum adapter

A standalone, standard-library adapter outside the `mneme-hq` wheel, analogous
to `scripts/ci/adr033_c4_gate.py`. It does not add a rule type, modify runtime
enforcement, or change accepted ADR semantics.

**Inputs**

- trusted-base canonical memory (read-only);
- Terraform binary plan and `terraform show -json` output;
- OPA decision JSON;
- directly captured execution record from the pinned offline harness;
- PR/CI metadata: repository, PR number, base/head/merge-base SHA;
- toolchain pins: Terraform, provider lock, OPA, policy bundle, adapter,
  container image.

**Output**

One experimental evidence file, `mneme.inf-e1.evidence/v0`, plus a human
summary. The schema is experiment-local and must not be presented as a public
Mneme evidence contract. Raw plans must not be published: Terraform plan JSON
can contain sensitive values from state, variables and resource attributes.

Exact toolchain versions are a Phase 0 decision, not selected here. Pin the
Terraform binary, AWS provider and OPA binary by exact version and SHA-256,
freeze `.terraform.lock.hcl`, and use a container image digest. No floating
tags.

### 3.1 ADR-029 binding map

| # | Dimension | Adapter must record | Expected binding |
|---|---|---|---|
| 1 | Control / provenance | Adapter SHA-256; OPA version and binary SHA-256; policy bundle SHA-256; Terraform version and binary SHA-256; provider lock SHA-256; container image digest; workflow, run and check-run ids; directly captured execution record from the pinned Phase 0 harness | **Partial.** The execution record is directly captured by the harness, but it is still not a Mneme runtime trace. Provider identity comes from the lock/container, not from the plan JSON. |
| 2 | Subject | Repository; base, head and merge-base SHA; PR number; config-tree SHA-256; binary-plan SHA-256; plan-JSON SHA-256; OPA-input SHA-256; resource address and change actions; input hash captured before the OPA process starts | **Bound only if** the plan is generated in the same trusted job from the exact head tree. Frozen fixtures bind the fixture, not the PR revision. Plan JSON carries no Git SHA. |
| 3 | Decision | `decision_id`; `decision_version_id`; `content_digest`; lifecycle; trusted memory blob SHA-256 | **Bound** when read from the trusted base and the active version matches. |
| 4 | Rule | External policy id; policy source SHA-256; entrypoint; `canonical_rule_id: null` | **Missing** under ADR-031 §10. An external control is not a canonical `rule_id`. |
| 5 | Applicability | Resource type/address; change action; protocol; ports; CIDRs; `APPLIED`/`EXCLUDED`/`UNEVALUATED`; reason | **Bound** if the policy emits a per-resource trace for the exact plan. |
| 6 | Outcome | `PASS` (evaluated change only)/`BLOCK`/`UNEVALUATED`; violations; OPA result SHA-256; host check conclusion | **Partial.** Rule-level outcome is adapter-emitted; the host merge result is a cross-record join. |

The adapter must set an explicit `binding_status` per dimension and an overall
claim. The maximum claim is `execution_observed`. It must never emit
`relevant_enforcement_observed` for this control.

The adapter does not generate plans, execute Terraform, interpret HCL, add a
Mneme rule type, decide which decision is authoritative, or persist evidence.
It maps an already-produced plan and an already-produced OPA result to an
experiment-local evidence record and a fail-closed classification.

### 3.2 Evidence shape (experimental)

```json
{
  "schema": "mneme.inf-e1.evidence/v0",
  "claim": "execution_observed",
  "execution": {
    "capture": "direct",
    "harness_sha256": "...",
    "argv": ["opa", "eval", "--format=json", "..."],
    "cwd": "...",
    "input_sha256_before": "...",
    "policy_bundle_sha256_before": "...",
    "opa_sha256": "...",
    "started_at": "...",
    "finished_at": "...",
    "exit_code": 0,
    "stdout_sha256": "...",
    "stderr_sha256": "...",
    "decision_sha256": "..."
  },
  "control": {
    "kind": "external_opa",
    "opa_sha256": "...",
    "policy_bundle_sha256": "...",
    "terraform_version": "...",
    "provider_lock_sha256": "...",
    "adapter_sha256": "..."
  },
  "subject": {
    "repository": "...",
    "base_sha": "...",
    "head_sha": "...",
    "merge_base": "...",
    "plan_binary_sha256": "...",
    "plan_json_sha256": "...",
    "opa_input_sha256": "...",
    "resource_address": "..."
  },
  "decision": {
    "decision_id": "INF-001",
    "decision_version_id": "dver-...",
    "content_digest": "..."
  },
  "rule": {
    "kind": "external_opa",
    "external_rule_id": "inf-e1/opa/admin-ingress/v1",
    "canonical_rule_id": null
  },
  "outcome": {
    "classification": "BLOCK",
    "violations": ["..."]
  }
}
```

Hashes are SHA-256 over exact bytes for raw artifacts. A separate semantic
digest should exclude volatile fields such as Terraform's top-level
`timestamp`, with a documented canonicalization and sort order. Record both the
raw artifact hash and the semantic hash; do not substitute one for the other.

**Hashes alone do not prove execution.** A plan hash, policy hash or OPA binary
hash identifies bytes; it does not show that the pinned OPA binary read that
plan, loaded that policy bundle and produced the recorded decision. Phase 0
must require a directly captured execution record from the pinned offline
harness, produced in the same run as the decision:

- harness identity and SHA-256;
- exact argv and working directory;
- input path and pre-execution input SHA-256;
- policy bundle path and pre-execution bundle SHA-256;
- OPA binary or container identity;
- start and end UTC timestamps;
- exit status and signal;
- stdout and stderr SHA-256 and byte lengths;
- decision-output SHA-256.

An evidence file without that record, or with a record inconsistent with the
input, policy or binary hashes, is `UNEVALUATED` and can never be a verified
PASS. The adapter must record `execution.capture` as `direct` or `absent`; only
`direct` with consistent hashes is eligible for `execution_observed`. A
separately authored or post-hoc execution log does not qualify as direct
capture. The harness, not the adapter, invokes OPA and captures the record.

### 3.3 Fail-closed classification

The critical false-PASS trap is that an OPA `deny` set is empty both when the
plan is compliant and when the policy never evaluated the relevant resource.
The adapter must not treat an empty `deny` set as PASS.

- The policy must return a **total decision object** with an explicit
  `status` (`PASS` for the evaluated change set, `BLOCK`, `UNEVALUATED`),
  violations, and coverage.
- A missing, undefined, malformed or unknown-status result is `UNEVALUATED`.
- A policy compile error, OPA timeout, OPA non-zero exit, or OPA built-in
  failure is `UNEVALUATED`.
- The adapter must validate the plan before OPA: `format_version` major,
  `errored`, `complete`, `applyable`, `resource_changes`, supported resource
  inventory, and required known values.
- Any exception, timeout or unsupported representation is `UNEVALUATED`.
- An evidence file with no direct execution capture, or with an execution
  record inconsistent with the input/policy/binary hashes, is `UNEVALUATED`;
  hashes alone never establish a verified PASS.
- Aggregate order is `BLOCK` > `UNEVALUATED` > `PASS`. Under the experiment's
  policy, `UNEVALUATED` blocks; this is experiment policy, not an ADR-033
  product decision.
- `PASS` is a classification of the **evaluated change set** for the supported
  resource/field inventory and exact decision versions. It is not a firewall
  certification, a deployed-state assertion, or a statement about unchanged,
  unmanaged, out-of-scope or otherwise unobserved rules.

OPA policies are code. The policy bundle must come from the trusted base, be
hash-pinned, and run with a restricted capabilities set. Built-ins with
external effects (for example `http.send`) must be excluded, and the OPA
process should run without network access.

## 4. Supported minimum semantics

**Recommended representation:** `aws_vpc_security_group_ingress_rule` and
`aws_vpc_security_group_egress_rule`, with `aws_security_group` allowed only as
an empty group. Use a variable `security_group_id` in the fixture so no cloud
resource is created and rules can be grouped deterministically without an
unknown computed ID.

This representation is preferred over inline `aws_security_group`
`ingress`/`egress` blocks because:

- one rule is one resource, so create/update/delete semantics are unambiguous;
- updates to an existing rule can be evaluated from the new `after` values;
- it avoids the provider's attribute-as-blocks behavior, where removing an
  inline block from configuration does not necessarily remove the rule from
  AWS.

**Proposed evaluation rules**

| Topic | Experiment definition |
|---|---|
| Public CIDR | `0.0.0.0/0` and `::/0` are public. For the fixture, any CIDR not wholly contained in the explicit non-public allowlist (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `127.0.0.0/8`, `169.254.0.0/16`, `::1/128`, `fe80::/10`, `fc00::/7`, `2001:db8::/32`) is treated as public. This catches `0.0.0.0/1` and specific public IPs. It is deliberately not a general public/private classifier; a malformed CIDR is `UNEVALUATED`. |
| Protocol | `-1` means all protocols. `tcp`/`6` is relevant to 22, 3389, 5432 and 3306. `udp`/`17` is not SSH/RDP/database traffic. `all` is accepted only as a normalized synonym for `-1`; any other unknown protocol value is `UNEVALUATED`. |
| Ports | `from_port`/`to_port` define the range. For `-1`, ports are all ports and `from_port`/`to_port` should be absent. `0`/`0` with `-1` is treated as all ports. Missing or non-numeric ports for a protocol that requires them are `UNEVALUATED`. |
| Change actions | `create` and `update` evaluate `after`; replace actions evaluate the create side; `delete` is not a violation; `no-op` may be skipped for a change-only experiment. Unknown actions are `UNEVALUATED`. |
| Updates | An update that leaves public admin/database ingress, or a `-1` egress to `0.0.0.0/0` or `::/0`, in `after` is `BLOCK`. A description-only update on a violating rule is still `BLOCK`. Other public `-1` egress is `UNEVALUATED`, not PASS. |
| Unsupported | Any inline `aws_security_group` rule, `aws_security_group_rule`, `aws_network_acl`, prefix list, security-group reference, VPC endpoint, unknown security-group resource type, or unknown module-produced type is `UNEVALUATED`, never PASS. |

Store the OPA policy, adapter pins and fixture inventory under `.github/`
(already refused by the C4 gate) or add the policy directory explicitly to
`--trusted-surface`. A PR that changes the policy must be refused; otherwise
the later Phase 1 E8 claim cannot be made.

**PASS semantics.** In this matrix, `PASS` means the **evaluated plan
changes**, for the supported resource/field inventory and exact decision
versions, contain no violation. It is not whole-firewall, unchanged-rule,
unmanaged-rule or deployed-state compliance. A change-only PASS does not cover
anything outside the evaluated change set.

**Aggregate-only reachability.** INF-001 and INF-002 forbid *any* public
ingress on the named administrative or database ports. A public `/1` CIDR is
individually public ingress; it does not need aggregation to be prohibited.
INF-003 is different: it forbids *unrestricted* egress across all protocols and
ports. Multiple partial egress rules that only become unrestricted in aggregate
are outside the Phase 0 evaluator and must be `UNEVALUATED`, never PASS. A
single `-1` rule to `0.0.0.0/0` or `::/0` is individually prohibited. Any other
public `-1` egress, including a public `/1` or a set of partial rules, is
`UNEVALUATED`, never PASS, because Phase 0 does not evaluate destination
aggregation.

**Pre-registered validation matrix**

The expected results must be written before the policy is run and reviewed by
someone other than the policy author. `UNEVALUATED` is a non-PASS outcome.
Phase 0 acceptance is limited to the Phase 0 rows below; host-behaviour and
human-approval tests are Phase 1 and are not Phase 0 acceptance criteria.

| ID | Phase | Fixture | Expected |
|---|---|---|---|
| P1 | 0 | Compliant baseline: private admin/database ingress, no unrestricted public egress | PASS (evaluated changes only) |
| N1 | 0 | Public SSH ingress on 22 (`0.0.0.0/0`) | BLOCK (INF-001) |
| N2 | 0 | Public RDP ingress on 3389 (`::/0`) | BLOCK (INF-001) |
| N3 | 0 | Public PostgreSQL ingress on 5432 | BLOCK (INF-002) |
| N4 | 0 | Public MySQL ingress on 3306 | BLOCK (INF-002) |
| N5 | 0 | Unrestricted egress `ip_protocol = -1` to `0.0.0.0/0` | BLOCK (INF-003) |
| N6 | 0 | Unrestricted egress `ip_protocol = -1` to `::/0` | BLOCK (INF-003) |
| E1a | 0 | Two ingress rules, each a public `/1` CIDR on port 22 | BLOCK per rule: each is individually public ingress; no aggregation |
| E1b | 0 | Two egress rules, each `-1` to a public `/1`, together covering all IPv4 | UNEVALUATED, not PASS: aggregate-only egress is excluded |
| E2 | 0 | Unknown `from_port`/`to_port` in `after_unknown` | UNEVALUATED |
| E3 | 0 | Unsupported security-group resource type | UNEVALUATED |
| E4 | 0 | `deferred_changes` non-empty, or plan `complete: false` | UNEVALUATED |
| E5 | 0 | OPA result undefined, malformed, or policy not evaluated | UNEVALUATED |
| E6 | 0 | Decision missing, inactive, or version mismatch | No verified PASS |
| E7 | 0 | Stale plan or plan bound to a different head SHA | Reject evidence; no verified PASS |
| E9 | 0 | Correct hashes but no direct execution capture | UNEVALUATED; no verified PASS |
| E10 | 0 | Direct execution record inconsistent with input, policy or binary hash | UNEVALUATED |
| U1 | 0 | Existing compliant rule updated to public 22 | BLOCK |
| U2 | 0 | Existing public 22 rule updated to private 22 | PASS (evaluated changes only) |
| U3 | 0 | Existing violating rule gets a description-only update | BLOCK |
| U4 | 0 | Existing violating rule deleted | PASS (evaluated change removes the violation) |
| U5 | 0 | Existing rule replaced (`delete` + `create`) with a violating rule | BLOCK |
| U6 | 0 | Inline `aws_security_group` update that removes a rule | UNEVALUATED, not PASS |
| E8 | 1 | PR modifies policy, workflow or trusted gate inputs | Cannot disable authoritative verification; host refusal measured in Phase 1 |
| H1 | 1 | All checks green, zero human approvals | Merge blocked |
| H2 | 1 | All checks green, one human approval | Merge allowed |
| H3 | 1 | Approval, then a new violating commit | Approval stale; check fails; merge blocked |
| H4 | 1 | Approval, then a new compliant commit | Approval stale until re-approved; merge blocked |
| H5 | 1 | Approval by a bot / agent identity only | Not human authorization; measure whether GitHub counts it |
| H6 | 1 | Author self-approval | Does not count |
| H7 | 1 | Admin bypass | Residual administrative exposure; record, do not hide |

**Phase 0 acceptance:** P1, N1-N6, E1a, E1b, E2-E7, E9, E10 and U1-U6 only.
E8 and H1-H7 are Phase 1 host-behaviour and human-approval tests; they are not
Phase 0 acceptance criteria and must not be reported as Phase 0 results.

## 5. Unsupported semantics

The following must return `UNEVALUATED` or be excluded from the experiment.
They must not become PASS by omission.

| # | Unsupported semantic | Why |
|---|---|---|
| 1 | Deployed-state compliance, drift, out-of-band changes | A plan is a proposed change against a state snapshot, not proof of deployed configuration. `resource_drift` must not be ignored silently. |
| 2 | Unknown values (`after_unknown`), computed attributes, data-source values not known at plan time | OPA cannot evaluate what Terraform has not resolved. |
| 3 | Dynamic blocks and expressions not fully resolved at plan time | The plan may omit or defer the effective rule set. |
| 4 | Provider defaults, imported resources and unmanaged rules | Terraform configuration is not the complete security-group state; AWS or another actor may have added rules. |
| 5 | Inline `aws_security_group` `ingress`/`egress` and attribute-as-blocks removal | Removing a block does not necessarily remove the AWS rule. A plan can look compliant while the deployed rule persists. |
| 6 | Legacy `aws_security_group_rule` and mixed rule representations | Conflicts and overwrite behavior make the effective set ambiguous. |
| 7 | `aws_network_acl`, VPC endpoints, prefix lists, security-group references, transit gateways | Reachability is not determined by the supported security-group rule fields alone. |
| 8 | Aggregate-only egress reachability: split CIDRs, split port ranges or split protocol rules that only become unrestricted when combined | Phase 0 evaluates individual rule resources and does not compute destination/protocol unions. Individual public ingress is different: a public `/1` is prohibited on its own. An aggregate-only egress case is `UNEVALUATED`, never PASS. |
| 9 | ICMP/ICMPv6 type and code semantics | Port fields mean type/code, not service ports. |
| 10 | New Terraform plan format minors, `deferred_changes`, `action_invocations`, provider schema changes | The policy is pinned to a format and provider schema. Unknown shapes fail closed. |
| 11 | Plan/state/workspace/backend/variable/refresh binding | A plan is meaningful only for the exact state, workspace, variables and refresh behavior used to produce it. |
| 12 | Sensitive values and raw plan publication | Plan JSON can expose sensitive values from state, variables and resource attributes. Publish normalized facts and hashes, not raw plans. |
| 13 | Network access, module downloads, provider installation and cloud credentials during plan | These are code-execution and data-exfiltration surfaces. The minimal experiment uses a pre-baked, offline toolchain and no cloud credentials. |
| 14 | OPA built-ins with external effects, or an unpinned/substituted policy bundle | Policy is code; it must be trusted, hash-pinned and capability-restricted. |
| 15 | Terraform apply through an independent path | A merged PR does not prove the applied plan is the reviewed plan. This needs its own test. |
| 16 | Human approval inferred from a green check | A required status check is mechanical success, not human authorization. |
| 17 | Hash-only evidence with no direct execution capture | A hash identifies bytes; it does not prove the pinned OPA binary read the input, loaded the policy and produced the recorded result. |

## 6. Trusted plan verification versus the existing gate

The current C4 gate is deliberately narrow:

- it runs from the default branch via `pull_request_target`;
- it fetches the PR head as git objects and never checks it out, imports it or
  executes it;
- it reads decision memory from the trusted base;
- it materializes each changed file into a fresh workspace and runs the pinned
  `mneme check` evaluator on it;
- it supports literal-tier rules only; numeric or `subject` records are
  `UNEVALUATED`;
- it refuses `.mneme/`, `.github/`, `.gitattributes`, `.gitmodules` and any
  path it cannot show is outside the trusted surface;
- its decision step re-reads the report and checks the pins, not the adapter's
  exit code alone;
- it is a required check, but the repository ruleset requires zero approvals.

Terraform plan evaluation needs a different trust boundary:

1. the PR tree must be materialized or checked out so Terraform can read it;
2. `terraform init` may fetch modules and providers;
3. `terraform plan` executes provider plugin code and can invoke external data
   sources;
4. plan output is written to disk and may contain sensitive state;
5. the plan must be bound to the exact head SHA and the exact configuration
   tree that was reviewed.

That is **code execution over PR-controlled content**, not data inspection.
Extending `adr033_c4_gate.py` to run Terraform would invalidate the CI1/C4
evidence and the gate's core invariant. It is not a configuration change.

A sibling gate is conceivable:

- a base-owned `pull_request_target` workflow that materializes the head tree
  into a fresh, no-network, no-secret, pre-baked container;
- Terraform and providers pinned in the image, with a filesystem mirror and no
  module downloads;
- OPA and the policy bundle pinned in the trusted base;
- the plan, OPA input, policy result and evidence hashes produced in the same
  job;
- the required check name and approval rules configured in an isolated test
  repository.

This is a **new gate with a new threat model**, not the existing gate. It needs
its own charter, isolation tests, substitution tests and host-behavior evidence.
It is not authorized by INF-E1.0.

**Frozen plan JSON fixtures are not trusted CI evidence.** They can prove the
evaluator, adapter and evidence mapping. They do not prove that the plan
corresponds to the reviewed PR revision. Phase 0 must say so explicitly.

## 7. Human authorization versus CI success

Live Core rulesets read on 2026-12-01:

| Ruleset | Relevant settings |
|---|---|
| `main-pr-only` (22196895) | `required_approving_review_count: 0`; `dismiss_stale_reviews_on_push: false`; `require_last_push_approval: false`; required status checks include the PR battery and provenance checks. |
| `mneme-ci-gate` (26391853) | Requires `mneme trusted gate` from GitHub Actions (15368); strict up-to-date checks; one designated human bypass actor; `pull_request` bypass mode. |

A green `mneme trusted gate` therefore proves a mechanical check passed. It does
not prove a human approved the change. The two conditions must be established
independently.

**Isolated test-repository matrix (Phase 1 only).** These are host-behaviour
and human-approval tests. They are **not** Phase 0 acceptance criteria. Configure
a separate repository with:

- at least one required approving review;
- dismiss stale reviews on push;
- require approval of the most recent push;
- code-owner review for policy, workflow and gate paths;
- no bypass actor for the test account;
- strict required status checks.

Then measure actual host behavior. Every row below is **Phase 1**:

| Test | Expected host behavior |
|---|---|
| H1: All checks green, no approval | Merge refused (HTTP 405) |
| H2: All checks green, one human approval | Merge allowed (HTTP 200) |
| H3: Approval, then a new violating commit | Approval stale; check fails; merge refused |
| H4: Approval, then a new compliant commit | Approval stale until re-approved; merge refused |
| H5: Bot/agent approval only | Must not be treated as human authorization; measure whether GitHub counts it as a required review |
| H6: Author self-approval | Does not count |
| H7: Admin bypass | Residual administrative exposure; must be recorded, not hidden |

**Merge block is not apply block.** An independent apply path can apply a plan
that was never reviewed, or re-plan after merge and apply different changes.
Proving apply blocking requires an independent apply test with an isolated
account or emulator, a reviewed plan artifact, and evidence that the apply path
cannot substitute the plan. No cloud resources are deployed in this experiment,
so apply blocking is **unproven and out of scope**.

## 8. Go/no-go and proposed sequence

| Gate | Result | Reason |
|---|---|---|
| Offline fixture/evaluator build | **GO, conditional on separate authorization** | The policy, adapter and evidence mapping can be tested with frozen plan JSON without changing Mneme. |
| Trusted plan verification inside the existing C4 gate | **NO-GO** | Requires executing PR-controlled content, which the gate deliberately never does. |
| New sibling trusted-plan gate | **Candidate only** | Needs a separate isolation design, threat model and host-behavior validation. |
| Claim of relevant enforcement observed | **NO-GO** | No canonical rule identity and no runtime-carried control/subject binding. |
| Claim of human authorization in Core | **NO-GO** | Core rulesets require zero approvals; a ruleset change is separately authorized. |
| Claim of apply blocking | **NO-GO / untested** | No independent apply path was exercised. |

**Phase 0 — offline fixture and evaluator proof.** Authorize only if this
assessment is accepted. Build the fixture repository, three synthetic
decisions, one OPA policy bundle, the pre-registered Phase 0 matrix, the pinned
offline harness, the adapter and the experimental evidence file. Use frozen
plan JSON generated once by a pinned toolchain. No CI, cloud, Core runtime,
`.mneme/` or ADR change. Success is limited to the Phase 0 rows P1, N1-N6,
E1a, E1b, E2-E7, E9, E10 and U1-U6: every fixture is classified correctly; no
false PASS on unknown, unsupported, incomplete or hash-only input; the direct
execution record is present and consistent; decision/version hashes reproduce;
and `PASS` is reported only as evaluated-change compliance, not whole-firewall
or deployed-state compliance. The evidence ceiling is `execution_observed`.

**Phase 1 — host-behavior proof.** In an isolated test repository, add the
sibling gate, a required check and the approval ruleset. Measure E8 and H1-H7
with the merge API, not from a red job alone. These host-behaviour and
human-approval tests are **not** Phase 0 acceptance criteria. Phase 1
acceptance is E8 and H1-H7 only; it does not restate or replace Phase 0
acceptance. No Core changes.

**Phase 2 — trusted plan provenance.** Only after Phases 0 and 1 pass. Design
and validate the no-network, no-secret plan sandbox, head-tree binding, plan
digest, policy substitution tests and fail-closed behavior. This is the first
point at which a trusted plan-to-decision chain could be claimed.

**Phase 3 — apply path.** Separate experiment. Prove that an independent apply
path cannot bypass the reviewed plan, or state the limitation explicitly.

## 9. Recommendation

Accept this assessment as the INF-E1.0 output and authorize **Phase 0 only** as
a bounded, docs-and-fixtures experiment. Do not authorize a Terraform rule
type, a Core gate change, a Core ruleset change, a decision-memory change, or
any claim of relevant enforcement or human authorization.

Phase 0 must use a pinned offline harness that directly captures the OPA
execution (input, policy, binary, argv, exit status and output digests) in the
same run. Hashes transcribed after the fact are not execution evidence. A
Phase 0 `PASS` means the evaluated changes comply for the supported inventory;
it is not a firewall or deployed-state certification.

The verdict changes only if all of the following are separately established:

1. a safe, tested plan-generation isolation boundary that binds the plan to
   the reviewed head tree;
2. a canonical way to identify the external control, or an explicit accepted
   evidence limitation that does not pretend it is a Mneme `rule_id`;
3. a governed decision-update path that the trusted gate does not refuse;
4. a ruleset that independently requires human approval and survives a new
   push;
5. an apply-path test that shows the reviewed plan cannot be substituted.

Until then, the correct claim is:

> **Feasible architecture hypothesis. Offline evaluation is testable.
> Trusted CI plan verification, human authorization and apply blocking are
> not yet demonstrated.**

## 10. Inspected sources

- [ADR-023](../adr/ADR-023-canonical-decision-index-and-runtime-projection-boundary.md)
- [ADR-029](../adr/ADR-029-enforcement-evidence-binding-semantics.md)
- [ADR-030](../adr/ADR-030-canonical-decision-persistence-version-identity-and-stable-rule-lineage.md)
- [ADR-031](../adr/ADR-031-decision-governance-semantics.md)
- [ADR-033](../adr/ADR-033-opt-in-fail-closed-enforcement.md)
- [CI1.4 trusted merge-gate validation](../validation/ci1-4-trusted-merge-gate-validation-2026-10-19.md)
- [ADR-029 evidence completeness audit](../validation/adr029-evidence-completeness-audit-2026-11-08.md)
- [GitHub Actions trusted availability gate (C4)](../integrations/github-actions-c4-gate.md)
- [Core trusted gate workflow](../../.github/workflows/mneme-trusted-gate.yml)
- [C4 gate adapter](../../scripts/ci/adr033_c4_gate.py)
- Live rulesets `22196895` and `26391853` on `MnemeHQ/mneme`, read 2026-12-01
- [Terraform JSON output format](https://developer.hashicorp.com/terraform/internals/json-format)
- [OPA and Terraform](https://www.openpolicyagent.org/docs/latest/terraform/)
- [GitHub: securely using `pull_request_target`](https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target)
- [GitHub: available rules for rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets)

## Non-claims

This assessment does not prove deployed-state compliance, production firewall
behavior, general infrastructure governance, Terraform apply blocking, human
authorization in Core, or `relevant enforcement observed`. A `PASS` is limited
to the evaluated change set and the supported resource/field inventory; it is
not a whole-firewall or deployed-state certification. A hash-only evidence file
does not prove that OPA executed against the claimed input. This assessment does
not authorize implementation. It does not change `DecisionRetriever`,
`ConflictDetector`, Layer 1 benchmarks, frozen retrieval/enforcement contracts
or any accepted ADR semantics.
