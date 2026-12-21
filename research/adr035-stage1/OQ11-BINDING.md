# OQ-11 binding: derived finding fields to `mneme.check/v1`

Pinned `mneme 0.12.0` (`mneme/cli.py::_check_payload`). One derived finding is produced per element of `violations[]`, in emitted order,
only for `TRUSTED_COMPLETE` / `INCOMPLETE` observations (code: `observe.derive_finding`).

| Derived field (contract §4.2) | Payload source | Rule |
|---|---|---|
| `index` | position in `violations` | |
| `payload_pointer` | `/violations/<index>` | pointer into `payload_canonical` |
| `finding_kind` | `violations[i].kind` | `typed_rule` → `TYPED`; `constraint` → `LEGACY_CONSTRAINT`; `anti_pattern` → `LEGACY_ANTI_PATTERN`; anything else or absent → `UNDETERMINED` |
| `decision_id` | `violations[i].decision_id` | string kept; a non-string value becomes `""` (malformed) |
| `typed_rule_identity` | `violations[i].rule_id` | same coercion; `null` for legacy findings (payload reports `null`). Never read from `decision_version_id` |
| `rule_type` | `violations[i].rule_type` | same coercion; `null` when absent/null |
| `legacy_field` | none | The payload has no separate legacy field. It is always `null`; the legacy kind is established from `kind` (the generic `attribute()` accepts this, fixtures AL-02/AL-04) |
| `rule_string` | `violations[i].rule` | legacy kinds and `UNDETERMINED` only; the exact string, never normalized. `null` for typed findings |
| `trigger` | `violations[i].trigger` | never substituted or normalized |
| `severity` | `violations[i].severity` | `WARN` / `FAIL` |
| `matcher_status` | `violations[i].numeric.matcher_status` | `null` when no `numeric` record |
| `attribution`, `attribution_reason` | generic `attribute(finding, key)` | key = mapping `attribution` plus mapping `rule_type`; the aggregate verdict is never used |

Other bindings:

* Observation class: the shipped `assess_verdict(stdout, rc, "strict", expected_input=…)`; `expected_input` = `input` for `PRE`/`STOP`, `source_file` for `AUDIT`.
  `evaluation_complete` = `payload.get("evaluation_complete", True)` (the shipped default).
* `evaluation.incomplete_records`: `applicability[i]` with `outcome == "UNKNOWN"` (kind `APPLICABILITY_UNKNOWN`, reason `reason`) and the records returned
  by the shipped `matcher_incomplete_records` (kind `MATCHER_<status>`, reason `primary_reason`).
* Execution-metadata positions inside the payload (§7.3), the complete list: `/subject/source_path` and `/subject/memory_path`
  (run-root path → `<RUN_ROOT>`, recorded in `substitutions_applied`). All other payload values are behaviour and are never touched.
  The `subject` record also holds `runtime`, `surface_version` and `subject_sha256`; these are stable for a fixed pin and stay in the comparison.
* Applicability agreement for O2: `applicability[]` item whose `rule_id` equals the mapping's `tool_rule_id` and `outcome == "APPLIED"`.
* Recognized violation: any finding (every `violations[]` element accepted by the shipped validator has severity `WARN` or `FAIL`).
