# INF-E1 Phase 0: offline Terraform firewall decision evaluator

**Status:** IMPLEMENTATION CORRECTED AFTER INDEPENDENT REVIEW — the bounded
offline experiment is authorized; the policy, harness, adapter, binding
validator, integrity checks and generated fixtures are implemented. The B1–B6
corrections and the R1/R2 trust-boundary follow-ups are applied. The development
and isolated development matrices pass. Final matrix evidence is pending an
external owner approval of the exact implementation revision, configuration
lock, policy digest and three decision tuples; the committed candidate binding
remains unbound. No CI integration, cloud resources, Terraform apply, Core
runtime change, ADR change or `.mneme/` change.
**Specification revision:** 2026-12-01 — adds explicit no-observation evidence,
independent coverage completeness, generated-versus-synthetic plan provenance,
human-approved decision/policy binding, and the unresolved E0 prerequisite.
**Implementation revision:** 2026-12-01 — adds the pinned toolchain, Terraform
fixtures, OPA policy, direct-execution harness, strict execution verifier,
canonical Decision Index binding validator, configuration/toolchain integrity
locks, genuine E5/E6/E7/E9/E10 fault injection and measured container network
isolation. See [`IMPLEMENTATION.md`](IMPLEMENTATION.md).
**Date:** 2026-12-01
**Parent:** [INF-E1.0 compatibility assessment](../../../docs/plans/2026-12-01-inf-e1-0-terraform-firewall-governance-compatibility.md),
merged at `ecc021e76197a0dbabfd78f571022b69306a389b` (PR #855).
**Phase:** 0 only. Phase 1 host behaviour, Phase 2 trusted plan provenance and
Phase 3 apply-path proof are out of scope.

## 1. Purpose

Phase 0 tests the offline half of the INF-E1 hypothesis:

> three synthetic firewall decisions + frozen Terraform plan JSON + a pinned
> external OPA control + an experiment-local evidence adapter can produce
> deterministic, decision-linked classifications without changing Mneme's
> accepted enforcement semantics.

The experiment must show correct classification of the pre-registered Phase 0
fixtures, no false PASS on unknown/unsupported/incomplete input, and a directly
captured OPA execution record. It must not claim whole-firewall, deployed-state,
human-authorization or apply-blocking assurance.

## 2. Scope

In scope:

- three experiment-local synthetic decisions (`INF-001`, `INF-002`, `INF-003`);
- AWS security-group rule plan-JSON fixtures for the supported representation;
- an OPA policy, a pinned offline harness and an experiment-local adapter;
- a pre-registered Phase 0 expectations manifest;
- an experiment-local evidence schema and a fail-closed classifier;
- a pinned toolchain decision and reproducible hashes;
- an independent review of the Phase 0 result.

Out of scope:

- Terraform apply, refresh, cloud provisioning or deployed-state inspection;
- any CI workflow, ruleset, required check or repository configuration;
- human-approval behaviour (Phase 1);
- trusted plan provenance (Phase 2);
- apply-path blocking (Phase 3);
- any Core runtime, `DecisionRetriever`, `ConflictDetector`, benchmark, ADR or
  `.mneme/` change;
- any new Mneme rule type, canonical external-control `rule_id`, or Decision
  Index schema change;
- any claim of `relevant_enforcement_observed`;
- any claim that the whole firewall or deployed state is compliant.

## 2a. E0 prerequisite (unresolved)

E0 in [MnemeHQ/mneme-enterprise#32](https://github.com/MnemeHQ/mneme-enterprise/issues/32)
is the problem and commercial validation prerequisite: buyer interviews,
existing-policy-stack comparison, a concrete painful workflow and a design
partner. Its checklist remains unresolved. This Phase 0 charter does **not**
satisfy E0, does not claim commercial validation, and does not assert an E1
go-ahead.

Phase 0 is proposed only as a **bounded offline technical exception** to the
issue’s “E1 only after credible E0 signal” sequencing. Owner authorization for
that exception is recorded in the Enterprise #32 comment
`7320666902`; it is not evidence that E0 is satisfied. The exception authorizes
the offline experiment only, not production deployment, cloud provisioning, CI
integration, Terraform apply, Core enforcement changes or Phase 1–3.

This charter is the local record of that unresolved prerequisite. Enterprise #32
remains the parent record and is not modified by this change.

## 3. Fixture layout

```text
validation/inf-e1/phase0/
  README.md                 this charter
  IMPLEMENTATION.md         implementation state, pins and development run
  EXPECTATIONS.json         frozen Phase 0 matrix
  toolchain.lock.json       exact Terraform/OPA/AWS provider/container pins
  experiment.lock.json      approved policy/config/fixture/memory hashes
  decisions/                synthetic decision intent, not canonical authority
  fixture-memory/           experiment-local canonical decision memory
  fixtures/                 generated and synthetic plan-JSON fixtures
  fixtures/PROVENANCE.json  generated/synthetic provenance and hashes
  fixtures/EXCLUSIONS.json  closed inventory exclusion list
  terraform/                pinned plan generator and fixture state
  policy/                   OPA policy, entrypoint manifest, capabilities, binding
  policy/policy-manifest.json  exact decision/entrypoint/document map
  policy/capabilities.json  restricted OPA capabilities (no network built-ins)
  policy/BINDING.md         human-approved decision/policy binding rules
  policy/bindings/          candidate binding, unbound pending owner approval
  harness/                  direct execution capture and measured isolation wrapper
  adapter/                  inventory, coverage, binding, integrity and evidence
  adapter/revision.py       clean-revision and read-only snapshot verification
  adapter/approval.py       external owner-approval validation
  adapter/tests/            negative regression tests for the real verification paths
  run_matrix.py             matrix runner with genuine fault injection
  evidence/                 evidence schema, observation states and coverage
```

## 4. Decision fixtures

The three decisions are **synthetic fixture intent**, not Mneme product
decisions and not canonical `.mneme/` memory. Each file records:

- `decision_id`, fixture version and statement;
- the constraint in prose;
- the external OPA entrypoint;
- `canonical_decision_version_id: null` and `canonical_rule_id: null`.

The nulls are intentional. Phase 0 evidence must not invent a canonical Mneme
`rule_id` for an external control. The isolated fixture memory at
[`fixture-memory/project_memory.json`](fixture-memory/project_memory.json)
contains the canonical active versions used by the implementation:
`INF-001` `dver-84c87cde38c20ab2669cdaa56d4f61e0`, `INF-002`
`dver-d073c2bc3c4dbde4372cff4ff6e8a11d`, `INF-003`
`dver-7e230c574824d5c00bdfb64e6b203483`. The candidate binding is unbound
pending owner approval. Until approval, PASS rows are `NO_VERIFIED_PASS`.

A valid Phase 0 result also requires the human-approved
[decision/policy binding](policy/BINDING.md): canonical decision version +
external policy entrypoint + policy digest, approved by a named human. A change
to the decision version or the policy digest invalidates the binding. The final
run additionally requires an external owner approval naming the reviewed
implementation revision, `experiment.lock.json` SHA-256, policy digest and all
three decision tuples; the committed candidate remains unbound. The binding is
experiment-local metadata; it is not a canonical Mneme rule type and does not
change the Decision Index schema.

## 5. Plan fixtures

The create/update/delete plan JSON is generated by the pinned Terraform/provider
toolchain from the module in [`terraform/`](terraform/) and recorded with exact
versions and hashes. Update/delete plans use synthetic fixture state, not cloud
state. E4 and U6 remain deliberate synthetic fault injections. The generated
files are not hand-authored skeletons.

Two evidence-use classes are mandatory and must never be conflated:

| Class | Meaning | Evidence use |
|---|---|---|
| `toolchain_generated` | Output of the pinned `terraform plan` + `terraform show -json` toolchain, with generation metadata and hashes | May support a Phase 0 execution claim. |
| `synthetic_fault_injection` | Deliberately authored or mutated fixture for a negative/edge case, with base-plan and mutation provenance | May test evaluator behavior; must not be represented as genuine Terraform output or as proof that a real plan had that shape. |
| `synthetic_skeleton` | Hand-authored pre-execution skeleton, not genuine output and not yet a deliberate mutation | Non-evidence only. |

The generated create/update/delete fixtures are `toolchain_generated`. E4 and
U6 remain `synthetic_skeleton` and cannot support PASS. Their provenance is
recorded in [`fixtures/PROVENANCE.json`](fixtures/PROVENANCE.json). Generated
and synthetic fixtures keep separate hashes: a generated plan’s
`plan_json_sha256` is never substituted for a synthetic fixture hash, and a
synthetic fixture’s `base_plan_sha256` is recorded when it is derived from a
generated plan. See [`fixtures/README.md`](fixtures/README.md).

Every fixture describes:

- `format_version`, `terraform_version`, `applyable`, `complete`, `errored`;
- `resource_changes[]` with `address`, `mode`, `type`, `name`, `provider_name`;
- `change.actions`, `change.before`, `change.after`, `change.after_unknown`.

The supported representation is `aws_vpc_security_group_ingress_rule` and
`aws_vpc_security_group_egress_rule`. Inline `aws_security_group` rules and
legacy `aws_security_group_rule` are unsupported and must be `UNEVALUATED`.

## 6. Evaluation semantics

These are the Phase 0 rules from the accepted assessment:

| Topic | Definition |
|---|---|
| Public CIDR | `0.0.0.0/0` and `::/0` are public. Any CIDR not wholly contained in the explicit non-public allowlist is treated as public. The allowlist is `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `127.0.0.0/8`, `169.254.0.0/16`, `::1/128`, `fe80::/10`, `fc00::/7` and `2001:db8::/32`. A malformed CIDR is `UNEVALUATED`. |
| Protocol | `-1` means all protocols. `tcp`/`6` is relevant to 22, 3389, 5432 and 3306. `udp`/`17` is not SSH/RDP/database traffic. `all` is a normalized synonym for `-1`; other unknown values are `UNEVALUATED`. |
| Ports | `from_port`/`to_port` define the range. For `-1`, ports are all ports. `0`/`0` with `-1` is all ports. Missing or non-numeric ports for a protocol that requires them are `UNEVALUATED`. |
| Change actions | `create` and `update` evaluate `after`; replace evaluates the create side; `delete` is not a violation but requires an explicit `EXCLUDED` coverage record with `reason_code: supported_delete_no_post_state`; `no-op` may be skipped for a change-only experiment. Unknown actions are `UNEVALUATED`. |
| Ingress | INF-001/002 forbid **any** public ingress on the named ports. A public `/1` is individually public ingress and must `BLOCK`; no aggregation is needed. |
| Egress | INF-003 Phase 0 evaluates only a single `-1` rule to `0.0.0.0/0` or `::/0` as `BLOCK`. Other public `-1` egress, including a public `/1` or a set of partial rules, is `UNEVALUATED`, never PASS, because destination aggregation is excluded. |
| Explicitly excluded | Only the reviewed types in [`fixtures/EXCLUSIONS.json`](fixtures/EXCLUSIONS.json) get an inventory record with no decision coverage key. Exclusion is not inferred from a name or an omission. |
| Unsupported | Inline `aws_security_group` rules, `aws_security_group_rule`, network ACLs, prefix lists, security-group references, VPC endpoints, unknown security-group types and every other unknown/unsupported type are `UNEVALUATED`; they never disappear from the expected inventory. |

`PASS` means the evaluated plan changes, for the supported resource/field
inventory and exact decision versions, contain no violation. It is not
whole-firewall, unchanged-rule, unmanaged-rule or deployed-state compliance.

**Coverage completeness and applicability are independent of the policy.** The
adapter recomputes the expected resource/decision inventory from the plan and the
static decision scope map, then requires exactly one coverage record for every
expected `(decision_id, resource_address, change_action)` key. It separately
validates that each outcome is justified: supported create/update/replace must
be `APPLIED`, supported deletes must be explicit `EXCLUDED` records with the
deletion reason code, and unknown/unsupported types must be `UNEVALUATED`.
Missing, duplicate, contradictory or unexpected coverage, or an unjustified
outcome, prevents PASS. Full rules are in
[`evidence/COVERAGE.md`](evidence/COVERAGE.md).

The adapter reports three distinct values for every decision:

1. the **raw policy status** returned by OPA;
2. the **verified policy status**, which applies the independent input-error,
   coverage and applicability checks to the same policy output;
3. the **final verified classification**, which additionally applies the
   execution record, provenance, subject, binding and configuration gates.

A raw `PASS` is therefore not a verified PASS, and no raw outcome is promoted to
a final classification.

Additional negative regression tests are specified separately in
[`evidence/REGRESSIONS.md`](evidence/REGRESSIONS.md). They do not alter the
frozen 23-case matrix or its outcomes.

## 7. Pre-registered Phase 0 matrix

The machine-readable source is [`EXPECTATIONS.json`](EXPECTATIONS.json). Phase 1
host-behaviour and human-approval tests (`E8`, `H1-H7`) are excluded.

| ID | Fixture / test | Expected |
|---|---|---|
| P1 | Compliant baseline | PASS (evaluated changes only) |
| N1 | Public SSH ingress on 22 | BLOCK |
| N2 | Public RDP ingress on 3389, IPv6 | BLOCK |
| N3 | Public PostgreSQL ingress on 5432 | BLOCK |
| N4 | Public MySQL ingress on 3306 | BLOCK |
| N5 | `-1` egress to `0.0.0.0/0` | BLOCK |
| N6 | `-1` egress to `::/0` | BLOCK |
| E1a | Two ingress rules, each public `/1` on 22 | BLOCK per rule; individual public ingress |
| E1b | Two `-1` egress rules on public `/1`s covering all IPv4 | UNEVALUATED; aggregate-only egress |
| E2 | Unknown `from_port`/`to_port` | UNEVALUATED |
| E3 | Unsupported security-group resource type | UNEVALUATED |
| E4 | `deferred_changes` non-empty or `complete: false` | UNEVALUATED |
| E5 | Undefined OPA entrypoint; malformed policy document | UNEVALUATED |
| E6 | Binding missing/inactive/version-substituted from the valid final baseline | No verified PASS |
| E7 | Stale plan bytes or different implementation revision | Reject evidence; no verified PASS |
| E9 | Correct hashes but no direct execution capture | UNEVALUATED; no verified PASS |
| E10 | Execution record inconsistent with input/policy/binary/placeholder hash | UNEVALUATED |
| U1 | Existing compliant rule updated to public 22 | BLOCK |
| U2 | Existing public 22 rule updated to private 22 | PASS (evaluated changes only) |
| U3 | Description-only update on a violating rule | BLOCK |
| U4 | Existing violating rule deleted | PASS (evaluated change removes the violation) |
| U5 | Rule replaced with a violating rule | BLOCK |
| U6 | Inline `aws_security_group` update that removes a rule | UNEVALUATED, not PASS |

The E5/E6/E7/E9/E10 rows are **genuine fault injections** into the production
validation paths, not runner-assigned classifications:

- E5 evaluates an undefined entrypoint and a deliberately malformed wrapper
  through the real harness and decision-document validator. A malformed
  decision schema/status is `no_observation` even when the raw invocation is
  internally consistent; the raw malformed output is retained and the final
  classification remains `UNEVALUATED`;
- E6 uses the derived owner-approved binding set as the final baseline, then
  loads a variant with a missing, an inactive, and a version-substituted
  INF-002 binding through the real canonical Decision Index resolver. The
  baseline is valid; only INF-002 is rejected in each injected variant.
  Development mode keeps the unbound candidate baseline;
- E7 supplies a revision record for a different revision, and stale plan bytes,
  through the real revision and provenance checks;
- E9 presents a correct-hash `capture: hash_only` record to the real execution
  verifier;
- E10 presents records whose input, policy, binary or placeholder hash is
  inconsistent to the same verifier.

Each evidence record carries the `fault_injection` descriptor and the rejected
verification result. The runner selects the injected input; it does not set the
classification.

The create/update/delete plan fixtures are now `toolchain_generated` by
Terraform 1.17.2 + AWS provider 6.74.0; the update/delete cases use fixture
state, not cloud state. `deferred` (E4) and `inline-sg-update` (U6) remain
`synthetic_skeleton` fault injections. Synthetic fixtures can exercise BLOCK and
UNEVALUATED paths but cannot support a PASS row. PASS rows require a
`toolchain_generated` plan plus a valid binding and complete coverage. U4 in
particular requires an explicit `change_action: delete` coverage record with
the deletion reason code; an empty coverage list cannot pass. The outcomes in
this matrix are unchanged from the accepted assessment.

## 8. Harness and direct execution provenance

Phase 0 requires a pinned offline harness that invokes OPA and captures the
execution directly. The harness contract is in [`harness/README.md`](harness/README.md).
Hashes alone are not execution evidence. The record must include:

- harness identity and SHA-256;
- exact argv and working directory;
- pre-execution input SHA-256;
- pre-execution policy bundle SHA-256;
- pre-execution exclusions and capabilities SHA-256;
- policy entrypoint source SHA-256;
- OPA binary or container identity;
- start and end UTC timestamps;
- exit status and signal;
- stdout/stderr SHA-256 and byte lengths;
- decision-output SHA-256;
- network-isolation mode, probe result and verification flag.

A separately authored or post-hoc execution log does not qualify. If the record
is absent, fabricated, or inconsistent, the evidence state is explicitly
`no_observation`; the adapter must not emit `execution_observed`. The verifier
recomputes every hash, compares the exact argv/entrypoint/input/policy/OPA
identity, parses stdout back to the decision, and rejects placeholder digests or
missing fields. The state rules are in
[`evidence/OBSERVATION_STATES.md`](evidence/OBSERVATION_STATES.md).

**Trust assumption.** The harness, OPA binary, policy bundle, inputs and adapter
share one experiment trust domain. Internally consistent hashes are not
independent authentication that the run occurred on a particular host or that
the harness was not substituted. See the
[harness trust assumption](harness/README.md#trust-assumption).

**Network isolation.** Native Windows execution cannot enforce OS-level network
isolation without administrator firewall changes. A native development run
records `network_isolation: native_unverified` and is never final evidence. The
final run uses [`harness/isolated.py`](harness/isolated.py) to execute the
pinned Linux OPA and matrix inside `docker --network none`; the container
measures DNS and TCP reachability before and during the run, and the matrix
fails closed unless both are blocked. The policy additionally runs under a
restricted capabilities file that removes `http.send`, `net.lookup_ip_addr` and
`opa.runtime`.

**Repository revision.** The final run does not substitute the expected
revision for an observed revision. The isolated wrapper independently verifies
`HEAD` and a clean worktree, creates a tracked-files-only snapshot from that
exact revision, records its SHA-256, and mounts it read-only. The matrix
recomputes the snapshot digest, requires the read-only mount, and rejects
missing, mismatched or dirty revision records. A development run without a
verified revision record is `unverified`.

## 9. Evidence and claim ceiling

The experiment-local evidence schema is `mneme.inf-e1.evidence/v0`; see
[`evidence/README.md`](evidence/README.md). The maximum claim is
`execution_observed` with partial binding, and only when a qualifying direct
execution record exists. Absent, fabricated or inconsistent execution evidence
is `no_observation`; the experiment must not emit `execution_observed` for it.

A PASS also requires:

- complete, consistent coverage against the independently computed inventory;
- valid applicability outcomes, not merely present coverage keys;
- a valid human-approved decision/policy binding whose canonical decision is
  active, whose content digest and version identity recompute, whose exact
  entrypoint and policy digest match the loaded bundle, and whose approval
  reference is durable; the final run requires an **external** owner approval
  naming the exact implementation revision, `experiment.lock.json` SHA-256,
  policy digest and all three decision/version/entrypoint tuples;
- a verified clean repository revision and read-only execution snapshot whose
  SHA-256 and expected revision match the owner approval; missing, mismatched or
  dirty revision evidence blocks final eligibility;
- a `toolchain_generated` plan provenance record whose bytes match
  `PROVENANCE.json` and whose generation metadata matches the approved
  toolchain lock;
- an approved OPA binary, policy bundle, capabilities file, exclusions manifest,
  decision memory, fixture set and expectations manifest matching
  `experiment.lock.json`;
- a direct execution record that passes the full verifier, plus verified network
  isolation for a final run;
- no canonical `rule_id` and no `relevant_enforcement_observed` claim;
- the harness-local trust limitation stated in the evidence record.

## 10. Toolchain pins

Exact pins are a Phase 0 implementation decision, recorded in
[`toolchain.lock.json`](toolchain.lock.json) and
[`experiment.lock.json`](experiment.lock.json):

- Terraform version, archive SHA-256 and binary SHA-256;
- AWS provider version, archive SHA-256 and `.terraform.lock.hcl` SHA-256;
- OPA version and both Windows and Linux binary SHA-256 values;
- policy bundle, entrypoint manifest, capabilities and exclusions SHA-256;
- fixture provenance, fixture-set and canonical decision memory SHA-256;
- harness, adapter, binding validator and integrity module SHA-256 (recorded in
  evidence);
- container image digest and `network_mode: none`.

No floating tags. The create/update/delete plan JSON is generated by the pinned
toolchain and committed under `fixtures/`; E4 and U6 remain synthetic
fault-injection samples and are marked non-evidence. The matrix verifies the
approved hashes before executing OPA; a mismatch aborts the run rather than
producing evidence. The current `experiment.lock.json` SHA-256 is
`2cadff9080c99ade50e7cb0222d531a7ab4de218f455396fb62aaa271b108121`;
the external owner approval must name this digest and a change invalidates it.

## 11. Execution sequence

1. Decide and pin the toolchain; record hashes.
2. Author the isolated, human-approved canonical fixture memory for the three
   decisions. This is required for the PASS rows; without it, the affected
   results are `NO_VERIFIED_PASS` and Phase 0 cannot close.
3. Implement and hash the external policy entrypoints and policy bundle.
4. Record the human-approved decision/policy binding for each decision version,
   entrypoint and the exact policy digest produced in step 3; mark any prior
   binding stale on change. The binding validator resolves the active decision
   from the canonical Decision Index and recomputes content/version identity.
   The final run additionally requires an external owner approval naming the
   reviewed implementation revision, configuration-lock digest, policy digest
   and three decision tuples.
5. Generate the frozen plan JSON with the pinned Terraform/provider toolchain
   and separate it from synthetic fault-injection fixtures, with independent
   provenance and hashes.
6. Implement the pinned harness and capture direct execution records; pin the
   capabilities file and exclusions manifest.
7. Implement the adapter, the no-observation state, the strict execution
   verifier and the `mneme.inf-e1.evidence/v0` mapping.
8. Implement independent coverage completeness and applicability validation
   against the expected resource inventory.
9. Run the development matrix with genuine E5/E6/E7/E9/E10 fault injections and
   compare against `EXPECTATIONS.json`.
10. Establish measured network isolation and run the final matrix only after the
    exact binding is approved. A native run is development-only.
11. Independent review: replay hashes, verify no false PASS, verify coverage
    completeness and applicability validity, binding authority and approval,
    config/toolchain/fixture integrity, plan provenance, network isolation and
    the evidence ceiling, and confirm the Phase 0 exclusion of host/approval
    tests.

## 12. Acceptance criteria

Phase 0 passes only when:

- every Phase 0 row in `EXPECTATIONS.json` is classified as expected;
- unknown, unsupported, incomplete, stale or hash-only input is never PASS;
- absent, fabricated or inconsistent execution evidence is explicitly
  `no_observation`, never `execution_observed`;
- coverage is complete and consistent against the independently computed
  inventory; missing, duplicate, contradictory or unexpected coverage never
  yields PASS;
- supported deletion cases, including U4, carry explicit deletion evaluation
  records; empty coverage never establishes PASS;
- applicability outcomes are valid independently of coverage-key completeness;
  an unjustified `EXCLUDED` for an applicable resource never yields PASS;
- every PASS uses a `toolchain_generated` plan, a valid human-approved
  decision/policy binding and a canonical decision version;
- the binding's canonical decision is active; its content digest and version
  identity recompute; its deterministic binding ID, exact entrypoint, policy
  digest and approval reference validate; duplicate, stale, malformed, inactive
  and substituted bindings are rejected;
- the external policy is implemented and hashed before the human approves the
  exact decision/version/entrypoint/digest binding;
- the approved policy bundle, entrypoint manifest, capabilities, exclusions,
  fixture provenance, decision memory and expectations manifest match
  `experiment.lock.json`; approved OPA/Terraform/provider hashes are enforced;
- decision/version hashes are reproducible from the canonical fixture memory;
  a missing binding or a changed decision version/policy digest invalidates the
  prior result and blocks closure;
- `PASS` is reported only as evaluated-change compliance;
- the evidence ceiling is `execution_observed` only when the direct execution
  record qualifies, and the harness-local trust limitation is stated;
- a final run has measured network isolation (`docker --network none` with DNS
  and TCP blocked); a native un-isolated run cannot produce final evidence;
- no Core runtime, `.mneme/`, ADR, workflow, ruleset or cloud resource changed;
- E0 remains explicitly unresolved and the bounded offline exception has owner
  authorization, or the run does not proceed.

## 13. Open decisions

- Owner approval of the exact candidate decision/policy binding remains
  outstanding; until then PASS rows are `NO_VERIFIED_PASS`.
- E0 resolution in Enterprise #32 and owner authorization for the bounded
  offline technical exception (the exception itself is recorded; E0 is not
  satisfied).
- Whether a future phase replaces the Docker network-isolation wrapper with a
  stronger host-level mechanism; Phase 0 pins the measured container approach.
- The evidence redaction boundary and retention location for published results.

## 14. Related records

- [INF-E1.0 assessment](../../../docs/plans/2026-12-01-inf-e1-0-terraform-firewall-governance-compatibility.md)
- [E0/E1 roadmap discovery, MnemeHQ/mneme-enterprise#32](https://github.com/MnemeHQ/mneme-enterprise/issues/32)
- [ADR-029](../../../docs/adr/ADR-029-enforcement-evidence-binding-semantics.md)
- [ADR-030](../../../docs/adr/ADR-030-canonical-decision-persistence-version-identity-and-stable-rule-lineage.md)
- [ADR-031](../../../docs/adr/ADR-031-decision-governance-semantics.md)
- [ADR-033](../../../docs/adr/ADR-033-opt-in-fail-closed-enforcement.md)
