# Evidence observation states

Phase 0 has two evidence states, and only one can ever support an execution
claim.

| State | Meaning | Permitted claim |
|---|---|---|
| `no_observation` | No qualifying direct execution record exists. The record is absent, synthesized, copied, post-hoc, or internally inconsistent. | None. Never `execution_observed`. |
| `execution_observed` | A pinned harness directly captured the OPA invocation and the capture passes every consistency check below. | `execution_observed` with partial binding. |

`relevant_enforcement_observed` is never a Phase 0 state.

## `no_observation`

Use `no_observation` when any of the following is true:

- no execution record exists;
- the record was authored, assembled or copied after the run rather than
  captured by the harness;
- `capture` is not exactly `direct`;
- the harness identity, argv, working directory or OPA identity is missing;
- the exact argv, entrypoint, input path, policy path or OPA path does not match
  the expected invocation;
- any digest field is missing, malformed or a placeholder (for example 64
  zeroes or a repeated character);
- the pre-execution input or policy digest is missing or does not match the
  bytes actually supplied;
- the decision output digest does not match the captured stdout/decision;
- the exit status, signal, stdout/stderr lengths or timestamps contradict the
  captured process result;
- the record claims a different input, policy entrypoint or policy digest from
  the one in the run;
- the record is otherwise fabricated, ambiguous or non-reproducible.

A hash, a copied `decision.json`, a policy text file, a screenshot or a
self-asserted JSON object is not an execution record. `no_observation` is a
terminal non-PASS state for the affected evaluation; it must not be promoted to
`execution_observed` by inference.

## `execution_observed` qualifying criteria

All of the following must hold for the **same** OPA invocation:

1. the harness is pinned by SHA-256;
2. the exact argv and working directory are recorded;
3. the input and policy bundle are hash-captured before OPA starts and match
   the bytes used;
4. the OPA binary or container is identity-pinned;
5. start and finish timestamps are recorded in UTC and are ordered;
6. exit status and signal are recorded;
7. stdout and stderr are captured with SHA-256 and byte lengths;
8. the decision output digest matches the captured decision bytes;
9. the decision schema and status are valid;
10. the run has no timeout, non-zero exit, signal or OPA built-in failure;
11. the record belongs to the decision whose evidence it supports: the
    entrypoint, input, policy bundle, output and verification result are that
    decision's own invocation, never a reused sibling invocation;
12. for a final run, the network isolation mode is `docker_network_none` and the
    live probe shows both DNS and TCP blocked.

An internally consistent invocation is not sufficient. If the decision document
is missing, malformed, has an unknown status such as `MAYBE`, or otherwise
violates the decision schema, the state is `no_observation` even though the raw
invocation and malformed output are retained for diagnosis.

The adapter must re-check these conditions independently. It may not trust a
`capture: direct` boolean or a hash alone. If any check fails, the state is
`no_observation`.

These checks establish consistency with the pinned offline harness, not
independent authentication of execution provenance. The harness and the record
are in the same trust domain; see the
[harness trust assumption](../harness/README.md#trust-assumption).

## Evidence fields

The evidence record carries:

```json
{
  "claim": "no_observation",
  "trust_assumption": "harness_local_not_independently_authenticated",
  "execution": {
    "capture": "absent",
    "reason": "no direct harness record"
  }
}
```

or, only for a qualifying run:

```json
{
  "claim": "execution_observed",
  "trust_assumption": "harness_local_not_independently_authenticated",
  "execution": {
    "capture": "direct",
    "harness_sha256": "...",
    "input_sha256_before": "...",
    "policy_bundle_sha256_before": "...",
    "opa_sha256": "...",
    "started_at": "...",
    "finished_at": "...",
    "exit_code": 0,
    "stdout_sha256": "...",
    "stderr_sha256": "...",
    "decision_sha256": "..."
  }
}
```

The `no_observation` state does not mean the policy returned PASS. It means the
experiment cannot establish that the policy was executed against the claimed
input.
