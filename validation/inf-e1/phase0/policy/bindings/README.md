# Candidate decision/policy bindings

`candidate.json` records the exact decision versions from the isolated fixture
memory and the current policy-bundle digest. It is **unbound**: the approval
fields are null and `status` is `unbound`.

This file is not authorization. A named human owner must approve the exact
tuple for each decision before a PASS-producing Phase 0 matrix run. The owner
approval reference and timestamp must be added, and the status changed to
`valid`. Any change to a decision version or the policy digest invalidates the
candidate and requires a new approval.

The validator recomputes each `binding_id` from the four-field tuple, resolves
the active decision and content identity from the canonical Decision Index,
requires the exact manifest entrypoint, and rejects duplicate, stale, malformed,
inactive or substituted bindings. A set-level `unbound`, `stale` or `invalid`
status caps every per-decision binding. See
[`../BINDING.md`](../BINDING.md).

A final run does not rewrite this file. It requires a separate external
owner-approval document naming the reviewed implementation revision,
`experiment.lock.json` SHA-256, policy digest and the three decision tuples.
That document is mounted outside the implementation snapshot; the candidate
remains `unbound`.

The fixture memory is under `../fixture-memory/project_memory.json`. It is
experiment-local and not Core authority.
