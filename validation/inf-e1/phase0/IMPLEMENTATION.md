# Phase 0 implementation state

**Status:** Implementation corrected after independent review, including the
R1 repository-revision and R2 owner-approval trust-boundary follow-ups.
Development and targeted regression execution pass. Final PASS evidence is
**not** claimed and the final acceptance matrix has **not** been run: the
candidate decision/policy binding is still unbound and no owner approval has
been supplied.

The independent review's blocking findings B1-B6 are addressed in this tree:

| Finding | Correction |
|---|---|
| B1 matrix integrity | E5/E6/E7/E9/E10 are now genuine fault injections through the production harness, binding, provenance and execution-verification paths. The runner never assigns their classifications. |
| B2 binding authority | The binding validator resolves the effective canonical decision from the Decision Index, recomputes content/version identity, recomputes the deterministic binding ID, requires the exact manifest entrypoint and policy digest, validates the approval reference and rejects duplicate, stale, malformed, inactive and substituted bindings. |
| B3 evidence attribution | Each decision's evidence carries its own OPA invocation, entrypoint, input hash, output hash, verification result, coverage and verified outcome. Raw policy status is separate from the verified policy status and the final classification. |
| B4 config/toolchain integrity | The config lock pins the policy bundle, entrypoint manifest, OPA capabilities, exclusions manifest, fixture provenance, toolchain lock, canonical decision memory and frozen expectations. Approved OPA/Terraform/provider hashes and every fixture provenance hash are enforced at execution time. |
| B5 fail-closed execution | No execution-validity or subject defaults remain. Placeholder digests, missing fields, wrong argv/entrypoint/paths, hash mismatches, non-zero exits, signals, unordered timestamps and stdout/decision mismatches are rejected. Negative regression tests exercise the real verifier. |
| B6 offline isolation | The final path is pinned `linux/amd64` OPA in `docker --network none`, with a measured DNS/TCP probe inside the same container. Native Windows execution records `native_unverified` and cannot produce final evidence. |

The follow-up trust-boundary review's R1-R2 findings are also addressed:

| Finding | Correction |
|---|---|
| R1 repository revision | The fallback from expected to observed revision is removed. The isolated wrapper independently verifies `HEAD` and a clean worktree, creates a tracked-files-only snapshot from that exact revision, records its SHA-256, and mounts it read-only. The matrix verifies the revision record, snapshot digest, clean flag and read-only mount before final eligibility. Missing, mismatched or dirty evidence blocks final eligibility. |
| R2 approval trust anchor | An external owner-approval document must name the exact implementation revision, `experiment.lock.json` SHA-256, policy digest and the three canonical decision/version/entrypoint tuples. The committed candidate stays `unbound`; a valid external approval is transformed into a derived binding set for the final run. A changed config input or regenerated lock invalidates the approval. Approval evidence is mounted separately from the implementation snapshot. Structural validation and independently reviewed human approval are reported as separate fields. |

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
| `adapter/revision.py` | clean-revision verification, snapshot creation and digest binding |
| `adapter/approval.py` | external owner-approval validation and derived binding set |
| `run_matrix.py` | frozen 23-case matrix runner with genuine fault injection and final gates |
| `fixture-memory/project_memory.json` | isolated canonical decision versions |
| `policy/bindings/candidate.json` | unbound candidate decision/policy binding |
| `experiment.lock.json` | approved evaluation-input lock (not an approval) |

## Repository revision and execution snapshot

The final run does not trust a caller-supplied observed revision. The isolated
wrapper runs `git rev-parse HEAD` and `git status --porcelain
--untracked-files=all` on the host, requires the expected full 40-hex revision
and a clean worktree, and creates a tracked-files-only snapshot with
`git archive` from that exact revision. The snapshot is mounted read-only at
`/experiment`; the wrapper records the revision, clean flag, commit timestamp
and snapshot SHA-256. The matrix recomputes the snapshot digest, requires the
read-only mount (`/proc/self/mountinfo`) and rejects missing, mismatched, dirty
or digest-mismatched records. A development run without a revision record is
`unverified`, never silently promoted to the expected revision.

## Owner approval trust anchor

The final run requires an **external** owner-approval document, mounted
separately from the implementation snapshot. It must contain:

```json
{
  "schema": "mneme.inf-e1.owner-approval/v0",
  "phase": 0,
  "status": "approved",
  "implementation_revision": "<40-hex reviewed revision>",
  "config_lock_sha256": "<sha256 of experiment.lock.json>",
  "policy_digest": "6e4f7616186bc7506fe66c0df1ac03d73e96867bd48dbe3a1359b118541016ce",
  "bindings": [
    {
      "decision_id": "INF-001",
      "decision_version_id": "dver-84c87cde38c20ab2669cdaa56d4f61e0",
      "external_policy_entrypoint": "inf_e1/admin_ingress/decision"
    },
    {
      "decision_id": "INF-002",
      "decision_version_id": "dver-d073c2bc3c4dbde4372cff4ff6e8a11d",
      "external_policy_entrypoint": "inf_e1/database_ingress/decision"
    },
    {
      "decision_id": "INF-003",
      "decision_version_id": "dver-7e230c574824d5c00bdfb64e6b203483",
      "external_policy_entrypoint": "inf_e1/unrestricted_egress/decision"
    }
  ],
  "approval": {
    "approved_by": "<named human owner>",
    "approved_at": "<RFC 3339 UTC, after the revision commit>",
    "approval_reference": "<durable review reference>"
  }
}
```

