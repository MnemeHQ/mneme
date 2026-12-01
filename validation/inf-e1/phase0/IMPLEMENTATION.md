# Phase 0 implementation state

**Status:** Policy, harness, adapter and generated fixtures implemented.
Development matrix policy classifications match all 23 frozen cases. Final
PASS evidence is **not** claimed: the candidate decision/policy binding is
unbound pending owner approval.

## Toolchain

Pinned in [`toolchain.lock.json`](toolchain.lock.json):

- Terraform `1.17.2` (Windows amd64), SHA-256
  `2244b7a379ea8c4b224a2eab411b7288f41ef36316fca27ae4b51b1cf2a53024`;
- OPA `1.23.0` (Windows amd64), SHA-256
  `ceac79fc9f9ee73a27429e8f291f8841d6638768db2e93be2bab277f5fdfaf1c`;
- AWS provider `6.74.0`, SHA-256
  `97b47a55644fc2ca4f53d0e277f6d8d3a3bb7279734185740580aba7de28ff29`,
  lock-file SHA-256
  `1fe3953bd160a5b369c79001ea346fa31747c10d4b3e2c440a90d955332a6a2f`;
- plan JSON format `1.2`.

Terraform plans use `skip_credentials_validation`,
`skip_requesting_account_id`, `skip_metadata_api_check`, dummy static
credentials, `-refresh=false`, and no AWS API call. No apply or cloud resource
was created. Update/delete plans use synthetic fixture state under
`terraform/states/`; that state is not cloud state.

## Artifacts

| Path | Purpose |
|---|---|
| `terraform/` | pinned plan module, fixture state and generators |
| `fixtures/` | generated and synthetic plan JSON, provenance and exclusions |
| `policy/inf_e1.rego` | OPA policy with three wrapper entrypoints |
| `harness/run_opa.py` | direct execution capture |
| `adapter/adapter.py` | inventory, coverage, applicability and evidence |
| `run_matrix.py` | frozen 23-case matrix runner |
| `fixture-memory/project_memory.json` | isolated canonical decision versions |
| `policy/bindings/candidate.json` | unbound candidate decision/policy binding |

## Policy digest and binding

Current policy digest (`sha256`, `.rego` files only):

```text
6e4f7616186bc7506fe66c0df1ac03d73e96867bd48dbe3a1359b118541016ce
```

Candidate decision versions:

| Decision | Version |
|---|---|
| INF-001 | `dver-84c87cde38c20ab2669cdaa56d4f61e0` |
| INF-002 | `dver-d073c2bc3c4dbde4372cff4ff6e8a11d` |
| INF-003 | `dver-7e230c574824d5c00bdfb64e6b203483` |

The candidate binding has null approval fields and `status: unbound`. It is not
authorization. A named owner must approve the exact tuple before a final
PASS-producing matrix run. Any change to the policy digest or a decision
version invalidates the candidate.

## Development matrix

Command used (development only; no final evidence claim):

```text
python validation/inf-e1/phase0/run_matrix.py \
  --opa <pinned-opa> \
  --output <temp-dir> \
  --development
```

Result: all 23 cases match the frozen expected final classification in
development mode. Policy classifications match the expected policy outcome for
the PASS/BLOCK/UNEVALUATED cases; binding-dependent negatives are reported in
the final column. Because the binding is unbound, PASS rows are reported as
`NO_VERIFIED_PASS` in the final column.

| Final classification | Cases |
|---|---|
| PASS policy result, final NO_VERIFIED_PASS until approval | P1, U2, U4 |
| BLOCK | N1-N6, E1a, U1, U3, U5 |
| UNEVALUATED | E1b, E2, E3, E4, E5, E9, E10, U6 |
| NO_VERIFIED_PASS | E6 |
| REJECT_EVIDENCE | E7 |

No Terraform apply, cloud provisioning, CI integration, Core runtime/ADR/CI
change, Phase 1-3 work, or merge was performed. E0 remains unresolved.

## Known limitations

- OPA runs as a pinned local process; the host process is not network-sandboxed
  in this development run. The policy uses no network built-ins, and the
  execution record states `network_isolation: not_enforced_by_harness`.
- Update/delete plans use synthetic fixture state, not observed cloud state.
- The development matrix is not final evidence. PASS rows remain
  `NO_VERIFIED_PASS` until the binding is approved.
- Terraform is BUSL-1.1 licensed; it is used locally for the experiment and is
  not distributed in this repository.
