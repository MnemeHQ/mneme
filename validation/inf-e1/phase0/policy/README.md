# OPA policy contract (not implemented yet)

This directory holds the Phase 0 policy **contract**, not an executable policy.
No OPA binary has been run against this skeleton.

## Entrypoints

| Decision | Entrypoint | Scope |
|---|---|---|
| INF-001 | `inf_e1/admin_ingress/decision` | Public ingress on TCP 22/3389 |
| INF-002 | `inf_e1/database_ingress/decision` | Public ingress on TCP 5432/3306 |
| INF-003 | `inf_e1/unrestricted_egress/decision` | `-1` egress to `0.0.0.0/0` or `::/0` |

The policy bundle must be loaded from the trusted fixture base, hash-pinned, and
run with a restricted capabilities set. Built-ins with external effects, such
as `http.send`, are not allowed. The harness must run without network access.

## Required output

Each entrypoint returns a **total decision object**, not a bare `deny` set:

```json
{
  "status": "PASS | BLOCK | UNEVALUATED",
  "violations": [
    {
      "decision_id": "INF-001",
      "resource_address": "aws_vpc_security_group_ingress_rule.example",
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
      "outcome": "APPLIED | EXCLUDED | UNEVALUATED",
      "reason": "..."
    }
  ]
}
```

`status` must be present and valid. A missing, undefined, malformed or
unknown-status result is `UNEVALUATED`. An empty `deny` set is not a PASS by
itself.

## Classification rules

- Supported resources: `aws_vpc_security_group_ingress_rule` and
  `aws_vpc_security_group_egress_rule` only.
- Inline `aws_security_group` rules, `aws_security_group_rule`, network ACLs,
  prefix lists, security-group references, VPC endpoints and unknown types are
  `UNEVALUATED`.
- `create` and `update` evaluate `after`; replace evaluates the create side;
  `delete` is not a violation; unknown actions are `UNEVALUATED`.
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
- No canonical `rule_id` for the OPA policy.
- No `relevant_enforcement_observed` claim.
- No network or cloud access.
- No policy execution in this skeleton.
