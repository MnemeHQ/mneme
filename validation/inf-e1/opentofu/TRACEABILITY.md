# OT2 traceability matrix

**Scope:** OT2.1 implementation. No genuine execution is claimed.

## 23 acceptance rows

| ID | Expected | Implementation path | Test / gate |
|---|---|---|---|
| P1 | PASS | `case_eval` all three decisions + `pipeline` + `classify` | `test_case_eval.py` |
| N1 | BLOCK | policy document + `case_eval` | `test_case_eval.py`, policy unchanged |
| N2 | BLOCK | policy document + `classify` | policy unchanged |
| N3 | BLOCK | policy document + `classify` | policy unchanged |
| N4 | BLOCK | policy document + `classify` | policy unchanged |
| N5 | BLOCK | policy document + `classify` | policy unchanged |
| N6 | BLOCK | policy document + `classify` | policy unchanged |
| E1a | BLOCK | policy per-rule evaluation | policy unchanged |
| E1b | UNEVALUATED | policy aggregate-only egress | policy unchanged |
| E2 | UNEVALUATED | `toolchain_generated_opentofu` + override | `test_frozen_sets.py` |
| E3 | UNEVALUATED | `toolchain_generated_opentofu` + inline override | `test_frozen_sets.py` |
| E4-OT | UNEVALUATED | `fixtures/mutate_e4_ot.py`, `synthetic_fault_injection` | `test_frozen_sets.py` |
| E5 | UNEVALUATED | `verify` decision schema/status | `test_verify.py` |
| E6 | NO_VERIFIED_PASS | `binding.py` + `classify` | `test_pipeline.py` |
| E7 | REJECT_EVIDENCE | subject/provenance checks | `test_pipeline.py` |
| E9 | UNEVALUATED | `verify` capture/hash checks | `test_verify.py` |
| E10 | UNEVALUATED | `verify` hash checks | `test_verify.py` |
| U1 | BLOCK | policy update evaluation | policy unchanged |
| U2 | PASS | policy update evaluation | policy unchanged |
| U3 | BLOCK | policy description-update evaluation | policy unchanged |
| U4 | PASS | explicit delete coverage | `test_inventory.py` |
| U5 | BLOCK | replace create-side evaluation | policy unchanged |
| U6 | UNEVALUATED | `synthetic_skeleton`, non-evidence | `test_frozen_sets.py` |

## 33 regression subcases

| ID | Implementation path |
|---|---|
| OT-R1.1 | `producer.recognize_producer` / `validate_envelope` |
| OT-R1.2 | `producer.recognize_producer` missing/unrecognized |
| OT-R1.3 | `producer.TERRAFORM_ONLY_FIELDS` |
| OT-R2.1 | producer/profile mismatch |
| OT-R2.2 | producer/profile mismatch |
| OT-R2.3 | OT schema discriminator + `verify` |
| OT-R2.4 | Phase 0 `run_variant` boundary test; no invented consumer |
| OT-R2.5 | `approval_ot` schema/phase |
| OT-R2.6 | Phase 0 `validate_owner_approval` `phase == 0` |
| OT-R3.1 | `inventory.normalize_action` invalid |
| OT-R3.2 | `inventory.normalize_action` invalid |
| OT-R3.3 | `inventory` ephemeral mode |
| OT-R3.4 | `inventory` data mode |
| OT-R3.5 | exclusions manifest |
| OT-R3.6 | `inventory` invalid mode |
| OT-R3.7 | `inventory` configured-disabled / prior-state |
| OT-R4.1 | `producer` errored |
| OT-R4.2 | `producer` resource_changes |
| OT-R4.3 | `producer` resource_drift |
| OT-R4.4 | `verify` binary-plan hash |
| OT-R4.5 | `verify` show/JSON hash |
| OT-R4.6 | `verify.verify_plan_timestamp` | `test_environment_checks.py` |
| OT-R5.1 | `producer` format major |
| OT-R5.2 | `producer` format minor |
| OT-R5.3 | `producer` format missing/type |
| OT-R5.4 | policy incomplete + `schemas` |
| OT-R5.5 | policy `after_unknown` + `schemas` |
| OT-R6.1 | `producer.verify_provider_identity` |
| OT-R6.2 | `producer.verify_provider_identity` |
| OT-R6.3 | `integrity_ot.verify_toolchain_ot` |
| OT-R6.4 | `integrity_ot.verify_lock_equality` | `test_environment_checks.py` |
| OT-R6.5 | `integrity_ot.verify_cli_config` | `test_environment_checks.py` |
| OT-R6.6 | `integrity_ot.verify_provider_presence`; uninstrumented attempt semantics | `test_environment_checks.py` |

## OT2-H01–H12

| ID | Implementation | Test |
|---|---|---|
| H01 | `verify.py` explicit `decision_error` | `test_verify.py::test_non_null_decision_error_is_rejected` |
| H02 | `schemas.validate_policy_document` full records | `test_schemas.py` |
| H03 | `schemas.validate_step` + `harness/supervise.py` | `test_supervise.py` |
| H04 | `verify.py` recomputes `.rego` digest | `test_verify.py::test_policy_digest_is_recomputed` |
| H05 | `generation` + `supervise` timeout field; `verify` consistency | `test_verify.py::test_timeout_must_be_recorded` |
| H06 | `integrity_ot.GENERATED` + `classify.PROVENANCE_CLASS` | `test_pipeline.py` |
| H07 | `verify.py` re-extracts stdout decision | `test_verify.py::test_stdout_decision_must_match_capture` |
| H08 | `verify.py` explicit `probe.blocked` | `test_verify.py::test_probe_blocked_must_be_explicit` |
| H09 | `generation.a7_block` + `schemas.validate_generation` | `test_schemas.py` |
| H10 | `generation.writes_block` + owner acceptance | `test_schemas.py` |
| H11 | `generation.evaluation_block` + `verify` hashes | `test_schemas.py`, `test_verify.py` |
| H12 | `schemas.validate_binding_view` + `supervise.write_binding_view` | `test_schemas.py`, `test_supervise.py` |

## Integration corrections

| Correction | Implementation | Negative test |
|---|---|---|
| Derived matrix inputs | `run_matrix_ot.evaluate_context` derives binding, config and subject; strict schema gate | `test_matrix_derivations.py`, `test_case_eval.py` |
| Multi-decision | `adapter_ot.case_eval` evaluates every required decision and aggregates | `test_case_eval.py` |
| Regression hardening | exact IDs, mandatory variants, per-variant evidence, derived aggregation | `test_regression_validation.py` |
| OT1 generation mechanism | approved lock, writable init, pre/post equality, freeze, read-only eval | `test_generator.py` |
| Supervised orchestration | `orchestration.py`, `harness/verify_cli.py`, attestation-bound context | `test_orchestration.py` |
