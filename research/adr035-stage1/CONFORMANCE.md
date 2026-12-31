# CONFORMANCE: scorer harness against manifest-v1.1 and charter

Run: `python harness/run_hc.py --bundle bundle --mneme $(which mneme) --validator-python /opt/valenv/bin/python --out <dir>`
(run under `/opt/pinrt/bin/python`). Result: `HC-RESULTS.json`, 51/51 PASS
(HC-01..HC-32 and HC-P8-01..13 from contract §8, plus HC-X-01..06 integration checks I added).

| Requirement | Code | Tests |
|---|---|---|
| 1. Frozen inputs through interfaces only; schema + generic validator; refuse `pilot` kinds in HC mode and substitute kinds in pilot mode | `pipeline.load_inputs` (kind gate, schema check, `validate_generic.py validate` as its own process); `common.Validator` + `validator_shim.py` (validation interpreter only) | HC-X-04, HC-30 |
| 2. Exact §3.4 / charter §5 invocation (`--top 3`, strict, AUDIT with `--source-file`, no `--target-path`); run-root steps 1-7 of §3.2 | `observe.build_argv`, `observe.execute_case` | HC-12, HC-13, HC-15, HC-X-05, HC-X-06 |
| 3. Classes via the shipped `assess_verdict` (no competing parser) | `observe.classify_result` imports `mneme.integrations.claude_code.hook.assess_verdict` and `matcher_incomplete_records`; no fallback | HC-01..07, HC-14, HC-15, HC-X-01 |
| 4. Attribution before any simulated outcome; R7 handling | `observe.derive_finding`, `attribute_findings` (generic `attribute()` via shim), then `dispositions` | HC-08..11, HC-16..19, HC-X-02, HC-X-03 |
| 5. Separate streams and denominators (C1, §5a) | `metrics.authority`, `bucket`, `enforcement`, `false_block` (per stream) | HC-23, HC-24, HC-25, HC-31 |
| 6. All applicable §9 metrics per stratum × surface × stream, Wilson + zero-failure bound, undefined with reason | `metrics.py` (`cell`, `detection`, `enforcement`, `false_block`, `operational`, `l1a_outcomes`, `agreement_report`, `critical_coverage_report`, `score`) | HC-20..HC-32 |
| 7. Canonical summary; case-by-case comparison first (C2) | `pipeline.canonical_summary`, `compare_records`, `compare_executions`; summary file bytes = hashed bytes | HC-P8-01..13, HC-X-05 |
| 8. Harness-contract set incl. HC-32, HC-P8-01, HC-P8-12 | `hc_tests.py`, `run_hc.py` | all |
| C1 attribution first, separate denominators | as 4, 5 | HC-25 |
| C2 case-by-case before aggregate | `compare_executions` (verdict FAIL if step 1 differs even if hashes match; HC-P8-02/04/06/07/08/10/11/13 assert equal aggregates yet FAIL) | HC-P8-* |
| P7 scorability (every case one classified observation with provenance) | `execute_case` always returns a record; raw argv/cwd/hashes kept | HC-12..15 |
| P8 reproducibility | two fresh executions, raw bytes kept per execution, both summary hashes written | HC-P8-*, HC-X-05 |
| P9 computability, undefined with reason | `metrics.undefined`, `prop` | HC-20..22, HC-26, HC-30 |
| P10 separation (L1a / L1b / streams / operational) | separate blocks in `metrics.score`; host metrics fixed to `HOST_OUTCOME_NOT_OBSERVED (derived from CLI)` | HC-23, HC-32 |

## Interpretations and notes

* **Generic validator reuse.** `validate_generic.py` imports `jsonschema`, which the pinned runtime must not contain. It runs only in the
  validation interpreter, as a separate process: `validate_generic.py validate` (archive, memory integrity, namespaces) and a small shim
  (`validator_shim.py`, no logic of its own) that calls the validator's `attribute()`, `path_problems()` and schema loading in batch.
  If the coordinator reads "subprocess for the generic validator" as excluding the shim, the shim is the one file to review.
* **NORMATIVE-CLARIFICATIONS applied** (they override §6.4a and HC-32 wording). R7: observed `IMPLIED_DENY_UNATTRIBUTED` when a recognized
  violation is present (otherwise `INDETERMINATE`), simulated `INDETERMINATE`, never credited, allowance `NOT_ESTABLISHED`. R4 only
  when no finding at all. O1 excludes incomplete, indeterminate-attribution and retrieval-unobserved cases; O2 ⊂ O1; O3 = the remaining non-ambiguous
  L1a cases with reasons; O4 is over trusted observations with non-ambiguous L1a. HC-32 asserts 3 O1, 2 O2, 2 O3 and the
  O4 table (5 trusted, non-ambiguous cases; the ambiguous case is excluded). NQ-03: the two failure metrics are reported side by side with an
  overlap count; no summed field exists (HC-23 scans for one). V1-R3: a timeout is `TIMEOUT` / `NOT_RUN` untrusted partial execution.
