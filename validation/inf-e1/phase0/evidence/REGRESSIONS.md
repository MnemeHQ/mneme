# Additional negative regression specifications

These tests are **separate** from the frozen 23-case Phase 0 matrix. They do not
change `EXPECTATIONS.json`, its outcomes, or the Phase 1 exclusions. They pin the
coverage, applicability, deletion, binding and provenance corrections.

| ID | Scenario | Expected |
|---|---|---|
| R1 | A changed managed type is neither supported nor in `EXCLUSIONS.json` | Inventory `unknown_or_unsupported`; all three decisions `UNEVALUATED`; never PASS. |
| R2 | A changed type is explicitly excluded but the policy emits a decision coverage key for it | `coverage_status: incomplete`; unexpected key; never PASS. |
| R3 | A supported delete has no explicit coverage record | `coverage_status: incomplete`; empty coverage never PASS; U4 must not pass this way. |
| R4 | A supported delete is labelled `APPLIED` | `applicability_status: invalid`; never PASS. |
| R5 | A supported create/update/replace ingress is labelled `EXCLUDED` | `applicability_status: invalid`; never PASS. |
| R6 | An unknown/unsupported type is labelled `EXCLUDED` instead of `UNEVALUATED` | `applicability_status: invalid`; never PASS. |
| R7 | A coverage record omits `change_action` | `coverage_status: incomplete`; never PASS. |
| R8 | A coverage record has a normalized action different from the plan (`create` vs `update`) | Key mismatch; `coverage_status: incomplete`; never PASS. |
| R9 | The same coverage key appears twice | `coverage_status: incomplete`; never PASS. |
| R10 | The policy returns an empty `deny` set but no coverage records | `coverage_status: incomplete`; never PASS. |
| R11 | The policy digest changes after human approval | `decision_policy_binding.status: stale`; `NO_VERIFIED_PASS`. |
| R12 | Execution evidence has matching hashes but no direct harness capture | `claim: no_observation`; never `execution_observed`. |
| R13 | Execution evidence omits `trust_assumption: harness_local_not_independently_authenticated` | Evidence invalid; no execution claim. |
| R14 | `change.actions` is missing, empty, non-list, contains a non-string, or is an unrecognized combination | Inventory `invalid_action` input error; `input_status: invalid`; never PASS; the resource never disappears. |

These are specification cases only. No evaluator, OPA policy, Terraform plan or
canonical fixture memory is created or executed here.
