# INF-E1 OpenTofu producer adapter (OT2)

**Status:** OT2.1 implementation only. No genuine OpenTofu plan generation, OPA evaluation, acceptance matrix or full regression execution is authorized. The experiment stops at H2.

**Authorization:** bounded OT2.1 implementation exception recorded at [MnemeHQ/mneme-enterprise#32 comment 7357079230](https://github.com/MnemeHQ/mneme-enterprise/issues/32#issuecomment-7357079230). E0 remains unresolved and OT1 execution authorization is not inherited.

**Scope:** experiment-local OpenTofu producer compatibility for the frozen INF-E1 decisions, policy and evidence model. It does not change Core, ADRs, canonical memory, Phase 0, Phase 1, workflows or Kubernetes.

## Non-claims

- No production enforcement.
- No `relevant_enforcement_observed`.
- No canonical Mneme `rule_id` for the external OPA control.
- No whole-firewall, deployed-state, apply-blocking, CI or human-authorization claim.
- No unconditional OpenTofu compatibility PASS.
- E0 remains unresolved.

## Layout

```text
producer/opentofu.py       producer recognition and envelope validation
adapter_ot/inventory.py    mode-aware inventory, configured/prior-state cross-checks
adapter_ot/schemas.py      strict per-record schemas (H02/H12)
adapter_ot/pipeline.py     pure evaluation pipeline
adapter_ot/classify.py     fail-closed OT classification
adapter_ot/integrity_ot.py toolchain/config/fixture-provenance integrity
adapter_ot/generation.py   A7 generation evidence
adapter_ot/evidence.py     OT evidence record
adapter_ot/verify.py       hardened verifier H01-H12
adapter_ot/approval_ot.py  OT external owner approval
adapter_ot/subject.py      byte-bound subject derivation
adapter_ot/case_eval.py    multi-decision aggregation
harness/verify_cli.py      supervised verifier process
harness/supervise.py       outer step supervisor
harness/attest.py          non-circular attestation binder
orchestration.py           OT2.2 supervised execution path
run_matrix_ot.py           23-row artifact runner
run_regressions_ot.py      33-row artifact runner
freeze_ot.py               freeze manifest and external receipt
fixtures/                  generation scripts, overrides, provenance template
fixtures/container_eval.py read-only container evaluation boundary
tests/                     unit, negative and synthetic end-to-end tests
```

## Reuse

The Phase 0 identity, binding, revision, isolation, policy-document, coverage and applicability functions are imported read-only and pinned by SHA-256 in `experiment.lock.json`. The Phase 0 OPA harness is reused byte-identically (`8747e25c…`). No Phase 0 file is copied or edited.

## Frozen contracts

- E4-OT: `errored: true` mutation of a genuine OpenTofu base plan; `synthetic_fault_injection`; expected `UNEVALUATED`; never eligible for PASS.
- E2/E3: genuine generated OpenTofu provenance. The only approved generation change is a `required_version` override from Terraform 1.17.2 to OpenTofu 1.13.11 and an explicit `registry.terraform.io/hashicorp/aws = 6.74.0` provider entry, preserving the approved provider identity.
- Producer recognition requires the declared profile, pinned binary hash, version command and envelope. Plan JSON alone is insufficient.
- The OPA process exit and the harness exit are separate facts.
- `canonical_binding_entrypoint` and `executable_opa_query` are separate fields everywhere.
- `writes_outside_output_dir` is `not_instrumented` with explicit owner acceptance; mount enforcement is not a syscall audit.
- Network attempts are explicitly unknown. Blocked connectivity is not an observed attempt.

## Execution boundary

`run_matrix_ot.py` and `run_regressions_ot.py` consume prepared OT2.2 artifacts. They do not execute OpenTofu or OPA. Genuine fixture generation is in `fixtures/generate_fixtures_ot.py` and is not invoked in OT2.1.

H2 requires separate owner authorization naming the exact implementation revision, config lock, policy digest and decision tuples.
