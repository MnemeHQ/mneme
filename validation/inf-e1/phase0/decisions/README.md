# Synthetic decision fixtures

These files are **experiment-local decision intent**, not Mneme authority and
not `.mneme/` memory. They exist so Phase 0 can pin the three proposed
constraints before a policy or fixture is evaluated.

`canonical_decision_version_id` and `canonical_rule_id` are `null` on purpose.
An external OPA policy is not an ADR-030 §7 rule. A Phase 0 run must either read
a real `decision_version_id` from a human-approved canonical fixture memory, or
report the decision binding as missing and fail closed. It must not fabricate a
`dver-` identifier or a Mneme `rule_id` from these files.
