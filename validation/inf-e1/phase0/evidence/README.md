# Experimental evidence contract

The Phase 0 evidence schema is `mneme.inf-e1.evidence/v0`. It is experiment-local
and must not be presented as a public Mneme evidence contract.

## Required shape

```json
{
  "schema": "mneme.inf-e1.evidence/v0",
  "claim": "execution_observed",
  "execution": {
    "capture": "direct",
    "harness_sha256": "...",
    "argv": ["opa", "eval", "--format=json", "..."],
    "cwd": "...",
    "input_sha256_before": "...",
    "policy_bundle_sha256_before": "...",
    "opa_sha256": "...",
    "started_at": "...",
    "finished_at": "...",
    "exit_code": 0,
    "stdout_sha256": "...",
    "stderr_sha256": "...",
    "decision_sha256": "..."
  },
  "control": {
    "kind": "external_opa",
    "opa_sha256": "...",
    "policy_bundle_sha256": "...",
    "terraform_version": "...",
    "provider_lock_sha256": "...",
    "adapter_sha256": "..."
  },
  "subject": {
    "repository": "...",
    "base_sha": "...",
    "head_sha": "...",
    "merge_base": "...",
    "plan_binary_sha256": "...",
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
  "outcome": {
    "classification": "BLOCK",
    "violations": ["..."]
  },
  "binding": {
    "control": "partial",
    "subject": "partial",
    "decision": "missing",
    "rule": "missing",
    "applicability": "bound",
    "outcome": "partial",
    "overall": "execution_observed"
  }
}
```

## Rules

- `claim` is at most `execution_observed`. Never `relevant_enforcement_observed`.
- `canonical_rule_id` is `null`; the external OPA entrypoint is not a Mneme
  `rule_id`.
- `decision_version_id` and `content_digest` are `null` until read from a
  human-approved canonical fixture memory. A null decision binding is a
  missing dimension and cannot be a verified PASS.
- `execution.capture` must be `direct` and internally consistent. A hash-only
  file or a post-hoc log is `UNEVALUATED`.
- `PASS` is limited to the evaluated changes and supported inventory; it is not
  whole-firewall or deployed-state compliance.
- Raw plan JSON is not evidence and must not be published. Keep normalized
  facts, hashes and redacted violations.
- Evidence is retained for the experiment only. No evidence store is added.

## Binding ceiling

The expected ceiling is `execution_observed` with partial binding:

| Dimension | Expected |
|---|---|
| control / provenance | partial: direct harness capture, but not a Mneme runtime trace |
| subject | partial: plan hash; no Git SHA inside the plan |
| decision | missing until canonical fixture memory is read |
| rule | missing: no canonical `rule_id` |
| applicability | bound if the policy emits per-resource coverage |
| outcome | partial: rule-level result; host result is out of Phase 0 |
