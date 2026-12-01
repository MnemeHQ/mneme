# Candidate decision/policy bindings

`candidate.json` records the exact decision versions from the isolated fixture
memory and the current policy-bundle digest. It is **unbound**: the approval
fields are null and `status` is `unbound`.

This file is not authorization. A named human owner must approve the exact
tuple for each decision before a PASS-producing Phase 0 matrix run. The owner
approval reference and timestamp must be added, and the status changed to
`valid`. Any change to a decision version or the policy digest invalidates the
candidate and requires a new approval.

The fixture memory is under `../fixture-memory/project_memory.json`. It is
experiment-local and not Core authority.