The committed candidate binding is never rewritten by this document. The
matrix validates the external approval against the candidate tuple and current
configuration lock, then derives an in-memory/output binding set for that run.
Changing an approved policy/config input or regenerating `experiment.lock.json`
changes the lock digest and invalidates the approval. The approval document
must be outside the snapshot; an approval path inside the snapshot is rejected.
The tool validates structure and consistency only; the reviewer must separately
confirm that the named human actually approved the tuple. Evidence records
`human_approval_source: external_document` and
`human_approval_authenticated: false`.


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
authorization. A named owner must approve the external tuple
`(implementation_revision, experiment.lock.json SHA-256, policy_digest,
INF-001/002/003 decision_version_id + external_policy_entrypoint)` before a
final PASS-producing matrix run. The current configuration-lock digest is
`2cadff9080c99ade50e7cb0222d531a7ab4de218f455396fb62aaa271b108121`.
Any change to the policy digest, a decision version or a pinned configuration
input invalidates the candidate and the external approval. The binding
validator additionally rejects duplicate, stale, malformed, inactive,
approval-before-policy-freeze and substituted bindings.

## Genuine fault injection

| Case | Injection | Production path | Observed result |
|---|---|---|---|
| E5 | Undefined OPA entrypoint; malformed wrapper returning `status: MAYBE` | harness capture → decision-document validator | `MISSING` / `MALFORMED` → `UNEVALUATED` |
| E6 | In final mode, the derived owner-approved binding set is the baseline; remove INF-002, mark it inactive, or point it at INF-001's active version with a recomputed binding ID | canonical Decision Index resolution and binding validation | baseline valid; injected `missing` / `inactive` / `invalid` independently rejects INF-002 while INF-001/INF-003 remain valid → `NO_VERIFIED_PASS` |
| E7 | Revision record for a different revision; stale plan bytes | revision verification; fixture-provenance hash verification | `REJECT_EVIDENCE` |
| E9 | Correct hashes with `capture: hash_only` and no direct invocation fields | execution verifier | `no_observation` → `UNEVALUATED` |
| E10 | Tampered input, policy bundle, OPA binary and 64-zero placeholder hashes | execution verifier | `no_observation` → `UNEVALUATED` |

The runner selects the injected input only. Classification is returned by
`run_matrix`'s production pipeline (`validate_policy_document`,
`load_binding_set`, `verify_fixture_provenance`, `verify_execution`,
`classify`), and each evidence record carries a `fault_injection` block and the
rejected verification detail.

## Post-archive-review correction

The independent archive review found one observation-state defect in the
original `619d1e7b` archive: the malformed E5 decision records had a valid raw
invocation but an invalid decision schema/status, and therefore must not claim
`execution_observed`.

This correction:

- makes `verify_execution` require a structurally valid decision document and a
  valid decision status before `execution_observed`;
- records the malformed E5 documents under `policy_outcome.raw_document` so the
  raw invocation and malformed output remain available for diagnosis;
- preserves the E5 `UNEVALUATED` classification;
- adds regression coverage for all three malformed E5 decisions.

The original archive and its hashes are unchanged. No final acceptance matrix
was rerun and no evidence was regenerated.

Latency reporting is also corrected: the raw packet contains **90**
`execution.json` invocations totalling **6.117069 s** with a mean of
**67.967 ms**. The earlier report counted 87 timestamped evidence records and
excluded the three E9 presented `hash_only` records, which are deliberately
incomplete and have no invocation timestamps. Presented records are not raw
execution latency.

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
  --expected-revision <reviewed-head-sha> \
  --output <temp-dir>
```

Result: 23/23 development rows match inside `docker --network none` from the
read-only snapshot; `isolation.mode=docker_network_none`,
`isolation.verified=true`, the live probe returned DNS/TCP blocked, and the
revision record matched the snapshot digest and expected revision.
`phase0_pass` remains `false` because no external owner approval is supplied.
A separate positive-control probe under `--network bridge` resolved DNS and
connected to TCP 443, demonstrating the probe detects reachability.

Regression tests:

```text
python -m pytest validation/inf-e1/phase0/adapter/tests -q
```

Result at the current implementation: `98 passed`. The tests exercise the real
binding validator, revision/snapshot verifier, external owner-approval
validator, execution verifier, config/toolchain/provenance checks, the 23-case
matrix fault injections and the final-mode fail-closed gates.

Final-mode fail-closed check: a `--final` invocation without a verified revision
record, without the external owner approval, or while the candidate binding is
unbound exits `2` before running the matrix. No `summary.json` is written and no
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
