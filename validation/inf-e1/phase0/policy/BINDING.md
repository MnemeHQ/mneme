# Decision / policy binding

Phase 0 requires an explicit, human-approved binding between a canonical
decision version and the external policy that evaluates it. The binding is
experiment-local metadata. It is **not** a canonical Mneme rule, does not add a
rule type, and does not change the Decision Index schema.

## Binding tuple

A binding identifies:

```text
(
  decision_id,
  decision_version_id,
  external_policy_entrypoint,
  policy_digest
)
```

`decision_version_id` is the real canonical `dver-` value read from the
human-approved fixture memory. `policy_digest` is the SHA-256 of the exact
policy bundle or policy source tree that will be loaded; the digest scope must
be stated. A policy version label alone is not a digest.

The deterministic binding identity is:

```text
binding_id = sha256(canonical_json([
  decision_id,
  decision_version_id,
  external_policy_entrypoint,
  policy_digest
]))
```

The canonicalisation and `policy_digest` scope must be recorded with the
binding. A binding ID without the tuple is not sufficient.

## Human approval

A valid binding also carries:

```json
{
  "approved_by": "human identity",
  "approved_at": "RFC 3339 UTC timestamp",
  "approval_reference": "review or issue reference"
}
```

The approver must be a named human owner, not an agent or bot. An unapproved,
self-asserted or placeholder binding is `unbound` and cannot support PASS.

## Ordering

The external policy is implemented and hashed **before** the human approves the
binding. The approval must name the exact decision version, external entrypoint
and policy digest that will be loaded. Approval of a placeholder, an earlier
policy revision or a digest that does not exist yet is invalid. Any policy
change requires a new digest and a new human approval; a prior approval never
carries forward.

## Binding record template

```json
{
  "schema": "mneme.inf-e1.binding/v0",
  "binding_id": null,
  "decision_id": "INF-001",
  "decision_version_id": null,
  "external_policy_entrypoint": "inf_e1/admin_ingress/decision",
  "policy_digest": null,
  "policy_digest_algorithm": "sha256",
  "policy_digest_scope": "bundle",
  "approval": {
    "approved_by": null,
    "approved_at": null,
    "approval_reference": null
  },
  "status": "unbound"
}
```

The template is not a valid binding. It deliberately contains nulls and must not
be copied into evidence.

## Validity

A binding is `valid` only when all of the following hold:

- the decision version exists in the human-approved canonical fixture memory and
  is the active version;
- the external entrypoint exists in the loaded policy bundle;
- the loaded policy digest matches `policy_digest`;
- the approval record names a human and has a reference;
- no invalidation event applies.

## Invalidation

The prior binding becomes `stale` immediately when any of the following changes:

- `decision_version_id`;
- `external_policy_entrypoint`;
- policy bundle/source digest;
- policy digest scope or algorithm;
- approval status, approver or approval reference;
- the canonical decision is superseded, deprecated or inactive.

A stale binding is never reused. The adapter must record `binding_status:
stale`, return `NO_VERIFIED_PASS` for the affected decision, and require a new
human approval. A policy re-label with the same digest is not a new binding; a
digest change is always a new binding.

## Evidence identity

The evidence record may carry `binding_id` and `binding_status`. It still must
set `canonical_rule_id: null`. The external entrypoint is identified by
`external_rule_id`, not by a fabricated Mneme `rule_id`. No Decision Index
schema field, rule type or canonical rule identity is introduced by this
binding.
