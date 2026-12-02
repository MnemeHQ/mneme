# Independent coverage and applicability validation

Phase 0 performs two independent checks before any PASS:

1. **Coverage-key completeness** — the policy must emit exactly one coverage
   record for every expected inventory key.
2. **Applicability validity** — each coverage outcome must be justified by an
   independently computed applicability predicate, not by the policy’s own
   label.

Both checks are required. A complete key set with an unjustified `EXCLUDED` is
not a PASS. An empty coverage list is never a PASS.

## Inventory classes

The validator classifies every changed managed resource from the plan:

| Class | Definition | Expected treatment |
|---|---|---|
| `supported` | `aws_vpc_security_group_ingress_rule` or `aws_vpc_security_group_egress_rule` | Explicit coverage for the applicable decisions. |
| `explicitly_excluded` | A resource type on the closed, reviewed exclusion list in [`../fixtures/EXCLUSIONS.json`](../fixtures/EXCLUSIONS.json) | An inventory record with `inventory_status: explicitly_excluded` and a reason; no decision coverage key. |
| `unknown_or_unsupported` | Any managed resource not in the supported set and not on the closed exclusion list, including declared unsupported security-group types | Expected coverage from all three decisions with outcome `UNEVALUATED`. It never disappears from the inventory. |

An unknown type is not an exclusion. The validator must not infer exclusion
from a name prefix, a provider namespace, a missing field or a policy omission.
Adding an exclusion requires a reviewed change to `EXCLUSIONS.json`.

## Change-action normalization

`change_action` is part of the coverage identity and is normalized exactly:

| Terraform actions | Normalized `change_action` |
|---|---|
| `["create"]` | `create` |
| `["update"]` | `update` |
| `["delete", "create"]` or `["create", "delete"]` | `replace` |
| `["delete"]` | `delete` |
| `["no-op"]`, `["read"]` | Not expected; no coverage key |
| Any other combination | `UNEVALUATED`; no PASS |

### Malformed or unrecognized action lists

If `change.actions` is missing, not a list, empty, contains a non-string, or is
any combination not listed above, the validator records an explicit inventory
input error:

```json
{
  "resource_address": "...",
  "inventory_status": "invalid_action",
  "change_action": "invalid",
  "expected_decisions": ["INF-001", "INF-002", "INF-003"],
  "expected_outcome": "UNEVALUATED",
  "reason": "unrecognized Terraform action list"
}
```

An `invalid_action` inventory record sets `input_status: invalid`, prevents
PASS, and cannot be omitted from the inventory. It does not require a synthetic
coverage key; the input-error record itself is the non-PASS result. No malformed
action may disappear or be treated as `no-op`/`create`/`delete` by inference.

## Expected keys

Every expected key is:

```text
(decision_id, resource_address, normalized_change_action)
```

| Inventory case | Expected keys | Required outcome |
|---|---|---|
| Supported ingress, `create`/`update`/`replace` | `INF-001`, `INF-002` | `APPLIED` |
| Supported egress, `create`/`update`/`replace` | `INF-003` | `APPLIED` |
| Supported ingress or egress, `delete` | Applicable decisions, `change_action: delete` | `EXCLUDED` with `reason_code: supported_delete_no_post_state` |
| Unknown or unsupported type, any action | `INF-001`, `INF-002`, `INF-003` | `UNEVALUATED` |
| Explicitly excluded type | No decision key | Inventory record only |

A supported deletion is not covered by an empty list. It requires an explicit
record, so U4 cannot pass on the absence of findings. An unsupported deletion is
still unknown and requires `UNEVALUATED` coverage.

## Coverage-key completeness

Coverage is complete only when:

- every expected key has exactly one coverage record;
- no unexpected key appears;
- no key is duplicated;
- no key has contradictory outcomes or reasons;
- every record has a valid `decision_id`, `resource_address`,
  `change_action`, `outcome` and `reason`.

Missing, duplicate, contradictory or unexpected coverage produces
`coverage_status: incomplete`. That is a non-PASS outcome and maps to
`UNEVALUATED` in evidence.

## Independent applicability validation

The validator computes the required outcome from the inventory class, decision
direction and normalized action. It does not accept the policy’s `outcome` as
proof of applicability.

Reject, at minimum:

- `EXCLUDED` on a supported `create`, `update` or `replace` resource;
- `APPLIED` on a supported `delete` (there is no post-change resource to
  evaluate; the required record is `EXCLUDED` with the deletion reason code);
- `EXCLUDED` on an unknown or unsupported resource (the required outcome is
  `UNEVALUATED`);
- `APPLIED` on an unknown or unsupported resource;
- `EXCLUDED` without `reason_code: supported_delete_no_post_state` for a
  supported deletion;
- any outcome that is not justified by the independent predicate.

An unjustified outcome produces `applicability_status: invalid`. The result is
not a PASS even when every coverage key is present.

## Result contract

```json
{
  "coverage_status": "complete | incomplete",
  "applicability_status": "valid | invalid",
  "expected_keys": [],
  "observed_keys": [],
  "missing": [],
  "duplicates": [],
  "contradictions": [],
  "unexpected": [],
  "invalid_applicability": []
}
```

`PASS` requires `coverage_status: complete` **and**
`applicability_status: valid`, plus no violations and the other evidence
conditions.

## Independence rule

The validator must not:

- derive expected keys from the policy’s `coverage` output;
- accept a policy-provided inventory manifest as the expected set;
- infer coverage from a `deny` set, an aggregate status or a PASS verdict;
- treat an unknown type as excluded because the policy ignored it;
- accept an `EXCLUDED` label without checking the applicability predicate.
