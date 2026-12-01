# Independent coverage completeness

Coverage completeness is validated **independently of the policy output**. The
policy’s own `coverage` list is the observed set, never the source of the
expected set.

## Expected inventory

The validator computes the expected keys from the plan plus a static
decision-scope map:

1. Read `resource_changes[]` from the plan.
2. Keep managed resources whose change actions include `create`, `update` or a
   replace action (`delete` + `create`, or `create` + `delete`). Exclude
   `delete`, `no-op` and `read`.
3. Normalize the action to `create`, `update` or `replace`.
4. For a supported `aws_vpc_security_group_ingress_rule`, expect both
   `INF-001` and `INF-002` coverage.
5. For a supported `aws_vpc_security_group_egress_rule`, expect `INF-003`
   coverage.
6. For a declared unsupported security-group resource type, expect coverage
   from all three decisions with outcome `UNEVALUATED`.
7. Ignore resources outside the declared security-group inventory.

The static map is:

| Resource direction / type | Expected decisions |
|---|---|
| `aws_vpc_security_group_ingress_rule` | `INF-001`, `INF-002` |
| `aws_vpc_security_group_egress_rule` | `INF-003` |
| inline `aws_security_group` / `aws_security_group_rule` / declared network ACL types | `INF-001`, `INF-002`, `INF-003` as `UNEVALUATED` |

Every expected key is:

```text
(decision_id, resource_address, normalized_change_action)
```

## Completeness checks

The coverage is complete only when all of the following hold:

- **Exact set equality.** Every expected key has exactly one coverage record and
  no unexpected key appears.
- **No duplicates.** Two records for the same key are incomplete, even if they
  agree.
- **No contradictions.** A key with conflicting outcomes, reasons or decisions
  is incomplete.
- **Valid outcomes.** Only `APPLIED`, `EXCLUDED` and `UNEVALUATED` are valid.
- **Reasons present.** Every coverage record names the decision, resource,
  action and a reason.
- **No hidden PASS.** `APPLIED` with no violation can support PASS only if every
  other expected key is also complete and non-`UNEVALUATED`.

Any missing, duplicate, contradictory or unexpected coverage produces:

```json
{
  "coverage_status": "incomplete",
  "missing": [],
  "duplicates": [],
  "contradictions": [],
  "unexpected": []
}
```

`coverage_status: incomplete` is a non-PASS outcome. It maps to `UNEVALUATED`
in the evidence record. A policy cannot make coverage complete by emitting a
summary, a count or a wildcard; the validator compares explicit keys.

## Independence rule

The validator must not:

- derive expected keys from the policy’s `coverage` output;
- accept a policy-provided inventory manifest as the expected set;
- infer coverage from a `deny` set, an aggregate status or a PASS verdict;
- treat an unsupported resource as covered because the policy ignored it.

The expected key set is computed from the plan and the static map above. A
disagreement is a validator finding, not something the policy can waive.
