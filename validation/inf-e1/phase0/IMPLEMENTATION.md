# Phase 0 implementation state

**Status:** Implementation corrected after independent review. Development and
regression execution pass. Final PASS evidence is **not** claimed and the final
acceptance matrix has **not** been run: the candidate decision/policy binding is
unbound pending owner approval.

The independent review's blocking findings B1-B6 are addressed in this tree:

| Finding | Correction |
|---|---|
| B1 matrix integrity | E5/E6/E7/E9/E10 are now genuine fault injections through the production harness, binding, provenance and execution-verification paths. The runner never assigns their classifications. |
| B2 binding authority | The binding validator resolves the effective canonical decision from the Decision Index, recomputes content/version identity, recomputes the deterministic binding ID, requires the exact manifest entrypoint and policy digest, validates the approval reference and rejects duplicate, stale, malformed, inactive and substituted bindings. |
| B3 evidence attribution | Each decision's evidence carries its own OPA invocation, entrypoint, input hash, output hash, verification result, coverage and verified outcome. Raw policy status is separate from the verified policy status and the final classification. |
| B4 config/toolchain integrity | The config lock pins the policy bundle, entrypoint manifest, OPA capabilities, exclusions manifest, fixture provenance, toolchain lock, canonical decision memory and frozen expectations. Approved OPA/Terraform/provider hashes and every fixture provenance hash are enforced at execution time. |
| B5 fail-closed execution | No execution-validity or subject defaults remain. Placeholder digests, missing fields, wrong argv/entrypoint/paths, hash mismatches, non-zero exits, signals, unordered timestamps and stdout/decision mismatches are rejected. Negative regression tests exercise the real verifier. |
| B6 offline isolation | The final path is pinned `linux/amd64` OPA in `docker --network none`, with a measured DNS/TCP probe inside the same container. Native Windows execution records `native_unverified` and cannot produce final evidence. |

## Toolchain

Pinned in [`toolchain.lock.json`](toolchain.lock.json):

- Terraform `1.17.2` (Windows amd64), archive SHA-256
  `2244b7a379ea8c4b224a2eab411b7288f41ef36316fca27ae4b51b1cf2a53024`,
  binary SHA-256
  `8d2fb22f4c9008375535daf61fb5fd906355539d8e41d637c68651a0fdd9cf2f`;
- OPA `1.23.0`, Windows amd64 SHA-256
  `ceac79fc9f9ee73a27429e8f291f8841d6638768db2e93be2bab277f5fdfaf1c`,
  linux amd64 SHA-256
  `e017efe78c61f66c2a242b8493ddad9a94dd704d839cb806a857d7cdfed41ee5`;
- AWS provider `6.74.0`, archive SHA-256
  `97b47a55644fc2ca4f53d0e277f6d8d3a3bb7279734185740580aba7de28ff29`,
  lock-file SHA-256
  `1fe3953bd160a5b369c79001ea346fa31747c10d4b3e2c440a90d955332a6a2f`;
- final isolation image `python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016`,
  network mode `none`;
- plan JSON format `1.2`.

The Windows and Linux OPA binaries are the same OPA `1.23.0` release. The final
experiment uses the Linux binary inside the pinned container so that OS-level
network isolation is real and measurable. This does not change the approved
decision/policy binding tuple or the policy digest.

Terraform plans use `skip_credentials_validation`, `skip_requesting_account_id`,
`skip_metadata_api_check`, dummy static credentials, `-refresh=false`, and no
AWS API call. No apply or cloud resource was created. Update/delete plans use
synthetic fixture state under `terraform/states/`; that state is not cloud state.

## Configuration lock

[`experiment.lock.json`](experiment.lock.json) pins every evaluation-affecting
input:

- policy `.rego` bundle digest;
- entrypoint manifest;
- restricted OPA capabilities;
- inventory exclusions;
- fixture provenance document and fixture-set digest;
- toolchain lock;
- canonical fixture-memory document;
- frozen `EXPECTATIONS.json` (byte-identical);
- policy freeze timestamp and expected subject repository/base SHA;
- isolation image, network mode and Linux OPA hash.

The matrix aborts before executing OPA if any pinned input differs, if the OPA
binary is not the approved build, if the provider lock file differs, if any
fixture's bytes differ from `PROVENANCE.json`, or if the capabilities file still
exposes `http.send`, `net.lookup_ip_addr` or `opa.runtime`.

## Artifacts

| Path | Purpose |
|---|---|
| `terraform/` | pinned plan module, fixture state and generators |
| `fixtures/` | generated and synthetic plan JSON, provenance and exclusions |
| `policy/inf_e1.rego` | OPA policy with three wrapper entrypoints |
| `policy/policy-manifest.json` | exact decision-to-entrypoint/document map |
| `policy/capabilities.json` | restricted OPA capabilities without network/env built-ins |
| `harness/run_opa.py` | direct execution capture with pre-execution hash enforcement |
| `harness/netprobe.py` | standalone DNS/TCP isolation probe |
| `harness/isolated.py` | measured `docker --network none` matrix wrapper |
| `adapter/adapter.py` | inventory, coverage, applicability, strict verification and evidence |
| `adapter/binding.py` | canonical Decision Index resolution and binding validation |
| `adapter/integrity.py` | toolchain, config-lock, capabilities and provenance enforcement |
| `adapter/isolation.py` | isolation record verification and live probe |
| `run_matrix.py` | frozen 23-case matrix runner with genuine fault injection |
| `fixture-memory/project_memory.json` | isolated canonical decision versions |
| `policy/bindings/candidate.json` | unbound candidate decision/policy binding |
| `experiment.lock.json` | approved evaluation-input lock (not an approval) |

