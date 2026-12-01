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

## External final-run approval

A final PASS-producing run requires a separate owner-approval document, mounted
outside the implementation snapshot. The committed candidate binding stays
`unbound`; the approval is not embedded in the candidate and does not create a
circular commit identity. The approval must contain:

```json
{
  "schema": "mneme.inf-e1.owner-approval/v0",
  "phase": 0,
  "status": "approved",
  "implementation_revision": "<40-hex reviewed revision>",
  "config_lock_sha256": "<sha256 of experiment.lock.json>",
  "policy_digest": "<sha256 of the .rego bundle>",
  "bindings": [
    {
      "decision_id": "INF-001",
      "decision_version_id": "dver-...",
      "external_policy_entrypoint": "inf_e1/admin_ingress/decision"
    },
    {
      "decision_id": "INF-002",
      "decision_version_id": "dver-...",
      "external_policy_entrypoint": "inf_e1/database_ingress/decision"
    },
    {
      "decision_id": "INF-003",
      "decision_version_id": "dver-...",
      "external_policy_entrypoint": "inf_e1/unrestricted_egress/decision"
    }
  ],
  "approval": {
    "approved_by": "<named human owner>",
    "approved_at": "<RFC 3339 UTC, after the reviewed revision>",
    "approval_reference": "<durable review reference>"
  }
}
```

The approval must match the candidate tuple exactly and must be for the exact
`implementation_revision` verified from the clean repository snapshot. It must
be dated after that revision's commit timestamp and after the policy freeze.
Changing any approved policy/configuration input, or regenerating
`experiment.lock.json`, changes `config_lock_sha256` and invalidates the
approval. The approval path must be outside the implementation snapshot.

Structural validation of the approval is not independent authentication. The
tool records `human_approval_source: external_document` and
`human_approval_authenticated: false`; the reviewer must confirm that the named
human actually approved the tuple. The committed candidate remains unbound and
is never self-approving.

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

- the decision exists in the canonical Decision Index and its
  `lifecycle_status` is `active`;
- the binding's `decision_version_id` equals the active version;
- the version's Tier-1 `content_digest` recomputes from the version statement,
  rationale, context scope, constraints and anti-patterns;
- the version's deterministic `dver-` identity recomputes from the decision ID,
  content digest, occurrence-source identity and predecessor;
- `binding_id` recomputes as
  `sha256(canonical_json([decision_id, decision_version_id,
  external_policy_entrypoint, policy_digest]))`;
- `external_policy_entrypoint` exactly equals the entrypoint declared for that
  decision in [`policy-manifest.json`](policy-manifest.json), and the wrapper
  source declares the declared package and binds `decision` to the declared
  canonical document;
- the loaded policy digest matches `policy_digest`, with `sha256` and `bundle`
  scope;
- the approval record names a human and has a durable reference;
- no invalidation event applies.

The canonical Decision Index in
[`../fixture-memory/project_memory.json`](../fixture-memory/project_memory.json)
is the sole decision authority. The prose files in `../decisions/` are fixture
intent only and are never used to resolve a version. The experiment does not
introduce a second decision resolver.

## Rejected bindings

The validator rejects, without falling back to a weaker binding:

| Condition | Result |
|---|---|
| More than one binding for the same decision | `duplicate` |
| The same `binding_id` on two decisions | `duplicate` |
| `policy_digest`, algorithm or scope mismatch | `stale` |
| Inactive, missing or superseded canonical decision/version | `inactive`/`stale` |
| Version belongs to a different decision | `invalid` (substitution) |
| `content_digest` or `dver-` identity mismatch | `invalid` |
| `binding_id` does not recompute | `invalid` |
| Entrypoint differs from the manifest or wrapper document | `invalid` (substitution) |
| Missing, placeholder, agent-authored or non-durable approval | `unbound`/`invalid` |
| Approval predates the frozen policy or reviewed revision | `invalid` |
| External approval revision, config-lock digest, policy digest or decision tuple mismatch | `invalid` |
| Approval document inside the implementation snapshot | final run blocked |
| Extra binding for an unknown decision | whole set `invalid` |

A set-level `unbound`, `stale` or `invalid` status caps every otherwise-valid
per-decision binding. A top-level contradiction can never leave a usable
decision binding.

## Approval reference

`approved_by` must be a named human owner, not an agent or automation surface.
`approved_at` must be an RFC 3339 UTC timestamp at or after the policy freeze
recorded in [`../experiment.lock.json`](../experiment.lock.json).
`approval_reference` must be durable: a URL, an issue/PR reference such as
`#857`, a numeric comment reference, or a prefixed review/approval identifier.
Placeholders such as `TBD`, `TODO`, `none` or `example` are rejected.

Structural approval validation does not itself establish that the named human
approved. That remains a human fact and the reviewer must confirm it. The
committed candidate is deliberately unbound and is not authorization.

## Test-only approval fixtures

Unit tests construct temporary, clearly synthetic approval records to exercise
the validator branches. Those fixtures are not committed as production
bindings, are not referenced by `run_matrix.py`, and do not approve the
candidate. The only committed binding set is
[`bindings/candidate.json`](bindings/candidate.json), which remains `unbound`.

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
