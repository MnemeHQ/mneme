# OT2.1 implementation state

**Status:** implementation complete to the H2 boundary. Not authorized for genuine fixture generation, OPA evaluation, acceptance-matrix execution or full regression execution.

**Repository base revision:** `504e8a0921a5e0d7e9101dbbe4c5d842fe5ab7f1`

**Effective specification:** `9c4fc48d277dece89db8c989f0c538add321efdcf116fee654f57267443e1219`

**Canonical amended manifest:** `5549e2511aec85eb7df3758ae649614bbca9e7bb70b8a40f2fd7c5b68182585b`

**OT2-H01–H12 requirements:** `2d69836f5316d316b2b334f69bf65e920f4e72b414402ffce4d070822fdec1da`

## Implemented

- Producer recognition, envelope validation and provider identity.
- Mode-aware inventory for `managed`, `data`, `ephemeral`, unknown mode, `forget`, configured-disabled and prior-state-removed resources.
- Strict per-violation and per-coverage schemas, used as an explicit classification gate.
- Multi-decision evaluation with Phase 0 aggregation; P1 evaluates INF-001, INF-002 and INF-003.
- Matrix binding, configuration and subject status derived from the actual Phase 0 binding validator, OT config integrity and byte-bound subject checks.
- Generation evidence with A7 booleans, per-step capture, plan→JSON provenance, timeout and write-limitation fields.
- Direct execution verifier with H01–H12 checks.
- Producer-specific external owner approval.
- Toolchain, config and fixture-provenance integrity.
- Outer supervisor and non-circular attestation binder.
- Supervised orchestration path producing the matrix context; no manually prepared result manifest is accepted as evidence.
- Hardened 33-regression runner with exact IDs, exact mandatory variants, per-variant fault evidence and derived aggregation.
- Fixture generation following the OT1 initialization split: approved lock, disposable writable init, pre/post equality, freeze, read-only evaluation and no init during evaluation.
- Freeze manifest and external receipt tooling.

## Frozen identities

| Item | Value |
|---|---|
| Policy digest | `6e4f7616186bc7506fe66c0df1ac03d73e96867bd48dbe3a1359b118541016ce` |
| Fixture memory | `b8a2d918f900e01250653b2f4cd29cd2dd785d54cdcadc273f8105c9d5716ba7` |
| INF-001 | `dver-84c87cde38c20ab2669cdaa56d4f61e0` |
| INF-002 | `dver-d073c2bc3c4dbde4372cff4ff6e8a11d` |
| INF-003 | `dver-7e230c574824d5c00bdfb64e6b203483` |
| INF-001 binding ID | `b0b26a3c09562bf3c134397e7221c21a33baa1f0da982814845bf36492e6b227` |
| Phase 0 OPA harness | `8747e25c59e3c610f01fad315acddfafa726c7e059007c552f0c1dcf9ba3146a` |
| Phase 0 reuse manifest | `2188f40cfaea056a53ac1a11bfde4dfdb6ebe4da8eae4efc71cc957923aeed4c` |

## Test results

- OT2 unit/synthetic suite: 153 passed.
- Reused Phase 0 tests that do not execute OPA: 80 passed.
- `test_matrix_faults.py` and `test_final_gates.py` were not run because they can execute the pinned OPA binary; that is an OT2.2 authorization dependency.
- Encoding check: OK.

## Regression predicates not demonstrable in OT2.1

| ID | Limitation |
|---|---|
| OT-R2.4 | Foreign-provenance and foreign-execution rejection are tested against Phase 0 `classify`/`verify_execution`. A genuine fresh execution observation requires OT2.2 OPA execution and is not claimed. `run_variant` re-executes OPA and is not used. |
| OT-R3.7 | The removed-block variant depends on OpenTofu emitting `prior_state`; it is implemented against that field and must be confirmed at OT2.2. |
| OT-R6.5 | The CLI/env predicate is implemented and unit-tested; full `tofu` behaviour is confirmed only at OT2.2. |
| OT-R6.6 | Provider-package presence and blocked connectivity are testable. An observed network attempt is not; `network_attempt_instrumentation` is `none` and `network_attempts_observed` is null. |

## Negative integration coverage

- Unbound/invalid binding derived from the real Phase 0 validator cannot PASS.
- Stale subject hashes cannot PASS.
- Strict schema failure cannot PASS.
- Missing INF-002 or INF-003 cannot aggregate PASS.
- Repeated regression IDs, missing results, unknown results and missing mandatory variants cannot satisfy closure.
- Initialization that replaces or discards the approved lock fails closed.
- End-to-end synthetic orchestration/verifier/attestation/matrix path reaches PASS, BLOCK and UNEVALUATED without manufacturing verification success.
- Mount-overlap regression test rejects writable output placed inside or around frozen inputs.
- Isolation requires measured negative and positive controls.
- Read-only container evaluation uses `--read-only` with read-only workspace mounts; no chmod fallback.
- H2-A uses a dedicated writable output sibling with mount-overlap assertions, measured write rejection, before/after input/provider hashes and an exact three-create P1 inventory assertion.
- Fixture-generation amendment: the OpenTofu overrides now explicitly declare `registry.terraform.io/hashicorp/aws = 6.74.0` so the approved provider identity is not normalized through registry.opentofu.org; `required_version = 1.13.11` is preserved.

## Known limitations at H2

- Fixture hashes in `fixtures/PROVENANCE.json` are null until OT2.2 generation.
- `experiment.lock.json` has `fixture_set_sha256: null` and `status: proposed_not_executable`.
- GENUINE OpenTofu plan generation and OPA evaluation remain unauthorized.
- R3.7 prior-state variant depends on OpenTofu emitting `prior_state`.
- R6.6 network-attempt observations remain uninstrumented.
- Independent validation and final closure are not performed.
