# Experimental evidence contract

The Phase 0 evidence schema is `mneme.inf-e1.evidence/v0`. It is experiment-local
and must not be presented as a public Mneme evidence contract.

## Required shape

The default state is `no_observation`. An `execution_observed` record is valid
only with a qualifying direct harness capture.

```json
{
  "schema": "mneme.inf-e1.evidence/v0",
  "claim": "no_observation",
  "execution": {
    "capture": "absent",
    "reason": "no direct harness record"
  },
  "control": {
    "kind": "external_opa",
    "opa_sha256": "...",
    "policy_bundle_sha256": "...",
    "terraform_version": "...",
    "provider_lock_sha256": "...",
    "adapter_sha256": "..."
  },
  "plan_provenance": {
    "class": "synthetic_skeleton",
    "genuine_terraform_output": false,
    "fixture_sha256": "...",
    "generated_plan_sha256": null,
    "base_plan_sha256": null,
    "mutation": "hand-authored skeleton",
    "generation": null
  },
  "subject": {
    "repository": "...",
    "base_sha": "...",
    "head_sha": "...",
    "merge_base": "...",
    "plan_binary_sha256": null,
    "plan_json_sha256": "...",
    "opa_input_sha256": "...",
    "resource_address": "..."
  },
  "decision": {
    "decision_id": "INF-001",
    "decision_version_id": null,
    "content_digest": null
  },
  "rule": {
    "kind": "external_opa",
    "external_rule_id": "inf_e1/admin_ingress/decision",
    "canonical_rule_id": null
  },
  "decision_policy_binding": {
    "binding_id": null,
    "status": "missing",
    "decision_version_id": null,
    "external_policy_entrypoint": "inf_e1/admin_ingress/decision",
    "policy_digest": null,
    "approval_reference": null
  },
  "coverage_completeness": {
    "status": "incomplete",
    "expected_keys": [],
    "observed_keys": [],
    "missing": [],
    "duplicates": [],
    "contradictions": [],
    "unexpected": []
  },
  "outcome": {
    "classification": "NO_VERIFIED_PASS",
    "violations": []
  },
  "binding_dimensions": {
    "control": "missing",
    "subject": "missing",
    "decision": "missing",
    "rule": "missing",
    "applicability": "missing",
    "outcome": "missing",
    "overall": "no_observation"
  }
}
```

## Rules

- `claim` is exactly `no_observation` or `execution_observed`. Never
  `relevant_enforcement_observed`.
- `execution_observed` requires a qualifying direct capture as defined in
  [`OBSERVATION_STATES.md`](OBSERVATION_STATES.md). Absent, fabricated,
  post-hoc or inconsistent execution evidence is `no_observation`.
- `canonical_rule_id` is `null`; the external OPA entrypoint is not a Mneme
  `rule_id`.
- `decision_version_id` and `content_digest` come from a human-approved
  canonical fixture memory. A null decision binding is a missing dimension and
  cannot be a verified PASS.
- `decision_policy_binding.status` must be `valid` for PASS. `stale`, `missing`
  or `unbound` blocks PASS. A decision-version or policy-digest change
  invalidates the prior binding; see [`../policy/BINDING.md`](../policy/BINDING.md).
- `coverage_completeness.status` must be `complete` for PASS. Missing,
  duplicate, contradictory or unexpected coverage is incomplete and never PASS;
  see [`COVERAGE.md`](COVERAGE.md).
- `plan_provenance.class` is mandatory. `toolchain_generated` is required for a
  PASS. `synthetic_fault_injection` may test a BLOCK or UNEVALUATED path, but it
  is never represented as genuine Terraform output and never supports a PASS.
  `synthetic_skeleton` is non-evidence and cannot support any Phase 0 claim.
  Generated and synthetic hashes stay separate: `generated_plan_sha256` is
  never substituted for `fixture_sha256`.
- `PASS` is limited to the evaluated changes and supported inventory; it is not
  whole-firewall or deployed-state compliance.
- Raw plan JSON is not evidence and must not be published. Keep normalized
  facts, hashes and redacted violations.
- Evidence is retained for the experiment only. No evidence store is added.

## Binding ceiling

The expected ceiling is `execution_observed` with partial binding, and only for
a qualifying direct capture:

| Dimension | Expected |
|---|---|
| control / provenance | partial: direct harness capture, but not a Mneme runtime trace |
| subject | partial: plan hash; no Git SHA inside the plan; synthetic provenance is distinct |
| decision | missing until canonical fixture memory is read and bound |
| rule | missing: no canonical `rule_id` |
| applicability | bound only with complete, consistent coverage |
| outcome | partial: rule-level result; host result is out of Phase 0 |
