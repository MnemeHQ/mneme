# INF-E1 Phase 0: offline Terraform firewall decision evaluator

**Status:** PROPOSED — **charter and fixture skeleton only**. No OPA or Terraform
execution, no CI integration, no cloud resources, no Core runtime change, no
ADR change and no `.mneme/` change.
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
- an OPA policy contract and a pinned offline harness contract;
- a pre-registered Phase 0 expectations manifest;
- an experiment-local evidence schema and a fail-closed classifier;
- a pinned toolchain decision and reproducible hashes;
- an independent review of the Phase 0 result.

Out of scope:

- Terraform plan generation in this skeleton (the checked-in plan JSON is
  hand-authored skeleton data, not toolchain-generated evidence);
- OPA execution in this skeleton;
- any CI workflow, ruleset, required check or repository configuration;
- human-approval behaviour (Phase 1);
- trusted plan provenance (Phase 2);
- apply-path blocking (Phase 3);
- any Core runtime, `DecisionRetriever`, `ConflictDetector`, benchmark, ADR or
  `.mneme/` change;
- any claim of `relevant_enforcement_observed`;
- any claim that the whole firewall or deployed state is compliant.

## 3. Fixture layout

```text
validation/inf-e1/phase0/
  README.md                 this charter
  EXPECTATIONS.json         machine-readable Phase 0 matrix
  decisions/                synthetic decision intent, not canonical authority
  fixtures/                 reduced Terraform plan-JSON fixtures
  policy/                   OPA policy contract, no executable policy yet
  harness/                  direct execution-capture contract, no harness yet
  evidence/                 experimental evidence schema and claim ceiling
```

## 4. Decision fixtures

The three decisions are **synthetic fixture intent**, not Mneme product
decisions and not canonical `.mneme/` memory. Each file records:

- `decision_id`, fixture version and statement;
- the constraint in prose;
- the external OPA entrypoint;
- `canonical_decision_version_id: null` and `canonical_rule_id: null`.

The nulls are intentional. Phase 0 evidence must not invent a canonical Mneme
`rule_id` for an external control. Before a Phase 0 run claims decision-version
binding, the isolated fixture repository must contain a human-approved canonical
decision record and the adapter must read its real `version_id` and
`content_digest`. Until then, decision binding is missing and the result cannot
be a verified PASS.

## 5. Plan fixtures

The checked-in plan JSON is a **reduced, hand-authored skeleton** for reviewing
shape and semantics. It is not Terraform output and must not be cited as
toolchain-generated evidence. Phase 0 execution replaces it with frozen
`terraform show -json` output produced once by the pinned toolchain, with the
exact Terraform/provider versions and hashes recorded.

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
| Change actions | `create` and `update` evaluate `after`; replace evaluates the create side; `delete` is not a violation; `no-op` may be skipped for a change-only experiment. Unknown actions are `UNEVALUATED`. |
| Ingress | INF-001/002 forbid **any** public ingress on the named ports. A public `/1` is individually public ingress and must `BLOCK`; no aggregation is needed. |
| Egress | INF-003 Phase 0 evaluates only a single `-1` rule to `0.0.0.0/0` or `::/0` as `BLOCK`. Other public `-1` egress, including a public `/1` or a set of partial rules, is `UNEVALUATED`, never PASS, because destination aggregation is excluded. |
| Unsupported | Inline `aws_security_group` rules, `aws_security_group_rule`, network ACLs, prefix lists, security-group references, VPC endpoints, unknown security-group types and unknown module-produced types are `UNEVALUATED`. |

`PASS` means the evaluated plan changes, for the supported resource/field
inventory and exact decision versions, contain no violation. It is not
whole-firewall, unchanged-rule, unmanaged-rule or deployed-state compliance.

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
| E5 | OPA result undefined/malformed/not evaluated | UNEVALUATED |
| E6 | Decision missing/inactive/version mismatch | No verified PASS |
| E7 | Stale plan or different head SHA | Reject evidence; no verified PASS |
| E9 | Correct hashes but no direct execution capture | UNEVALUATED; no verified PASS |
| E10 | Execution record inconsistent with input/policy/binary hash | UNEVALUATED |
| U1 | Existing compliant rule updated to public 22 | BLOCK |
| U2 | Existing public 22 rule updated to private 22 | PASS (evaluated changes only) |
| U3 | Description-only update on a violating rule | BLOCK |
| U4 | Existing violating rule deleted | PASS (evaluated change removes the violation) |
| U5 | Rule replaced with a violating rule | BLOCK |
| U6 | Inline `aws_security_group` update that removes a rule | UNEVALUATED, not PASS |

