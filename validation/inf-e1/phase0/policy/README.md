# OPA policy contract and implementation

The Phase 0 policy is implemented in [`inf_e1.rego`](inf_e1.rego) with wrapper
entrypoints. `opa check` passes; the policy has been exercised against the
generated fixtures in a development matrix. The final matrix evidence awaits
owner approval of the candidate binding.

This directory no longer contains a contract only: it contains the policy,
binding rules and candidate binding. It is still experiment-local.

## Entrypoints

| Decision | Entrypoint | Scope |
|---|---|---|
| INF-001 | `inf_e1/admin_ingress/decision` | Public ingress on TCP 22/3389 |
| INF-002 | `inf_e1/database_ingress/decision` | Public ingress on TCP 5432/3306 |
| INF-003 | `inf_e1/unrestricted_egress/decision` | `-1` egress to `0.0.0.0/0` or `::/0` |

The policy bundle must be loaded from the trusted fixture base, hash-pinned, and
run with a restricted capabilities set. Built-ins with external effects, such
as `http.send`, are not allowed. The harness must run without network access.

The exact decision-to-entrypoint/document map is in
[`policy-manifest.json`](policy-manifest.json). The binding validator requires
the binding entrypoint to equal that manifest exactly and the wrapper source to
declare the declared package and canonical decision document; a substituted
wrapper or entrypoint is rejected.

The evaluation capabilities are pinned in
[`capabilities.json`](capabilities.json). It is the OPA `1.23.0` capabilities
document with `http.send`, `net.lookup_ip_addr` and `opa.runtime` removed. The
harness passes it with `--capabilities`; a policy that references a removed
built-in fails compilation. The matrix also checks that the pinned capabilities
file does not re-expose those built-ins.

Before any run, the decision version and policy digest must be bound by a
human-approved [decision/policy binding](BINDING.md). The policy is implemented
and hashed first; the human approves the exact decision/version/entrypoint/digest
tuple only after that digest exists. A decision-version or policy-digest change
invalidates the prior binding. Coverage must be complete against the
independently computed inventory in
[`../evidence/COVERAGE.md`](../evidence/COVERAGE.md); a policy-provided summary
cannot make coverage complete.

## Required output

Each entrypoint returns a **total decision object**, not a bare `deny` set:

```json
{
  "status": "PASS | BLOCK | UNEVALUATED",
  "violations": [
    {
      "decision_id": "INF-001",
      "resource_address": "aws_vpc_security_group_ingress_rule.example",
      "change_action": "create",
      "reason": "public ingress on administrative port 22",
      "observed": {
        "cidr": "0.0.0.0/0",
        "protocol": "tcp",
        "from_port": 22,
        "to_port": 22
      }
    }
  ],
  "coverage": [
    {
      "decision_id": "INF-001",
      "resource_address": "aws_vpc_security_group_ingress_rule.example",
      "change_action": "create",
      "outcome": "APPLIED",
      "reason_code": "supported_resource_evaluated",
      "reason": "..."
    }
  ]
}
```

`status` must be present and valid. A missing, undefined, malformed or
unknown-status result is `UNEVALUATED`. An empty `deny` set is not a PASS by
itself.

The `coverage` array must contain one explicit record for every expected
`(decision_id, resource_address, change_action)` key. It must not use a
summary, count, wildcard or policy-supplied inventory to represent coverage.
`change_action` is required and must be the normalized `create`, `update`,
`replace` or `delete` value from
[`../evidence/COVERAGE.md`](../evidence/COVERAGE.md). Missing, duplicate,
contradictory or unexpected coverage is `COVERAGE_INCOMPLETE`, never PASS.

The coverage outcome is validated independently of key completeness. A
supported `create`/`update`/`replace` resource must be `APPLIED`. A supported
`delete` must be `EXCLUDED` with `reason_code: supported_delete_no_post_state`.
An unknown/unsupported type must be `UNEVALUATED`. An `EXCLUDED` record for an
applicable resource is invalid, even when its key is present.

Required `reason_code` values:

| Outcome | Reason code |
|---|---|
| `APPLIED` | `supported_resource_evaluated` |
| `EXCLUDED` on supported delete | `supported_delete_no_post_state` |
| `UNEVALUATED` on unknown/unsupported | `unknown_or_unsupported_resource_type` |

## Classification rules

- Supported resources: `aws_vpc_security_group_ingress_rule` and
  `aws_vpc_security_group_egress_rule` only.
- Explicitly excluded resource types are only those in
  [`../fixtures/EXCLUSIONS.json`](../fixtures/EXCLUSIONS.json). They get an
  inventory record, not a decision coverage key.
- Inline `aws_security_group` rules, `aws_security_group_rule`, network ACLs,
  prefix lists, security-group references, VPC endpoints and every other
  unknown/unsupported type are `UNEVALUATED`; they never disappear from the
  expected inventory.
- `create` and `update` evaluate `after`; replace evaluates the create side.
  A `delete` is not a violation but requires an explicit `EXCLUDED` coverage
  record with `reason_code: supported_delete_no_post_state`. Unknown actions
  are `UNEVALUATED`.
- Public CIDR classification uses the explicit allowlist in the Phase 0
  charter. A malformed CIDR is `UNEVALUATED`.
- For ingress, a public `/1` is individually public ingress and must `BLOCK`.
  No destination aggregation is performed.
- For egress, only a single `-1` rule to `0.0.0.0/0` or `::/0` is `BLOCK`.
  Other public `-1` egress, including partial rules, is `UNEVALUATED`.
- `PASS` means no violation in the evaluated changes for the supported
  inventory and exact decision versions. It is not whole-firewall or
  deployed-state compliance.

## Non-goals

- No new Mneme rule type.
- No Decision Index schema change.
- No canonical `rule_id` for the OPA policy.
- No `relevant_enforcement_observed` claim.
- No network or cloud access.
- No policy execution outside the pinned offline harness.
