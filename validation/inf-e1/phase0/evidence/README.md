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
  "trust_assumption": "harness_local_not_independently_authenticated",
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
    "expected_revision": "...",
    "observed_revision": "...",
    "revision_status": "verified",
    "revision_verified": true,
    "snapshot_sha256": "...",
    "snapshot_clean": true,
    "snapshot_read_only": true,
    "commit_timestamp": "...",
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
    "applicability_status": "invalid",
    "expected_keys": [],
    "observed_keys": [],
    "missing": [],
    "duplicates": [],
    "contradictions": [],
    "unexpected": [],
    "invalid_applicability": []
  },
  "inventory": {
    "supported": [],
    "explicitly_excluded": [],
    "unknown_or_unsupported": []
  },
  "policy_outcome": {
    "status": "PASS",
    "raw_status": "PASS",
    "verified_status": "PASS",
    "violations": [],
    "coverage_count": 1,
    "problems": []
  },
  "verified_outcome": {
    "classification": "NO_VERIFIED_PASS",
    "violations": []
  },
  "execution_verification": {
    "verified": true,
    "problems": [],
    "checks": {"capture": "match", "argv": "match"}
  },
  "config_integrity": {
    "valid": true,
    "problems": [],
    "computed": {},
    "expected": {}
  },
  "isolation": {
    "mode": "docker_network_none",
    "verified": true,
    "probe": {"dns": "blocked:gaierror", "tcp": "blocked:OSError"}
  },
  "provenance_verification": {
    "valid": true,
    "problems": [],
    "entry": {}
  },
  "fault_injection": null,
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
- `trust_assumption` is exactly
  `harness_local_not_independently_authenticated`. Its absence invalidates any
  execution claim; no Phase 0 evidence record may imply independent
  authentication.
- `execution_observed` requires a qualifying direct capture as defined in
  [`OBSERVATION_STATES.md`](OBSERVATION_STATES.md). Absent, fabricated,
  post-hoc or inconsistent execution evidence is `no_observation`. Even a
  qualifying record is harness-local, not independently authenticated; see the
  [harness trust assumption](../harness/README.md#trust-assumption).
- The evidence record is per decision. Its `execution` is that decision's own
  OPA invocation: the entrypoint, input path/hash, policy bundle, decision hash,
  stdout/stderr hashes and `execution_verification` must all belong to it. One
  decision's invocation may never be reused as another decision's evidence.
- `policy_outcome.status` is the raw OPA status. `policy_outcome.verified_status`
  applies the adapter's independent input-error, coverage and applicability
  checks. `verified_outcome.classification` applies the execution, provenance,
  subject, binding and configuration gates. A raw PASS is not a verified PASS.
- `policy_outcome.raw_document` retains the raw decision document, including a
  malformed E5 document, for diagnosis without promoting it to observation.
- `execution_verification.verified` must be true for any `execution_observed`
  claim or PASS. Placeholder digests, missing fields, wrong argv/entrypoint/
  input/policy/OPA identity, hash mismatches, non-zero exit, signal, unordered
  timestamps and stdout/decision mismatch produce `no_observation`.
- `config_integrity.valid` must be true. It records the approved policy bundle,
  entrypoint manifest, capabilities, exclusions, provenance, toolchain lock,
  decision memory and expectations hashes.
- For a final run, `isolation.mode` is `docker_network_none`,
  `isolation.verified` is true, and the live probe shows DNS and TCP blocked.
  Native `native_unverified` evidence cannot support final PASS.
- `subject` carries the expected and observed implementation revision, the
  revision verification status, snapshot SHA-256, clean flag, read-only flag and
  commit timestamp. There is no fallback from expected to observed revision.
  Missing, mismatched or dirty revision evidence is non-PASS and blocks final
  eligibility.
- `decision_policy_binding.approval_evidence` distinguishes structural
  validation from human approval. A final-run approval is an external document
  naming the revision, configuration-lock hash, policy digest and three
  decision tuples; the tool records that it did not authenticate the human.
- `fault_injection` is non-null for E5/E6/E7/E9/E10 and identifies the injected
  input and the production path that rejected it. It is not an assigned
  classification.
- `canonical_rule_id` is `null`; the external OPA entrypoint is not a Mneme
  `rule_id`.
- `decision_version_id` and `content_digest` come from a human-approved
  canonical fixture memory. A null decision binding is a missing dimension and
  cannot be a verified PASS.
- `decision_policy_binding.status` must be `valid` for PASS. `stale`, `missing`
  or `unbound` blocks PASS. A decision-version or policy-digest change
  invalidates the prior binding; see [`../policy/BINDING.md`](../policy/BINDING.md).
- `coverage_completeness.status` must be `complete` and
  `coverage_completeness.applicability_status` must be `valid` for PASS.
  Missing, duplicate, contradictory or unexpected coverage is incomplete and
  never PASS; an unjustified `EXCLUDED` is invalid and never PASS. Supported
  deletion cases, including U4, require explicit coverage records with
  `change_action: delete` and `reason_code: supported_delete_no_post_state`;
  empty coverage never establishes PASS. See [`COVERAGE.md`](COVERAGE.md).
- Inventory classification is explicit: `supported`, `explicitly_excluded` from
  [`../fixtures/EXCLUSIONS.json`](../fixtures/EXCLUSIONS.json), or
  `unknown_or_unsupported`. Unknown types produce `UNEVALUATED` coverage and
  never disappear from the expected inventory.
- Additional negative regression specifications are in
  [`REGRESSIONS.md`](REGRESSIONS.md); they do not alter the frozen 23-case
  matrix or its outcomes.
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
| applicability | bound only with complete coverage and valid applicability outcomes |
| outcome | partial: rule-level result; host result is out of Phase 0 |
