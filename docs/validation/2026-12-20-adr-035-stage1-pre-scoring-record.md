# ADR-035 / Stage 1: step 5 pre-scoring record (harness freeze)

**Status:** **FROZEN**. The owner, Theo Valmis, approved this record (draft SHA-256 `0a4939b669b2e64e3b3f8ed70b8c7efb0c65f5253824c28e6af4fb08baada925`).

**Amended:** see [Amendment 1](#amendment-1-harness-correction-pass-2-windows-path-separators) at the end, which supersedes the harness pin in §2.

**Harness-freeze timestamp (owner approval):** `2026-12-20T23:52:46Z`

| Item | Reference |
|---|---|
| Implementation pin | `bfdcfadd89d7b5ca5e30338e13e0dc3bfd63152d` (#882) |
| Pre-authoring freeze | step 2 freeze record (#884, merge `76875b61`) |
| Case freeze | step 3 case-freeze record (case ciphertext `57d486f8ecb86a86b578c673ea18c8b2682fceff8353467edbe885554fef9fcb`) |
| Label freeze | step 4 label-freeze record (#888, `d6e4e1f2`; label ciphertext `be60525f6c236503e65d4c29ca0dc4a5798750ee4b30121237a54038295eceed`) |
| **Harness** | **PR #889, commit `3835adff161b30e59e8799ca60616fed4819192d`, path `research/adr035-stage1/`** |
| Charter | pilot charter, including Errata 1–3 |
| Step 5 plan | plan `daca3eb83a7ae1d11605f7c5e0648a7ecf1325fac337e0df117a68c560022b1c` and Addendum 1 `fd7b3973e50c876b6b5f4a85c4fb5ae19f7fb05738dc0f3b8dc6986c9feaea82`, reviewer-approved (H5-R1–R3) and owner-approved, with the owner-adopted simplified isolation option confirmed by the reviewer |
| Related | #879 (P0, remains open), #150 |

## Scope

This record fulfils charter §10 step 5 and §11 item 5. It restates the implementation pin and pins the harness by commit and SHA-256.

It is **metadata only**: no case content, labels or rule text.

**What step 5 did not do:**

- released no case archive, label archive or populated frozen input to the scorer;
- gave no pilot case to the matcher;
- performed no scoring.

**This record does not authorize step 6.**

## 1. Implementation pin (restated, unchanged)

| Item | Value |
|---|---|
| Commit | `bfdcfadd89d7b5ca5e30338e13e0dc3bfd63152d` |
| Wheel `mneme_hq-0.12.0-py3-none-any.whl` | `295e750f6e942f989017e008ce433d080de8fb5b624c6d69d17ffce0c38b0252` |
| `pip freeze` | `ad7c81d79b8bb17866fdad460cbbd40777dd65a2f43852a805759a6be56062bb` |
| Preserved dependency wheels (E1, 19) | `SHA256SUMS` `272f8da82a49d736327757653898420f3b6a982b3a688d0c48e3c9c0abddae79` |
| CPython / OS | 3.12.10 / Microsoft Windows 11 (pin record) |

## 2. Harness pin

| Item | Value |
|---|---|
| PR / commit | #889 / `3835adff161b30e59e8799ca60616fed4819192d` |
| Harness tree | `research/adr035-stage1/harness/` (8 files: `common.py`, `hc_tests.py`, `metrics.py`, `observe.py`, `pipeline.py`, `run_hc.py`, `run_pilot.py`, `validator_shim.py`) |
| **Harness tar SHA-256** (deterministic: sorted, mtime 0, uid/gid 0, mode `u=rw,go=r`, POSIX format) | **`157c3386aac14a1728363f31ac71b056ae417758dcc03a4d2b59b4ad702a9134`** |
| `CONFORMANCE.md` | `071c4a25fefe9ac381ca07bc32926399187e50078430226ff5e113461e151af2` |
| `OQ11-BINDING.md` (C1 payload binding, manifest §4.2) | `181440ca53e9fde1e332e086e185fd0d1f855b8ef35447354bc1281c9e437808` |

**Commit check.** The coordinator fetched only `research/adr035-stage1/` at the commit, using a sparse checkout.

- The tar rebuilt from the committed blobs equals `157c3386…a134`. All 8 Git blob IDs match the reviewed files, and both documents match byte for byte.
- The re-check must use the committed blobs without line-ending conversion (`core.autocrlf=false`). A Windows checkout with `core.autocrlf=true` writes CRLF files and hashes differently.

**Superseded harness:** `925dede1be45444eeb00e442c4dfd790bcf2cf828be42f3559334d059ddda228`, the version before the review corrections.

## 3. Harness-contract results (§9b)

| Run | Environment | Result |
|---|---|---|
| Scorer-1 development | scorer container (Linux) | 51/51 |
| Authoritative run, first harness (2026-12-20T14:50:50Z) | fresh container, `--network none` | 51/51, exit 0 |
| Scorer-2 development (correction pass) | scorer container | 56/56 |
| **Authoritative run, corrected harness (2026-12-20T16:29:51Z)** | fresh container, `--network none`, all capabilities dropped; only the bundle (read-only), the harness (read-only) and output mounted | **56/56, exit 0** |
| **Re-run on the PR #889 committed tree (2026-12-20T23:46:58Z)** | same | **56/56, exit 0** |

**The set comprises:**

- HC-01..HC-32 and HC-P8-01..HC-P8-13 (manifest contract §8);
- HC-X-01..06 (integration checks);
- HC-X-07..11, one per review condition H5-C1..C4.

**Qualification (binding, reviewer).** These results come from **Linux builds of the pinned dependency versions** in an offline container. The mneme wheel is byte-identical, and the in-container `pip freeze` matches the pin's 19 package versions. However, the pin's Windows `pip freeze` (`ad7c81d7…`) was **not** reproduced. **They are not a pin-environment result.** Synthetic results show the harness is ready to run; they do not establish P7–P10 for the pilot.

## 4. Scorer isolation (P1 evidence)

### Materials (§10.1, C3, E1-c)

**Bundle:** 27 files, `SCORER-BUNDLE.sha256` `fb8a90d6e7075f803bc9a6c4e908ea47a1765a01392b87888f650313fb07a57e`, built from the owner-approved explicit allowlist `3f6be99d40d0b5b9e42b717cbd41a5863478f9c2a869c105c7d08268e8ed399c`. It holds:

- the 25 manifest contract §10.1 artifacts, each extracted by committed hash from the verified step 2 tar;
- the charter;
- the owner-approved normative clarifications (step 2 rulings V1-R1, V1-R2, V1-R3 and NQ-03; `94b483b5d5deac43f207ea34d7703aee826e6c0d6910df5343a914126f1a2807`).

The release inventory was never supplied to the scorer.

**Bundle leak check: 5 hits, owner-accepted, no file modified.**

- **Where:** in `manifest-contract.md`, 1 string shaped like a rule ID. In `validate_generic.py`, 1 string shaped like a slot ID, and 3 occurrences of 1 case ID outside the reserved namespace.
- **Why they were accepted:**
  - both files are allowlisted by §10.1 and were frozen at step 2;
  - the rule-ID and slot-ID strings are format-only, because the schemas enumerate those namespaces;
  - **the case ID was checked blind by the owner's custody check, without decryption, against all 120 pilot case IDs and the superseded pre-A3 set: no match.** The validator was frozen before any case ID existed.

### Environment

**Images** (owner build):

- base `python@sha256:fd95fa221297a88e1cf49c55ec1828edd7c5a428187e67b5d1805692d11588db`;
- scorer `sha256:1514de06e8ca10962167624677f890820fbd41a06a980c775cf2a04e6894d6a7`, with Claude Code 2.1.353, the pinned runtime `/opt/pinrt` and a separate validation environment `/opt/valenv` (`jsonschema` 4.26.0);
- gateway `sha256:ebd91827cb224d5aa292047f279202f8943c1d5eeff4d43c07ab3564b079beba`.

Build record `IMAGES.txt`: `97ada339fcdd73968589c806c224b02cbda5b6e75ac87519dc270c000aee526d`.

**Network (H5-R1).**

- The scorer container was on a Docker `--internal` network only, with no real API key, all capabilities dropped, and only the workspace mounted (bundle read-only).
- A standard-library gateway held the key and forwarded only `POST /v1/messages[/count_tokens]` to the Anthropic API. It refused server tools, MCP, `container` and any model other than the approved one.
- **Network smoke test N1–N7: PASS** (2026-12-20T14:03:54Z; probe `f4932b99a35cd821b65dd4840a1e77369c5bcdeb9594eb87c9a2f6c4e8825b23`, N7 audit `b05c58521b528ff3ddfc9a1f6b29273ca041a631573a63a07466924caf6f44fc`). It showed:
  - GitHub, the open internet, the API directly and the host were unreachable;
  - the gateway refusals worked;
  - no real key and no extra mounts;
  - a minimal session through the gateway with 0 plugins, MCP servers and hooks.

**Step 5 machinery:** `STEP5-MACHINERY.sha256` `6d5e6fdcdcf88bf884b2e8535050827059d07b385e1d142b4f1c9ee8c65fd6b9` (owner-recorded). Superseded freezes are kept privately.

### Sessions

Both sessions ran with `claude-sonnet-5-5`, `--bare`, with built-in plugins disabled and the tools `Bash`, `Edit` and `Read`.

| Session | Window (UTC) | Turns | Reported cost | Redacted audit | Flags (all classified as audit pattern-matching false positives) | Owner acceptance |
|---|---|---|---|---|---|---|
| scorer-1 (harness) | 14:05:04–14:29:24 | 43 | $1.94 | **FAIL** (`652b3ee7…ca62`) | 28: path-like code text, bundle reads redirected elsewhere, `curl` as a grep term, `socket` in a static scan; 0 system locations | Accepted; FAIL kept on record |
| scorer-2 (correction pass) | 16:24:11–16:27:58 | 19 | $0.36 | **FAIL** (`ea121426…f92b`) | 12: Windows command switches in code text, `/opt` fragments, an in-container `/proc` liveness check in a test, a bundle read redirected elsewhere; 0 network commands | Accepted; FAIL kept on record |

**Common to both sessions:**

- 0 plugins, MCP servers and hooks;
- every model turn used the approved model;
- the bundle was unchanged after each session (27/27).

**Scorer statements:** `ISOLATION.md` `3b7ba9a4ba2b2b27a7936c235abc45480506e7ec26d49ab63ce3fc6bd1dc5648`; `ISOLATION-2.md` `a7c023b88f359a0728474e6aadbb7bb04575f95584bfc2cf7151669a26549dee`.

**Reconciliation:** the coordinator's earlier note of "1 read" of the CLI's ephemeral tool-output file was wrong. The path appeared only in text the scorer was writing. `ISOLATION.md` ("did not open them") is correct.

**Coordinator code inspection (H5-R3), before any authoritative run: PASS, for both harness versions.**

- **File access:** only through argument roots; temporary folders inside the output folder.
- **Network:** no network imports.
- **Subprocesses:** only `mneme`, the validation interpreter, and (H5-C2a) `System32\taskkill.exe` on Windows.
- **Environment:** an allowlisted environment for children; no credentials read.
- **Coherence:** classification uses the shipped `assess_verdict` from the pinned package, with no fallback.

**P1 remains qualified.** The Erratum 3 step 3 deviation stands.

## 5. Harness review

**Reviewer verdict: APPROVE WITH CONDITIONS** (reply `d22acf11dd77009aeae6a433a7fad5b0dbcfd8b20272ca2daec6a6df09c306ce`).

- **Approved:**
  - `validator_shim.py`;
  - the six interpretation choices, with these clarifications: `NO_ALLOWANCE` means exclusion from critical-coverage allowance accounting, not execution denial; the HC-06 `PARTIAL` payload is synthetic;
  - C1 and P10.
- **Corrections H5-C1..C4 applied in one bounded pass** by a fresh scorer session:
  - H5-C1: P8 order, with observations, then the case-by-case comparison, then the summaries;
  - H5-C2: timeout and `null`-payload evidence preserved, and the executing user recorded;
  - H5-C2a: process-tree kill on timeout;
  - H5-C3: pilot input completeness enforced and the catalogue mandatory;
  - H5-C4: operational-failure proportion over all cases, and zero-failure bounds.
- **Verification:** the battery was re-run and the revised hash recorded, as the reviewer required. By owner decision there was no second review round.
- **Points recorded:**
  1. The harness's Windows test code also uses `tasklist`, only to verify that killed processes are gone.
  2. In pilot mode, completeness-refusal messages list opaque IDs, so step 6 console output is to be treated as non-public.

## 6. Release statement (C3, E1-c)

**No case archive, label archive or populated frozen input has been released to the scorer.**

The sealed inputs listed in manifest contract §10.3 are released only at step 6. That requires separate owner authorization, and it remains subject to the conditions below.

## 7. Binding conditions for step 6 (reviewer-confirmed, owner-accepted)

1. **Unsealing gate.** Nothing is unsealed — not the case archive, the label archive or any §10.3 input — until the harness-contract tests pass in an **isolated Windows pin environment**:
   - CPython 3.12.10;
   - the pinned wheel and the 19 preserved wheels, installed offline;
   - a `pip freeze` matching the pin.

   That run includes the synthetic timeout test showing that the launched process and its descendants are terminated and the evidence is retained.
2. **Failure path.** Any failure means correction by a fresh scorer session, then review, then re-freezing of the harness (new commit, SHA-256 and an update to this record), all before unsealing.
3. **Pre-invocation verification.** The released inputs are verified against the sealed release inventory and the freeze records, using the frozen sealed pilot driver and generic validator, before `run_pilot.py` is invoked (H5-C3).
4. **The scorer and the step 6 executions receive the label-freeze record and labels only after this record is approved,** as the step 4 handover requires.
5. **The Linux qualification in §3 stays visible in every later record.**

## 8. Chronology (2026-12-20, UTC)

| Time | Event |
|---|---|
| — | Step 5 plan, then review (REVISE: H5-R1–R3), then Addendum 1, then owner approval |
| — | Step 2 archive verified; §10.1 allowlist approved; bundle built and leak-checked (5 hits accepted); bundle sealed |
| — | Simplified isolation option adopted by the owner; reviewer confirmed with conditions (§7) |
| 12:43:54 | Images built by the owner |
| 13:45:36 | Network smoke test run 1: FAIL from two harness-side script defects (a probe false positive and a host path bug); fixed and re-frozen |
| 14:03:54 | Network smoke test N1–N7: PASS |
| 14:05–14:29 | Scorer session 1 |
| 14:50:50 | Authoritative offline HC run: 51/51 |
| — | Reviewer: APPROVE WITH CONDITIONS |
| 16:24–16:28 | Scorer session 2 (correction pass) |
| 16:29:51 | Authoritative offline HC run, corrected harness: 56/56; tar `157c3386…a134` |
| — | Harness committed: PR #889, `3835adff…` |
| 23:46:58 | Commit verified (blobs = frozen harness); HC re-run on the committed tree: 56/56 |
| 23:52:46 | Owner approved this record; harness FROZEN |

## 9. Disclosures

1. **Linux-only harness-contract evidence at step 5** (§3); the Windows run is deferred to the step 6 unsealing gate (§7).
2. **Both scorer audits returned FAIL** on pattern-matching flags. Every flag was classified without printing commands, and both were accepted by the owner. The verdicts are kept.
3. **Owner API key.** The owner used the existing API key, with a $150/month cap, instead of a dedicated key. It was held only in the gateway container.
4. **Same model family.** The scorer used the same model family (`claude-sonnet-5-5`) as the labellers. The scorer never saw labels.
5. **Harness-side defects fixed before any scorer session:** the network-smoke probe flagged the base image's public `GPG_KEY` fingerprint, and a host path-conversion bug truncated `IMAGES.txt` (completed offline from the image).
6. **The scorer read pinned implementation source** (`hook.py`, parts of `cli.py`, `enforcer.py`). The pinned implementation is on the scorer's allowlist (charter §7, manifest contract §10.1), and the exclusion of that source applies only to authors and labellers.
7. **CLI tool set.** This CLI version exposed only `Bash`, `Edit` and `Read`, even though six tools were requested.
8. **P1 remains qualified** (Erratum 3).

## Authorization boundary

Step 5 is complete: the owner approved this record at `2026-12-20T23:52:46Z`. **Step 6 is not authorized by this record.** It needs separate owner authorization and a reviewed plan that begins with the §7 conditions.


---

# Amendment 1: harness correction pass 2 (Windows path separators)

**Status:** **FROZEN**. The owner, Theo Valmis, approved this amendment (draft SHA-256 `bbd03e89a77e0f0e5976eea7e9345581a2a7f2a2111e30448664464c5b9180fa`). The harness pinned in A2 is FROZEN and supersedes the harness pin in §2.

**Harness re-freeze timestamp (owner approval recorded):** `2026-12-31T00:56:02Z`

**Authority:** §7 condition 2 (failure path). The text above is unchanged from the frozen record (SHA-256 `f07ab32b6cd20ebbf65f3f649c0a43047b65136ea4d0eef5b70816ce0b3f465e`), apart from the pointer to this amendment under its status line. Where the two differ, this amendment governs.

## A1. Why the harness changed

The step 6 unsealing gate (§7 condition 1) ran in the isolated Windows pin environment on 2026-12-21, from 23:26:44Z to 23:27:10Z. **Result: FAIL, 54/56.** The pinned-package check passed, and so did the process-tree timeout test (HC-X-08).

HC-P8-01 and HC-X-06 failed. On Windows the pinned CLI reports `/subject/source_path` and `/subject/memory_path` with `\` separators. The harness replaced the run-root prefix with `<RUN_ROOT>` but left the remaining separators. Linux does not show this defect.

**Nothing was unsealed, and no pilot input was involved.**

## A2. Corrected harness pin

| Item | Value |
|---|---|
| PR / commit | #898 / `c6c56387f952c316620ddc50bf76c29c1e6a74f0` |
| Harness Git tree | `8abe7812a0712a1d6288494faf3fb59852892e0b` |
| **Harness tar SHA-256** (same deterministic method as §2) | **`c42fbca9e74f87fa47c9ee4062f292cfd42d6ad009d37be7fd5facf433259a1f`** |
| `CONFORMANCE.md` | `ee1bb0135c0d9427b22c67e471b1cce2a3c5cc738c511287bc607955da844aa0` |
| `OQ11-BINDING.md` | `181440ca53e9fde1e332e086e185fd0d1f855b8ef35447354bc1281c9e437808` (unchanged) |

**Superseded harness:** `157c3386aac14a1728363f31ac71b056ae417758dcc03a4d2b59b4ad702a9134`.

The coordinator fetched the commit from GitHub and rebuilt the tar without line-ending conversion: it matches. The implementation pin (§1) is unchanged.

## A3. What the correction does, and its limit

- **`observe.py`, one line:** `\` becomes `/` in a metadata path value, only when a run-root substitution was applied to that value.
- **`hc_tests.py`:** one new test, HC-X-12. No existing test was changed or removed.
- The other six harness files are unchanged.

**Limit (binding, reviewer).** The separator normalization applies **only** to the two approved metadata paths, `/subject/source_path` and `/subject/memory_path`. It is **never** applied to behavioural evidence. That includes verdicts, findings, attribution, applicability and coherence results, exit codes, diagnostic texts, stdout and stderr and their digests, and every other payload field. The raw observations are kept unmodified.

**Known and left unchanged:** diagnostic texts and the stdout and stderr digests keep the operating system's own separators after the run-root prefix. This does not affect P8 when both executions run on the same operating system, as step 6 requires.

## A4. Harness-contract results

| Run | Environment | Result |
|---|---|---|
| Gate attempt 2 (2026-12-21T23:26:44Z), superseded harness | isolated Windows pin environment | **54/56, FAIL** |
| Scorer-3b development | scorer container (Linux) | 57/57 |
| Authoritative offline run (2026-12-30T23:46:01Z) | fresh Linux container, `--network none` | 57/57, exit 0 |
| Control: new tests with the superseded `observe.py` | same | 56/57; only HC-X-12 fails |
| Re-run on the PR #898 commit (2026-12-31T00:23:15Z) | same | 57/57, exit 0 |

**Qualification (binding, reviewer).** The Linux results are **supporting evidence only. They are not a pin-environment result.** The corrected harness has not yet run on Windows. In HC-P8-01 and HC-X-06, the assertions after the ones that failed have not yet run there either.

## A5. Scorer sessions

The model (`claude-sonnet-5-5`), images, isolation, brief and bundle were the same as in §4.

| Session | Window (UTC) | Turns | Reported cost | Redacted audit | Notes |
|---|---|---|---|---|---|
| scorer-3 | 2026-12-30 23:39:35–23:39:49 | 1 | $0 | **FAIL** (`e17b95ea…8f1f`) | Aborted at launch: invalid API key (401). No tool calls and no model response |
| scorer-3b | 2026-12-30 23:42:29–23:44:32 | 9 | $0.08 | **FAIL** (`5e54ff5e…4ef4`) | 6 flags, all classified as false positives: 5 path-like strings in code or documentation text, and 1 bundle path mentioned in a document being written. **The owner accepted the explanations; the FAIL verdict is preserved** |

The bundle was unchanged after the session (27/27). Scorer statement `ISOLATION-3.md`: `dbf78eaadef91e0431335c3239b0bef75e38e1d7ac0877217c125b385894fff9`.

Coordinator inspection of the change: PASS.

## A6. Review

**Reviewer verdict: APPROVE WITH CONDITIONS**, relayed by the owner. **The reviewer read the diff and did not execute the tests.**

| Condition | Where it is met |
|---|---|
| 1. State the limit of the separator normalization | A3 |
| 2. Owner accepts the six flag explanations; the audit FAIL is preserved | A5 |
| 3. Update and re-freeze the gate scripts for the corrected harness hash and 57 tests | Done: `STEP6-MACHINERY.sha256` `44e0c68cbaaad758ae99bd137db605c539891cf3b185891122c798a8e974cedc` |
| 4. All 57 tests pass in the isolated Windows pin environment before unsealing | **Open** (A7) |

## A7. Binding conditions for step 6, as amended

1. **Unsealing gate.** §7 condition 1 now applies to the harness in A2. **All 57 tests must pass in the isolated Windows pin environment**, including HC-X-08 and HC-X-12, with the pinned-package check passing. Nothing is unsealed before that.
2. §7 conditions 2 to 5 are unchanged. Any further failure follows the same failure path.
3. References to 56 tests, or to the superseded harness, in the step 6 plan are read as 57 tests and the harness in A2.

## A8. Correction to the frozen text

§2 and §8 shorten the superseded harness hash to `157c3386…a134`. The correct short form is `157c3386…9134`. The full hash in §2 is correct, so the pin was not affected.

## A9. Disclosures

1. The first gate attempt on 2026-12-21 stopped at a script pre-check before running any test. That was a coordinator script defect, since fixed.
2. The clean coordination session prepared PR #898 on the owner's instruction. It used a sparse checkout limited to the harness folder and this record.
3. P1 remains qualified (Erratum 3).

**This amendment authorizes no unsealing.** #879 remains open.
