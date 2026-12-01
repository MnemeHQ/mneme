# Pinned offline harness contract (not implemented yet)

Phase 0 requires a small, pinned harness that invokes OPA and captures the
execution **directly**. Hashes written after the fact are not execution
evidence. This directory contains the contract only; no harness is executable
in this skeleton.

## Inputs

- one reduced/frozen plan JSON fixture, with an explicit provenance class:
  `toolchain_generated` or `synthetic_fault_injection`;
- one pinned OPA binary or container image;
- one pinned policy bundle;
- one expected decision entrypoint;
- a fresh, empty working directory;
- no network, no cloud credentials, no user secrets.

The harness must reject a missing or ambiguous plan provenance class. A
synthetic fault-injection fixture may be evaluated, but its evidence must not
claim that a genuine Terraform plan had that shape.

## Direct execution record

The harness writes an `execution.json` alongside the decision output. It must
contain:

```json
{
  "capture": "direct",
  "harness_sha256": "...",
  "argv": ["opa", "eval", "--format=json", "..."],
  "cwd": "...",
  "input_path": "...",
  "input_sha256_before": "...",
  "policy_bundle_path": "...",
  "policy_bundle_sha256_before": "...",
  "opa_sha256": "...",
  "started_at": "...",
  "finished_at": "...",
  "exit_code": 0,
  "signal": null,
  "stdout_sha256": "...",
  "stdout_bytes": 0,
  "stderr_sha256": "...",
  "stderr_bytes": 0,
  "decision_sha256": "..."
}
```

The harness must compute the input and policy hashes **before** starting OPA,
and the stdout/stderr/decision hashes from the captured bytes. It must not
accept a separately authored log as a substitute.

## Trust assumption

Phase 0 has **no independent authentication of execution provenance**. The
harness, OPA binary, policy bundle, inputs and adapter all live in the same
experiment trust domain, pinned by the owner. A direct record establishes only
that the pinned harness captured a process invocation whose bytes are internally
consistent.

It does **not** prove:

- that the process ran on a particular host, account or time;
- that the harness binary was not substituted or modified;
- that a third party observed the execution;
- that a compromised or fabricated harness could not produce a consistent
  record;
- that the run is suitable for CI, production or external assurance.

Hashes detect later byte changes relative to the pinned harness. Internally
consistent hashes are **not** independent authentication of execution
provenance. They are not a signature, transparency log, hardware attestation or
independent witness. The only Phase 0 mitigation is independent review and
recomputation from the stored inputs and policy; that still cannot prove the
original execution occurred. Accordingly, `execution_observed` is a
harness-local claim, not independently authenticated provenance.

## Invariants

- `capture` is `direct`; absent, fabricated or inconsistent capture is
  `no_observation`, never `execution_observed`.
- The plan provenance class is recorded; synthetic fixtures are never described
  as genuine Terraform output.
- The process runs with no network access.
- The input and policy paths are resolved inside the gate-owned fixture root.
- OPA is invoked with an exact argv and a timeout.
- A non-zero exit, timeout, signal, empty stdout or malformed decision is
  `UNEVALUATED`; an absent or inconsistent execution record is
  `no_observation`.
- The harness does not execute Terraform and does not generate plans.
- The harness does not write `.mneme/` or any Core runtime state.

See [`../evidence/OBSERVATION_STATES.md`](../evidence/OBSERVATION_STATES.md).

## Outputs

- `execution.json` — direct execution record;
- `decision.json` — the OPA decision object;
- `stdout.txt` / `stderr.txt` — raw captured streams, retained only in the
  experiment evidence location;
- `evidence.json` — adapter-produced `mneme.inf-e1.evidence/v0`.

Raw plan JSON must not be published as evidence. The adapter may publish
normalized facts and hashes only.