## Policy digest and binding

Current policy digest (`sha256`, `.rego` files only) is unchanged:

```text
6e4f7616186bc7506fe66c0df1ac03d73e96867bd48dbe3a1359b118541016ce
```

Candidate decision versions are unchanged:

| Decision | Version |
|---|---|
| INF-001 | `dver-84c87cde38c20ab2669cdaa56d4f61e0` |
| INF-002 | `dver-d073c2bc3c4dbde4372cff4ff6e8a11d` |
| INF-003 | `dver-7e230c574824d5c00bdfb64e6b203483` |

The candidate binding has null approval fields and `status: unbound`. It is not
authorization. A named owner must approve the exact tuple before a final
PASS-producing matrix run. Any change to the policy digest or a decision
version invalidates the candidate. The binding validator additionally rejects
duplicate, stale, malformed, inactive, approval-before-policy-freeze and
substituted bindings.

## Genuine fault injection

| Case | Injection | Production path | Observed result |
|---|---|---|---|
| E5 | Undefined OPA entrypoint; malformed wrapper returning `status: MAYBE` | harness capture → decision-document validator | `MISSING` / `MALFORMED` → `UNEVALUATED` |
| E6 | Removed INF-002 binding; inactive INF-002; INF-002 pointed at INF-001's active version with a recomputed binding ID | canonical Decision Index resolution and binding validation | `missing` / `inactive` / `invalid` → `NO_VERIFIED_PASS` |
| E7 | Expected/observed subject head mismatch; stale plan bytes | subject gate; fixture-provenance hash verification | `REJECT_EVIDENCE` |
| E9 | Correct hashes with `capture: hash_only` and no direct invocation fields | execution verifier | `no_observation` → `UNEVALUATED` |
| E10 | Tampered input, policy bundle, OPA binary and 64-zero placeholder hashes | execution verifier | `no_observation` → `UNEVALUATED` |

The runner selects the injected input only. Classification is returned by
`run_matrix`'s production pipeline (`validate_policy_document`,
`load_binding_set`, `verify_fixture_provenance`, `verify_execution`,
`classify`), and each evidence record carries a `fault_injection` block and the
rejected verification detail.

## Development and regression results

Native Windows development run (not final evidence; no OS network isolation):

```text
python validation/inf-e1/phase0/run_matrix.py --development \
  --opa <pinned-windows-opa> \
  --terraform <pinned-terraform> \
  --output <temp-dir>
```

Result: 23/23 development rows match. Final development classifications are
10 BLOCK, 8 UNEVALUATED, 4 NO_VERIFIED_PASS (P1, U2, U4 and E6) and 1
REJECT_EVIDENCE (E7). Raw policy PASS also occurs for E7/E9/E10, but those rows
are gated to REJECT_EVIDENCE/UNEVALUATED by the subject and execution checks.
`phase0_pass` is `false`; `final_eligible` is `false`.

Measured isolated development run:

```text
python validation/inf-e1/phase0/harness/isolated.py --development \
  --opa-linux <pinned-linux-opa> \
  --terraform <pinned-terraform> \
  --provider-zip <pinned-provider-archive> \
  --expected-head <head-sha> \
  --output <temp-dir>
```

Result: 23/23 development rows match inside `docker --network none`;
`isolation.mode=docker_network_none`, `isolation.verified=true`, and the live
probe inside the experiment container returned
`dns=blocked:gaierror`, `tcp=blocked:OSError`. The subject head was `verified`
against the supplied head SHA. `phase0_pass` remains `false` because the binding
is unbound. A separate positive-control probe under `--network bridge` resolved
DNS and connected to TCP 443, demonstrating the probe detects reachability.

Regression tests:

```text
python -m pytest validation/inf-e1/phase0/adapter/tests -q
```

Result at the current implementation: `67 passed`. The tests exercise the real
binding validator, execution verifier, config/toolchain/provenance checks, the
23-case matrix fault injections and the final-mode fail-closed gate.

Final-mode fail-closed check: a `--final` invocation with the isolation record
and approved toolchain hashes present still exits `2` before running the matrix,
because `binding set status is 'unbound'`. No `summary.json` is written and no
PASS is claimed.

## Known limitations

- Native Windows execution cannot enforce OS-level network isolation without
  administrator firewall changes. Native runs record
  `network_isolation: native_unverified` and cannot produce final evidence.
  The supported final mechanism is the measured Docker `--network none` wrapper.
- The final acceptance matrix has not been run. The candidate binding is
  unbound and the owner has not approved the exact tuple.
- Update/delete plans use synthetic fixture state, not observed cloud state.
- Terraform is BUSL-1.1 licensed; it is used locally for the experiment and is
  not distributed in this repository.
- E0 remains unresolved. This implementation does not satisfy E0 or claim an E1
  go-ahead.

No Terraform apply, cloud provisioning, CI integration, Core runtime/ADR/CI
change, Phase 1-3 work, or merge was performed.
