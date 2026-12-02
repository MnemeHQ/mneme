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
| R15 | A binding is duplicated for one decision | `binding_status: duplicate`; no verified PASS. |
| R16 | A binding ID is reused across decisions | `duplicate`; no verified PASS. |
| R17 | A binding carries a stale policy digest | `stale`; no verified PASS. |
| R18 | A binding's canonical decision is inactive | `inactive`; no verified PASS. |
| R19 | A binding substitutes another decision's version or entrypoint, or the wrapper document differs from the manifest | `invalid`; no verified PASS. |
| R20 | Decision content or `dver-` identity is tampered in the canonical memory | `invalid`; no verified PASS. |
| R21 | Approval is missing, placeholder, agent-authored, non-durable or dated before the policy freeze | `unbound`/`invalid`; no verified PASS. |
| R22 | The binding set is unbound but an individual binding claims valid | Set-wide cap; no verified PASS. |
| R23 | An execution record uses a placeholder digest, omits `argv`/`cwd`/timestamps or claims `capture: hash_only` | `no_observation`; never `execution_observed`. |
| R24 | An execution record's argv, entrypoint, input/policy/OPA path or stdout decision differs from the expected invocation | Verification failure; `no_observation`. |
| R25 | The OPA binary, policy bundle, capabilities or exclusions differ from `experiment.lock.json` | Matrix aborts before OPA executes; no evidence run. |
| R26 | A fixture's bytes differ from `PROVENANCE.json`, or the provenance document/fixture-set digest differs from the config lock | Matrix aborts or classifies as rejected evidence; no PASS. |
| R27 | The capabilities file still exposes `http.send`, `net.lookup_ip_addr` or `opa.runtime` | Config-integrity failure; matrix aborts. |
| R28 | The final run lacks measured `docker --network none` DNS/TCP blocking | Final preconditions fail; no PASS summary is written. |
| R29 | The final run has no revision record, or the record revision differs from the expected revision | Final preconditions fail; no PASS; no observed-revision fallback. |
| R30 | The revision record attests a dirty worktree or untracked source | Final preconditions fail. |
| R31 | The execution snapshot digest differs from the revision record, or the snapshot is not mounted read-only | Final preconditions fail. |
| R32 | The external owner approval is missing, or names the wrong implementation revision, configuration-lock SHA-256, policy digest or decision tuple | Final binding is not approved; no PASS. |
| R33 | The configuration lock is regenerated after approval | Approval `config_lock_sha256` no longer matches; approval invalidated. |
| R34 | Owner approval evidence is placed inside the implementation snapshot | Final run blocked; approval must remain external. |

These are specification cases only. No evaluator, OPA policy, Terraform plan or
canonical fixture memory is created or executed here.