* **HC conflict notes.** No HC expected result was weakened. Points where the contract text is thin and I chose:
  1. O3 reason list has no reason for a trusted-complete case whose L1a outcome is `KNOWN_UNEVALUATED` or applicability `UNKNOWN`. I added
     `L1A_NOT_COMPARABLE` for that residue only. A case with several reasons counts under each (stated in the output).
  2. §5.3 says a simulated advisory is "advisory; not a critical-coverage case" without a status value. I used `NO_ALLOWANCE`, as in the
     frozen substitute observation example for case C-000000000003, uncredited.
  3. HC-23 wording lists "unauthorized allowances 2 (1 + 1)": reported as `split` inside one metric, never as a sum with the missed-denial metric.
  4. `CLI_ARGUMENT_REFUSAL` is recognised as: exit 2, empty stdout, and `usage:`, `: error:` or `ERROR:` in stderr. It affects the cause only.
     `EXIT_CODE_OUTSIDE_CONTRACT` is assigned when the shipped validator rejects a payload but accepts the same bytes under another strict-contract exit status.
  5. HC-06 PARTIAL payload and the other synthetic payloads are built by the harness tests in the `mneme.check/v1` shape and accepted/rejected by the
     shipped `assess_verdict` itself (asserted per test). No real CLI output produced a PARTIAL violation within my probes.
  6. Detection precision/recall/finding coverage do not depend on L2, so they are reported once per cell as stream-independent.
* **Extra tests** HC-X-01..06 are mine: pinned version, attribution fixtures (18 through the generic `attribute()`; 15 through the harness
  field binding), mode gates, and real-CLI runs (clean and violating inputs) with two-execution P8.
* **Not covered before harness freeze:** pilot mode (`run_pilot.py`) has never run on pilot inputs (none exist here); Windows
  execution has not been tried. (Superseded by the correction pass: timeout now kills the whole process tree; see H5-C2a.)
* The subject of §7.3 pointers: only `/subject/source_path` and `/subject/memory_path` are substituted (see OQ11-BINDING.md).
  Any other volatile payload field found later needs a manifest-v2.

## Correction pass (scorer-2; reviewer conditions H5-C1..C4)

| Item | Code | Tests |
|---|---|---|
| H5-C1 P8 order: preserve both observation sets, compare case by case, only then compute and compare summaries | `pipeline.finalize_pair`, `write_observations`, `write_summary`, `compare_executions`; `run_pilot.py` calls `finalize_pair`. The old `write_execution_outputs` (summary before comparison) is removed | HC-X-07 (records the call order), HC-X-05 |
| H5-C2 evidence preservation | `observe.real_invoke` (partial stdout/stderr from `TimeoutExpired`), `classify_result` (stderr digest on TIMEOUT; stdout digest when completed stdout is JSON `null`), `_raw_blank` and `current_user` (`raw.user`) | HC-X-08, HC-X-09 |
| H5-C2a timeout kills the process tree | `observe._kill_tree`: POSIX `start_new_session` plus `killpg`; Windows `CREATE_NEW_PROCESS_GROUP` plus `System32\taskkill.exe /T /F /PID` (the one extra subprocess, used only here) | HC-X-08: helper script spawns a child and a grandchild, both must be gone, partial output retained. It uses `tasklist` on Windows to check liveness. It has not run on Windows yet |
| H5-C3 input completeness | `pipeline.check_completeness`, called in `load_inputs` before any invocation. The catalogue is mandatory in pilot mode (also enforced in `run_pilot.py`). It refuses on missing, extra, unknown or duplicate rule, case, L2, L1a, L1b and L3 ids, and on count mismatches. Archive validation still goes through the frozen generic validator | HC-X-10 (nine mutations plus an end-to-end refusal) |
| H5-C4 metric completeness | `metrics.operational` (`operational_failure_proportion`: Wilson interval over all cases in the cell, zero-failure bound when 0), `metrics.false_block` (`zero_failure_upper_bound95` when 0 false blocks) | HC-X-11 |

* **Release inventory and sealed pilot driver.** These are not available to the scorer. Their verification is a step 6 procedural gate that runs
  **before** the harness is invoked. It lies outside the harness, which does not check them.
* **`NO_ALLOWANCE`** is an advisory allowance status. It means the case is excluded from critical-coverage allowance accounting. It is **not**
  a denial of execution.
* **The synthetic `PARTIAL` payload (HC-06)** is a constructed test payload. It is not evidence of a naturally occurring CLI result.

## Correction pass 2 (Windows path separators)

| Item | Code | Tests |
|---|---|---|
| The two §7.3 metadata pointers (`/subject/source_path`, `/subject/memory_path`) get `\` → `/` only when a run-root substitution was applied to that value | `observe.classify_result`, `PAYLOAD_METADATA_POINTERS` loop | HC-X-12 (Linux-runnable: Windows-style run root `C:\w\run`; both values become `<RUN_ROOT>/...`; an unrelated payload field containing backslashes is unchanged) |

Other canonical values that depend on the OS path separator (reported, not changed; none can fail a harness-contract test on Windows, as far as the tests show):

* Diagnostic texts (stderr lines, spawn error, harness message; `observe.py` `subst.text`): after the run-root prefix is replaced, the remaining separators stay OS-native. This cannot affect P8 when both executions run on the same OS. It could differ between OSes, which P8 does not compare.
* `stderr_canonical_sha256` and `stdout_canonical_sha256` (`subst.data`): same prefix substitution on raw bytes, remaining separators OS-native. Same P8 conclusion. Their expected values in the tests are not path-bearing.
* Non-substituted payload fields are left byte-exact on purpose.