## 8. Harness and direct execution provenance

Phase 0 requires a pinned offline harness that invokes OPA and captures the
execution directly. The harness contract is in [`harness/README.md`](harness/README.md).
Hashes alone are not execution evidence. The record must include:

- harness identity and SHA-256;
- exact argv and working directory;
- pre-execution input SHA-256;
- pre-execution policy bundle SHA-256;
- OPA binary or container identity;
- start and end UTC timestamps;
- exit status and signal;
- stdout/stderr SHA-256 and byte lengths;
- decision-output SHA-256.

A separately authored or post-hoc execution log does not qualify. If the record
is absent or inconsistent, the result is `UNEVALUATED`.

## 9. Evidence and claim ceiling

The experiment-local evidence schema is `mneme.inf-e1.evidence/v0`; see
[`evidence/README.md`](evidence/README.md). The maximum claim is
`execution_observed` with partial binding. The experiment must not emit
`relevant_enforcement_observed` because the external OPA control has no
canonical Mneme `rule_id`.

## 10. Toolchain pins

Exact pins are a Phase 0 implementation decision, not selected in this
skeleton. Before execution, record:

- Terraform version and binary SHA-256;
- AWS provider version and `.terraform.lock.hcl` SHA-256;
- OPA version and binary SHA-256, or container image digest;
- policy bundle SHA-256;
- harness SHA-256;
- adapter SHA-256.

No floating tags. Plan JSON must be generated by the pinned toolchain; the
hand-authored skeleton files must be replaced or explicitly retained only as
non-evidence samples.

## 11. Execution sequence

1. Decide and pin the toolchain; record hashes.
2. Author the isolated, human-approved canonical fixture memory for the three
   decisions. This is required for the PASS rows; without it, the affected
   results are `NO_VERIFIED_PASS` and Phase 0 cannot close.
3. Generate the frozen plan JSON with the pinned Terraform/provider toolchain.
4. Implement the OPA policy against the contract in [`policy/README.md`](policy/README.md).
5. Implement the pinned harness and capture direct execution records.
6. Implement the adapter and `mneme.inf-e1.evidence/v0` mapping.
7. Run the Phase 0 matrix and compare against `EXPECTATIONS.json`.
8. Independent review: replay hashes, verify no false PASS, verify the evidence
   ceiling and the Phase 0 exclusion of host/approval tests.

## 12. Acceptance criteria

Phase 0 passes only when:

- every Phase 0 row in `EXPECTATIONS.json` is classified as expected;
- unknown, unsupported, incomplete, stale or hash-only input is never PASS;
- the direct execution record is present and internally consistent;
- decision/version hashes are reproducible from the canonical fixture memory;
  a missing canonical decision binding is not a verified PASS and blocks Phase 0
  closure;
- `PASS` is reported only as evaluated-change compliance;
- the evidence ceiling is `execution_observed`;
- no Core runtime, `.mneme/`, ADR, workflow, ruleset or cloud resource changed.

## 13. Open decisions

- Exact Terraform/provider/OPA pins and whether plan generation can run fully
  offline with no cloud credentials.
- The canonical fixture-memory path and the human authority operation that
  creates the three decision versions.
- The policy bundle format and whether OPA is invoked as a binary or container.
- The precise reduced-plan schema and how the adapter rejects extra/unknown
  fields.
- The evidence redaction boundary and retention location.

## 14. Related records

- [INF-E1.0 assessment](../../../docs/plans/2026-12-01-inf-e1-0-terraform-firewall-governance-compatibility.md)
- [ADR-029](../../../docs/adr/ADR-029-enforcement-evidence-binding-semantics.md)
- [ADR-030](../../../docs/adr/ADR-030-canonical-decision-persistence-version-identity-and-stable-rule-lineage.md)
- [ADR-031](../../../docs/adr/ADR-031-decision-governance-semantics.md)
- [ADR-033](../../../docs/adr/ADR-033-opt-in-fail-closed-enforcement.md)
