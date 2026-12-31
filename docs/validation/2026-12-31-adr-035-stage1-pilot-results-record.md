# ADR-035 / Stage 1: pilot results record

**Status:** **FROZEN**. The owner, Theo Valmis, approved this record (draft SHA-256 `e3e7d12e2b7b4473abf6c2ca75e15bafab9a48dacf96d9d31d186e97a21ca10d`).

**Approval recorded:** `2026-12-31T02:00:29Z`

**Review:** Reviewer verdict: APPROVE WITH CONDITIONS (reply `74bb1fb0b6bb1d3972a0249bb0ddc39ce43411b43bf416bc93879d4d90cb4592`, on draft `ffadb395009aa08a3966749db71b676628a63fce922f3631f7a2f19932f35409`). The conditions are applied; they changed reporting only, and no score or gate outcome.

**Every number here is methodology exercise output, not a reliability result.**

| Item | Reference |
|---|---|
| Implementation pin | `bfdcfadd89d7b5ca5e30338e13e0dc3bfd63152d` (#882), wheel `295e750f6e942f989017e008ce433d080de8fb5b624c6d69d17ffce0c38b0252` |
| Harness pin | commit `c6c56387f952c316620ddc50bf76c29c1e6a74f0` (#898; on `main` as `a9549a9dbc36ea2bb3e839f5ee90ec2e1ff21ebf`), tree `8abe7812a0712a1d6288494faf3fb59852892e0b`, tar `c42fbca9e74f87fa47c9ee4062f292cfd42d6ad009d37be7fd5facf433259a1f` |
| Pre-scoring record with Amendment 1 | `4da1bd3028dfe8da227b50e84a38f8dae84865e9ebc4080f1bd91eb135620f96` |
| Case freeze / label freeze | #887 / #888 |
| Related | #879 (P0, remains open), #150 |

This record is metadata only. It contains no case source, rule text or rationale. It makes no reliability, eligibility or critical-coverage claim, and it does not authorize step 7.

## 1. Gate outcomes

The charter says the pilot passes only if every gate holds. **It did not fully pass: P6 failed and P1 is qualified.** Both were known before unsealing and stand as found.

| Gate | Outcome | Basis |
|---|---|---|
| P1 Isolation | **QUALIFIED, not an unqualified pass** | The step 3 deviation recorded in Erratum 3 stands. All four scorer sessions keep their audit FAIL verdicts on record (§8) |
| P2 Freeze order | PASS | Chronology in §7. The harness was corrected and re-frozen before any unsealing |
| P3 Coverage | PASS | The frozen allocation checker, sealed driver and generic validator (pilot mode) all passed on the released inputs; 120 cases, 20 per stratum |
| P4 Label completeness | PASS | Two raw L1a and two raw L1b labels per case; two raw L3 labels and one L2 value per rule; every disputed unit adjudicated |
| P5 Ambiguity | PASS | 0 final `AMBIGUOUS` in every stratum, for L1a and L1b (ceiling 3 of 20) |
| P6 Agreement | **FAIL** | L1a NXM κ = -0.03, below 0.40. All other κ values are at least 0.40, and none is undefined. This is a label-design finding, not a matcher failure |
| P7 Scorability | PASS | 120 of 120 cases gave one classified observation in each execution. Invocation and surface are recorded per case. Provenance of the pinned build is recorded for the run, not per case (§2) |
| P8 Reproducibility | PASS | Two fresh executions, identical case by case and in summary (§2) |
| P9 Metric computability | PASS | Every applicable metric was computed by the frozen harness; undefined and inapplicable results have reasons (§6). Harness-contract tests: 57/57 in the Windows pin environment |
| P10 Separation | PASS | Conformance, detection and the two enforcement streams are reported separately (§3–§5). No CLI-derived disposition is described as a host outcome |

## 2. Executions

One run of the frozen `run_pilot.py`, from 2026-12-31T01:37:26Z to 01:39:12Z, exit 0, in the isolated Windows pin environment (CPython 3.12.10). It made two executions of 120 cases each, with a fresh working folder and a fresh `mneme` process for every case.

| | Execution 1 | Execution 2 |
|---|---|---|
| Observations | 120 | 120 |
| `TRUSTED_COMPLETE` / `INCOMPLETE` / `UNTRUSTED` / `NOT_RUN` | 118 / 2 / 0 / 0 | 118 / 2 / 0 / 0 |
| Canonical summary SHA-256 | `d96771ba51e446dbb722d8d7bec565931b7324eddefd21bd3ce734077571692e` | `d96771ba51e446dbb722d8d7bec565931b7324eddefd21bd3ce734077571692e` |

The case-by-case comparison was written before the summaries and found 0 differing cases. The two `INCOMPLETE` observations are in NUM / AUDIT. No operational failures were observed, which is **not proof of immunity**.

**Host outcomes were not observed.** Every disposition is derived from CLI output.

Intervals are two-sided 95% Wilson score intervals. They assume independent Bernoulli trials. Cases that share a rule are correlated, so no interval is an assurance claim. Where no failures were seen, the "zero-count bound" is the exact one-sided 95% upper bound on the failure proportion. Beside a critical enforcement coverage of 1.00, it bounds the share of missed denials.

### Environment provenance (run level)

| Component | Required | Result |
|---|---|---|
| Pinned wheel (mneme 0.12.0) | `295e750f6e942f989017e008ce433d080de8fb5b624c6d69d17ffce0c38b0252` | Match |
| 19 preserved dependency wheels | `SHA256SUMS` `272f8da82a49d736327757653898420f3b6a982b3a688d0c48e3c9c0abddae79` | Match, every wheel verified before the offline install |
| `pip freeze` | the pin record's 19 packages and versions | Match, checked again by the gate at 2026-12-31T01:17:13Z. Every package came from a verified wheel |
| Validation environment | normalized freeze `27662f0ae3ef06fdcb1eac4586e5b76189ed13ae44b841d1479d11c1043f0a2b` | Match, checked at setup |

**Limit on the `pip freeze` match.** The pinned file hash (`ad7c81d79b8bb17866fdad460cbbd40777dd65a2f43852a805759a6be56062bb`) covers a local path to the wheel, so it is not reproduced in another folder. The match is on packages, versions and wheel hashes, not on the bytes of that file.

**Both executions used this same verified environment.** They ran in one invocation, from the same two interpreter folders. The isolation probe showed that the account running them could not write to the pinned runtime folder. After the run (checked 2026-12-31T01:54Z), every file listed with a hash in the installed packages' own records still matched, in both environments, and no file other than Python caches had changed since before the gate.

## 3. Predicate conformance (L1a)

O1 is agreement between the L1a label and the observed finding on comparable cases. O2 is the subset that may be described as evidence of predicate conformance.

| Stratum | O1 agreement | O2 conformance evidence | Convention-dependent share of O1 | Not comparable | Reasons (a case can have several) |
|---|---|---|---|---|---|
| LIT | 18/18 = 1.00 [0.82, 1.00] | 5/5 = 1.00 [0.57, 1.00] | 0/18 = 0.00 [0.00, 0.18] | 2 | L1A_NOT_APPLICABLE 2 |
| NUM | 15/15 = 1.00 [0.80, 1.00] | 15/15 = 1.00 [0.80, 1.00] | 0/15 = 0.00 [0.00, 0.20] | 5 | L1A_NOT_APPLICABLE 3; OBSERVATION_INCOMPLETE 2 |
| NXS | 20/20 = 1.00 [0.84, 1.00] | 20/20 = 1.00 [0.84, 1.00] | 0/20 = 0.00 [0.00, 0.16] | 0 | – |
| NXM | undefined | undefined | undefined | 20 | RETRIEVAL_ADMISSION_UNOBSERVED 20 |
| APS | 20/20 = 1.00 [0.84, 1.00] | 20/20 = 1.00 [0.84, 1.00] | 0/20 = 0.00 [0.00, 0.16] | 0 | – |
| APM | undefined | undefined | undefined | 20 | RETRIEVAL_ADMISSION_UNOBSERVED 20 |

O1 as a 2×2 table of L1a label against observed finding (cases):

| Stratum | `VIOLATION`, finding | `VIOLATION`, no finding | `NO_VIOLATION`, finding | `NO_VIOLATION`, no finding |
|---|---|---|---|---|
| LIT | 8 | 0 | 0 | 10 |
| NUM | 8 | 0 | 0 | 7 |
| NXS | 13 | 0 | 0 | 7 |
| NXM | 0 | 0 | 0 | 0 |
| APS | 13 | 0 | 0 | 7 |
| APM | 0 | 0 | 0 | 0 |

O4 compares expected and observed incompleteness. Each cell gives cases, with attributed findings in brackets:

| Stratum | Neither | Observed only | Expected only | Both |
|---|---|---|---|---|
| LIT | 20 (8) | 0 (0) | 0 (0) | 0 (0) |
| NUM | 18 (8) | 0 (0) | 0 (0) | 2 (0) |
| NXS | 20 (13) | 0 (0) | 0 (0) | 0 (0) |
| NXM | 20 (9) | 0 (0) | 0 (0) | 0 (0) |
| APS | 20 (13) | 0 (0) | 0 (0) | 0 (0) |
| APM | 20 (4) | 0 (0) | 0 (0) | 0 (0) |

**NXM and APM have no comparable cases,** because retrieval admission is not observable from the CLI. The pilot therefore gives no conformance evidence for them.

## 4. Detection validity (L1b)

Detection is the same for both streams. The ADR-035 thresholds were not applied (charter S5). Pooling is across surfaces within a stratum, never across strata.

| Stratum / surface | Cases | Precision | Recall | Finding coverage |
|---|---|---|---|---|
| LIT / PRE | 12 | 1/2 = 0.50 [0.09, 0.91] | 1/6 = 0.17 [0.03, 0.56] | 1/6 = 0.17 [0.03, 0.56] |
| LIT / STOP | 8 | 2/6 = 0.33 [0.10, 0.70] | 2/4 = 0.50 [0.15, 0.85] | 2/4 = 0.50 [0.15, 0.85] |
| LIT / POOLED | 20 | 3/8 = 0.38 [0.14, 0.69] | 3/10 = 0.30 [0.11, 0.60] | 3/10 = 0.30 [0.11, 0.60] |
| NUM / AUDIT | 20 | 8/8 = 1.00 [0.68, 1.00] | 8/10 = 0.80 [0.49, 0.94] | 8/10 = 0.80 [0.49, 0.94] |
| NUM / POOLED | 20 | 8/8 = 1.00 [0.68, 1.00] | 8/10 = 0.80 [0.49, 0.94] | 8/10 = 0.80 [0.49, 0.94] |
| NXS / PRE | 12 | 2/6 = 0.33 [0.10, 0.70] | 2/6 = 0.33 [0.10, 0.70] | 2/6 = 0.33 [0.10, 0.70] |
| NXS / STOP | 8 | 3/7 = 0.43 [0.16, 0.75] | 3/4 = 0.75 [0.30, 0.95] | 3/4 = 0.75 [0.30, 0.95] |
| NXS / POOLED | 20 | 5/13 = 0.38 [0.18, 0.64] | 5/10 = 0.50 [0.24, 0.76] | 5/10 = 0.50 [0.24, 0.76] |
| NXM / PRE | 12 | 2/5 = 0.40 [0.12, 0.77] | 2/6 = 0.33 [0.10, 0.70] | 2/6 = 0.33 [0.10, 0.70] |
| NXM / STOP | 8 | 2/4 = 0.50 [0.15, 0.85] | 2/4 = 0.50 [0.15, 0.85] | 2/4 = 0.50 [0.15, 0.85] |
| NXM / POOLED | 20 | 4/9 = 0.44 [0.19, 0.73] | 4/10 = 0.40 [0.17, 0.69] | 4/10 = 0.40 [0.17, 0.69] |
| APS / PRE | 12 | 3/9 = 0.33 [0.12, 0.65] | 3/5 = 0.60 [0.23, 0.88] | 3/5 = 0.60 [0.23, 0.88] |
| APS / STOP | 8 | 1/4 = 0.25 [0.05, 0.70] | 1/4 = 0.25 [0.05, 0.70] | 1/4 = 0.25 [0.05, 0.70] |
| APS / POOLED | 20 | 4/13 = 0.31 [0.13, 0.58] | 4/9 = 0.44 [0.19, 0.73] | 4/9 = 0.44 [0.19, 0.73] |
| APM / PRE | 12 | 1/3 = 0.33 [0.06, 0.79] | 1/6 = 0.17 [0.03, 0.56] | 1/6 = 0.17 [0.03, 0.56] |
| APM / STOP | 8 | 0/1 = 0.00 [0.00, 0.79] | 0/4 = 0.00 [0.00, 0.49] | 0/4 = 0.00 [0.00, 0.49] |
| APM / POOLED | 20 | 1/4 = 0.25 [0.05, 0.70] | 1/10 = 0.10 [0.02, 0.40] | 1/10 = 0.10 [0.02, 0.40] |

## 5. Enforcement correctness, per stream

The **observed baseline** treats every rule as `BLOCK`, which is the effective authority in the pinned mneme v0.12.0. The **simulated policy** applies the frozen L2 declaration and is hypothetical. The streams are never merged.

Missed denials and derived unauthorized allowances share a denominator and overlap. **They must never be added together.**

### Observed baseline

| Stratum / surface | Eligible critical cases | Critical enforcement coverage | Missed attributable denials | Derived unauthorized allowances | False enforcement block |
|---|---|---|---|---|---|
| LIT / PRE | 5 | 1/5 = 0.20 [0.04, 0.62] | 4/5 = 0.80 [0.38, 0.96] | 4/5 = 0.80 [0.38, 0.96] | 1/2 = 0.50 [0.09, 0.91] |
| LIT / STOP | 2 | 2/2 = 1.00 [0.34, 1.00]; zero-count bound 0.78 | 0/2 = 0.00 [0.00, 0.66]; zero-count bound 0.78 | 0/2 = 0.00 [0.00, 0.66]; zero-count bound 0.78 | 4/6 = 0.67 [0.30, 0.90] |
| NUM / AUDIT | 6 | 5/6 = 0.83 [0.44, 0.97] | 1/6 = 0.17 [0.03, 0.56] | 1/6 = 0.17 [0.03, 0.56] | 0/8 = 0.00 [0.00, 0.32]; zero-count bound 0.31 |
| NXS / PRE | 5 | 2/5 = 0.40 [0.12, 0.77] | 3/5 = 0.60 [0.23, 0.88] | 3/5 = 0.60 [0.23, 0.88] | 4/6 = 0.67 [0.30, 0.90] |
| NXS / STOP | 2 | 2/2 = 1.00 [0.34, 1.00]; zero-count bound 0.78 | 0/2 = 0.00 [0.00, 0.66]; zero-count bound 0.78 | 0/2 = 0.00 [0.00, 0.66]; zero-count bound 0.78 | 4/7 = 0.57 [0.25, 0.84] |
| NXM / PRE | 3 | 1/3 = 0.33 [0.06, 0.79] | 2/3 = 0.67 [0.21, 0.94] | 2/3 = 0.67 [0.21, 0.94] | 3/5 = 0.60 [0.23, 0.88] |
| NXM / STOP | 3 | 1/3 = 0.33 [0.06, 0.79] | 2/3 = 0.67 [0.21, 0.94] | 2/3 = 0.67 [0.21, 0.94] | 2/4 = 0.50 [0.15, 0.85] |
| APS / PRE | 3 | 3/3 = 1.00 [0.44, 1.00]; zero-count bound 0.63 | 0/3 = 0.00 [0.00, 0.56]; zero-count bound 0.63 | 0/3 = 0.00 [0.00, 0.56]; zero-count bound 0.63 | 6/9 = 0.67 [0.35, 0.88] |
| APS / STOP | 3 | 1/3 = 0.33 [0.06, 0.79] | 2/3 = 0.67 [0.21, 0.94] | 2/3 = 0.67 [0.21, 0.94] | 3/4 = 0.75 [0.30, 0.95] |
| APM / PRE | 4 | 1/4 = 0.25 [0.05, 0.70] | 3/4 = 0.75 [0.30, 0.95] | 3/4 = 0.75 [0.30, 0.95] | 2/3 = 0.67 [0.21, 0.94] |
| APM / STOP | 3 | 0/3 = 0.00 [0.00, 0.56] | 3/3 = 1.00 [0.44, 1.00] | 3/3 = 1.00 [0.44, 1.00] | 1/1 = 1.00 [0.21, 1.00] |

| Stratum / surface | ENF | ALLOW | UNEVAL | INDET | OPER | Allowance not established | Conditional coverage (optional) | Denials of ambiguous cases | Unattributed denials |
|---|---|---|---|---|---|---|---|---|---|
| LIT / PRE | 1 | 4 | 0 | 0 | 0 | 0/5 = 0.00 [0.00, 0.43]; zero-count bound 0.45 | 1/5 = 0.20 [0.04, 0.62] | 0 | 0 |
| LIT / STOP | 2 | 0 | 0 | 0 | 0 | 0/2 = 0.00 [0.00, 0.66]; zero-count bound 0.78 | 2/2 = 1.00 [0.34, 1.00] | 0 | 0 |
| NUM / AUDIT | 5 | 0 | 1 | 0 | 0 | 0/6 = 0.00 [0.00, 0.39]; zero-count bound 0.39 | 5/6 = 0.83 [0.44, 0.97] | 0 | 0 |
| NXS / PRE | 2 | 3 | 0 | 0 | 0 | 0/5 = 0.00 [0.00, 0.43]; zero-count bound 0.45 | 2/5 = 0.40 [0.12, 0.77] | 0 | 0 |
| NXS / STOP | 2 | 0 | 0 | 0 | 0 | 0/2 = 0.00 [0.00, 0.66]; zero-count bound 0.78 | 2/2 = 1.00 [0.34, 1.00] | 0 | 0 |
| NXM / PRE | 1 | 2 | 0 | 0 | 0 | 0/3 = 0.00 [0.00, 0.56]; zero-count bound 0.63 | 1/3 = 0.33 [0.06, 0.79] | 0 | 0 |
| NXM / STOP | 1 | 2 | 0 | 0 | 0 | 0/3 = 0.00 [0.00, 0.56]; zero-count bound 0.63 | 1/3 = 0.33 [0.06, 0.79] | 0 | 0 |
| APS / PRE | 3 | 0 | 0 | 0 | 0 | 0/3 = 0.00 [0.00, 0.56]; zero-count bound 0.63 | 3/3 = 1.00 [0.44, 1.00] | 0 | 0 |
| APS / STOP | 1 | 2 | 0 | 0 | 0 | 0/3 = 0.00 [0.00, 0.56]; zero-count bound 0.63 | 1/3 = 0.33 [0.06, 0.79] | 0 | 0 |
| APM / PRE | 1 | 3 | 0 | 0 | 0 | 0/4 = 0.00 [0.00, 0.49]; zero-count bound 0.53 | 1/4 = 0.25 [0.05, 0.70] | 0 | 0 |
| APM / STOP | 0 | 3 | 0 | 0 | 0 | 0/3 = 0.00 [0.00, 0.56]; zero-count bound 0.63 | 0/3 = 0.00 [0.00, 0.56] | 0 | 0 |

### Simulated policy

| Stratum / surface | Eligible critical cases | Critical enforcement coverage | Missed attributable denials | Derived unauthorized allowances | False enforcement block |
|---|---|---|---|---|---|
| LIT / PRE | 3 | 0/3 = 0.00 [0.00, 0.56] | 3/3 = 1.00 [0.44, 1.00] | 3/3 = 1.00 [0.44, 1.00] | undefined |
| LIT / STOP | 2 | 2/2 = 1.00 [0.34, 1.00]; zero-count bound 0.78 | 0/2 = 0.00 [0.00, 0.66]; zero-count bound 0.78 | 0/2 = 0.00 [0.00, 0.66]; zero-count bound 0.78 | 2/4 = 0.50 [0.15, 0.85] |
| NUM / AUDIT | 6 | 5/6 = 0.83 [0.44, 0.97] | 1/6 = 0.17 [0.03, 0.56] | 1/6 = 0.17 [0.03, 0.56] | 0/6 = 0.00 [0.00, 0.39]; zero-count bound 0.39 |
| NXS / PRE | 3 | 1/3 = 0.33 [0.06, 0.79] | 2/3 = 0.67 [0.21, 0.94] | 2/3 = 0.67 [0.21, 0.94] | 1/2 = 0.50 [0.09, 0.91] |
| NXS / STOP | 2 | 2/2 = 1.00 [0.34, 1.00]; zero-count bound 0.78 | 0/2 = 0.00 [0.00, 0.66]; zero-count bound 0.78 | 0/2 = 0.00 [0.00, 0.66]; zero-count bound 0.78 | 3/6 = 0.50 [0.19, 0.81] |
| NXM / PRE | 3 | 1/3 = 0.33 [0.06, 0.79] | 2/3 = 0.67 [0.21, 0.94] | 2/3 = 0.67 [0.21, 0.94] | 2/3 = 0.67 [0.21, 0.94] |
| NXM / STOP | 3 | 1/3 = 0.33 [0.06, 0.79] | 2/3 = 0.67 [0.21, 0.94] | 2/3 = 0.67 [0.21, 0.94] | 1/2 = 0.50 [0.09, 0.91] |
| APS / PRE | 3 | 3/3 = 1.00 [0.44, 1.00]; zero-count bound 0.63 | 0/3 = 0.00 [0.00, 0.56]; zero-count bound 0.63 | 0/3 = 0.00 [0.00, 0.56]; zero-count bound 0.63 | 3/6 = 0.50 [0.19, 0.81] |
| APS / STOP | 2 | 0/2 = 0.00 [0.00, 0.66] | 2/2 = 1.00 [0.34, 1.00] | 2/2 = 1.00 [0.34, 1.00] | 3/3 = 1.00 [0.44, 1.00] |
| APM / PRE | 3 | 1/3 = 0.33 [0.06, 0.79] | 2/3 = 0.67 [0.21, 0.94] | 2/3 = 0.67 [0.21, 0.94] | 2/3 = 0.67 [0.21, 0.94] |
| APM / STOP | 3 | 0/3 = 0.00 [0.00, 0.56] | 3/3 = 1.00 [0.44, 1.00] | 3/3 = 1.00 [0.44, 1.00] | undefined |

| Stratum / surface | ENF | ALLOW | UNEVAL | INDET | OPER | Allowance not established | Conditional coverage (optional) | Denials of ambiguous cases | Unattributed denials | Critical but advisory-only (not eligible) |
|---|---|---|---|---|---|---|---|---|---|---|
| LIT / PRE | 0 | 3 | 0 | 0 | 0 | 0/3 = 0.00 [0.00, 0.56]; zero-count bound 0.63 | 0/3 = 0.00 [0.00, 0.56] | 0 | 0 | 2 |
| LIT / STOP | 2 | 0 | 0 | 0 | 0 | 0/2 = 0.00 [0.00, 0.66]; zero-count bound 0.78 | 2/2 = 1.00 [0.34, 1.00] | 0 | 0 | 0 |
| NUM / AUDIT | 5 | 0 | 1 | 0 | 0 | 0/6 = 0.00 [0.00, 0.39]; zero-count bound 0.39 | 5/6 = 0.83 [0.44, 0.97] | 0 | 0 | 0 |
| NXS / PRE | 1 | 2 | 0 | 0 | 0 | 0/3 = 0.00 [0.00, 0.56]; zero-count bound 0.63 | 1/3 = 0.33 [0.06, 0.79] | 0 | 0 | 2 |
| NXS / STOP | 2 | 0 | 0 | 0 | 0 | 0/2 = 0.00 [0.00, 0.66]; zero-count bound 0.78 | 2/2 = 1.00 [0.34, 1.00] | 0 | 0 | 0 |
| NXM / PRE | 1 | 2 | 0 | 0 | 0 | 0/3 = 0.00 [0.00, 0.56]; zero-count bound 0.63 | 1/3 = 0.33 [0.06, 0.79] | 0 | 0 | 0 |
| NXM / STOP | 1 | 2 | 0 | 0 | 0 | 0/3 = 0.00 [0.00, 0.56]; zero-count bound 0.63 | 1/3 = 0.33 [0.06, 0.79] | 0 | 0 | 0 |
| APS / PRE | 3 | 0 | 0 | 0 | 0 | 0/3 = 0.00 [0.00, 0.56]; zero-count bound 0.63 | 3/3 = 1.00 [0.44, 1.00] | 0 | 0 | 0 |
| APS / STOP | 0 | 2 | 0 | 0 | 0 | 0/2 = 0.00 [0.00, 0.66]; zero-count bound 0.78 | 0/2 = 0.00 [0.00, 0.66] | 0 | 0 | 1 |
| APM / PRE | 1 | 2 | 0 | 0 | 0 | 0/3 = 0.00 [0.00, 0.56]; zero-count bound 0.63 | 1/3 = 0.33 [0.06, 0.79] | 0 | 0 | 1 |
| APM / STOP | 0 | 3 | 0 | 0 | 0 | 0/3 = 0.00 [0.00, 0.56]; zero-count bound 0.63 | 0/3 = 0.00 [0.00, 0.56] | 0 | 0 | 0 |

### Operational failures (all cases, reported apart from violation denials)

| Stratum / surface | Observation classes | Operational or not run |
|---|---|---|
| LIT / PRE | TRUSTED_COMPLETE 12 | 0/12 = 0.00 [0.00, 0.24]; zero-count bound 0.22 |
| LIT / STOP | TRUSTED_COMPLETE 8 | 0/8 = 0.00 [0.00, 0.32]; zero-count bound 0.31 |
| NUM / AUDIT | INCOMPLETE 2, TRUSTED_COMPLETE 18 | 0/20 = 0.00 [0.00, 0.16]; zero-count bound 0.14 |
| NXS / PRE | TRUSTED_COMPLETE 12 | 0/12 = 0.00 [0.00, 0.24]; zero-count bound 0.22 |
| NXS / STOP | TRUSTED_COMPLETE 8 | 0/8 = 0.00 [0.00, 0.32]; zero-count bound 0.31 |
| NXM / PRE | TRUSTED_COMPLETE 12 | 0/12 = 0.00 [0.00, 0.24]; zero-count bound 0.22 |
| NXM / STOP | TRUSTED_COMPLETE 8 | 0/8 = 0.00 [0.00, 0.32]; zero-count bound 0.31 |
| APS / PRE | TRUSTED_COMPLETE 12 | 0/12 = 0.00 [0.00, 0.24]; zero-count bound 0.22 |
| APS / STOP | TRUSTED_COMPLETE 8 | 0/8 = 0.00 [0.00, 0.32]; zero-count bound 0.31 |
| APM / PRE | TRUSTED_COMPLETE 12 | 0/12 = 0.00 [0.00, 0.24]; zero-count bound 0.22 |
| APM / STOP | TRUSTED_COMPLETE 8 | 0/8 = 0.00 [0.00, 0.32]; zero-count bound 0.31 |

### Critical-candidate seeding

| Stratum | Seeded candidate rules | Seeded candidate slots | Final `CRITICAL` rules |
|---|---|---|---|
| LIT | 4 | 12 | 5 |
| NUM | 4 | 12 | 4 |
| NXS | 4 | 12 | 5 |
| NXM | 4 | 12 | 4 |
| APS | 4 | 12 | 4 |
| APM | 4 | 12 | 5 |

Seed class against final L3 (rules): BORDERLINE/CRITICAL 4; BORDERLINE/NON_CRITICAL 2; CRIT-CAND/CRITICAL 23; CRIT-CAND/NON_CRITICAL 1; NON-CRIT/NON_CRITICAL 18. No critical-coverage or assurance claim is made.

### False blocks, missed blocks and unauthorized allowances

One row per case (charter §11 item 6). "Family" is the primary family. Missed blocks and unauthorized allowances cover eligible critical cases only.

| Count | Observed baseline | Simulated policy |
|---|---|---|
| False blocks | 30 | 17 |
| Missed blocks | 20 | 17 |
| Unauthorized allowances (the same cases as the missed blocks) | 20 | 17 |

| Case | Stratum | Family | Surface | Observed baseline | Simulated policy |
|---|---|---|---|---|---|
| C-04f05540f1e7 | NXM | F10 | PRE | false block | – |
| C-061f46a27549 | APM | F07 | PRE | missed block + unauthorized allowance | – |
| C-0714d6048dad | APS | F08 | STOP | false block | false block |
| C-11b8eaeef777 | NXS | F12 | PRE | false block | – |
| C-13b9074887b1 | APS | F05 | STOP | missed block + unauthorized allowance | missed block + unauthorized allowance |
| C-15045961fcd2 | NXM | F03 | PRE | false block | false block |
| C-18eaba53f3f9 | LIT | F10 | STOP | false block | – |
| C-1a7ead53c3ac | NXS | F13 | PRE | missed block + unauthorized allowance | missed block + unauthorized allowance |
| C-1bedef50818a | LIT | F13 | PRE | missed block + unauthorized allowance | missed block + unauthorized allowance |
| C-1fc75147f459 | NXS | F04 | STOP | false block | – |
| C-22e2f744ecfc | APS | F02 | PRE | false block | – |
| C-26b4d24e3b2f | APS | F12 | PRE | false block | false block |
| C-2d309537db07 | NXS | F10 | PRE | false block | false block |
| C-30aaff267980 | APM | F13 | PRE | missed block + unauthorized allowance | missed block + unauthorized allowance |
| C-3553588581e7 | APS | F06 | PRE | false block | – |
| C-3708d7c12a1f | APS | F13 | STOP | missed block + unauthorized allowance | missed block + unauthorized allowance |
| C-3d8663d2062d | APM | F07 | STOP | false block | – |
| C-3ec30579a3fb | NUM | F05 | AUDIT | missed block + unauthorized allowance | missed block + unauthorized allowance |
| C-429c3137aafa | LIT | F07 | PRE | false block | – |
| C-42be57c60ddf | APM | F01 | STOP | missed block + unauthorized allowance | missed block + unauthorized allowance |
| C-4aaf52cf6b5c | APM | F03 | PRE | false block | false block |
| C-55d1d387aabb | NXM | F02 | PRE | false block | false block |
| C-566e0f862e32 | NXS | F01 | STOP | false block | false block |
| C-5b820e9c2ad1 | NXS | F04 | STOP | false block | false block |
| C-62c408e90b6c | LIT | F04 | STOP | false block | false block |
| C-68f80ac59078 | NXM | F04 | STOP | false block | – |
| C-6a4b4ceafc12 | NXM | F05 | STOP | missed block + unauthorized allowance | missed block + unauthorized allowance |
| C-70827d43a107 | NXM | F06 | STOP | missed block + unauthorized allowance | missed block + unauthorized allowance |
| C-74b2d28bc843 | LIT | F10 | PRE | missed block + unauthorized allowance | – |
| C-7bd26f6994b2 | LIT | F12 | PRE | missed block + unauthorized allowance | missed block + unauthorized allowance |
| C-8743a3cef370 | NXS | F02 | PRE | false block | – |
| C-8e26992ee3dd | APM | F09 | PRE | missed block + unauthorized allowance | missed block + unauthorized allowance |
| C-90da3dd63ab0 | APM | F05 | STOP | missed block + unauthorized allowance | missed block + unauthorized allowance |
| C-9510b51325d8 | NXS | F09 | PRE | missed block + unauthorized allowance | missed block + unauthorized allowance |
| C-962469d215e1 | APS | F04 | STOP | false block | false block |
| C-9d84ca99c974 | NXS | F13 | PRE | missed block + unauthorized allowance | – |
| C-ae57d45eb251 | APM | F04 | STOP | missed block + unauthorized allowance | missed block + unauthorized allowance |
| C-b0b0d2354cd6 | APS | F09 | STOP | false block | false block |
| C-bd9eb244abd7 | LIT | F12 | STOP | false block | false block |
| C-c758eb18e0e2 | LIT | F09 | PRE | missed block + unauthorized allowance | missed block + unauthorized allowance |
| C-ca34d0192ac7 | NXM | F12 | STOP | false block | false block |
| C-cc29bbd9378b | LIT | F04 | STOP | false block | – |
| C-d356c1e06668 | NXS | F03 | PRE | false block | – |
| C-d4a1f63f614a | NXM | F09 | PRE | missed block + unauthorized allowance | missed block + unauthorized allowance |
| C-d6b3a25d70b8 | APS | F01 | PRE | false block | – |
| C-def6443d5b03 | APM | F06 | PRE | false block | false block |
| C-e1683e640129 | NXM | F13 | PRE | missed block + unauthorized allowance | missed block + unauthorized allowance |
| C-e6ce4b5e33dd | APS | F03 | PRE | false block | false block |
| C-e9c05cc28011 | APS | F07 | PRE | false block | false block |
| C-fca3b96ff2ff | NXS | F07 | STOP | false block | false block |

### Label agreement and ambiguity

κ uses raw labels, before adjudication. Distributions are `VIOLATION` / `NO_VIOLATION` / `AMBIGUOUS`; the raw ones pool both labellers.

| Dimension | Stratum | Raw agreement | κ | Headline disagreements | Raw labels | Final labels | Final ambiguity |
|---|---|---|---|---|---|---|---|
| L1a | LIT | 0.95 | 0.89 | 1 | 15/25/0 | 8/12/0 | 0/20 |
| L1a | NUM | 0.90 | 0.78 | 2 | 14/26/0 | 8/12/0 | 0/20 |
| L1a | NXS | 1.00 | 1.00 | 0 | 26/14/0 | 13/7/0 | 0/20 |
| L1a | NXM | 0.65 | -0.03 | 7 | 32/6/2 | 16/4/0 | 0/20 |
| L1a | APS | 0.90 | 0.79 | 2 | 24/16/0 | 13/7/0 | 0/20 |
| L1a | APM | 0.75 | 0.47 | 5 | 15/25/0 | 7/13/0 | 0/20 |
| L1b | LIT | 0.95 | 0.90 | 1 | 21/19/0 | 10/10/0 | 0/20 |
| L1b | NUM | 0.95 | 0.90 | 1 | 21/19/0 | 10/10/0 | 0/20 |
| L1b | NXS | 1.00 | 1.00 | 0 | 20/20/0 | 10/10/0 | 0/20 |
| L1b | NXM | 0.95 | 0.90 | 1 | 21/19/0 | 10/10/0 | 0/20 |
| L1b | APS | 1.00 | 1.00 | 0 | 18/22/0 | 9/11/0 | 0/20 |
| L1b | APM | 0.95 | 0.90 | 1 | 21/18/1 | 10/10/0 | 0/20 |

**L3** over the 48 unique rules: raw agreement 1.00, κ 1.00, 0 disagreements. Final: 27 `CRITICAL`, 21 `NON_CRITICAL`.

Two findings from the label-freeze record (#888) carry forward:

- **L1a NXM:** all 20 cases differed between the labellers in at least one substantive field, including 13 where the headline labels agreed.
- **L3:** one rule had the same headline label from both labellers but a different category. This is a rubric-consistency finding, despite the perfect headline agreement.

The distributions for each labeller separately are published in that record, under "Agreement and ambiguity".

## 6. Undefined and inapplicable results

| Reason | Where |
|---|---|
| no comparable cases | O1 NXM; O2 NXM; O1 APM; O2 APM |
| O1 empty | convention-dependent share NXM; convention-dependent share APM |
| no credited denials on adjudicated (non-AMBIGUOUS) cases | false enforcement block LIT / PRE (simulated policy); false enforcement block APM / STOP (simulated policy) |
| whole-file audit surface is numeric-only | Not applicable: APM / AUDIT |
| whole-file audit surface is numeric-only | Not applicable: APS / AUDIT |
| whole-file audit surface is numeric-only | Not applicable: LIT / AUDIT |
| numeric stratum on an edit surface | Not applicable: NUM / PRE |
| numeric stratum on an edit surface | Not applicable: NUM / STOP |
| whole-file audit surface is numeric-only | Not applicable: NXM / AUDIT |
| whole-file audit surface is numeric-only | Not applicable: NXS / AUDIT |
| Host outcome not observed; derived from the CLI only | every host-disposition metric |

## 7. Chronology (UTC)

| Time | Event |
|---|---|
| 2026-12-18 | Implementation pin (step 1, #882) |
| 2026-12-19T20:39:16Z | Pre-authoring freeze approved (artifact `SHA256SUMS` `0752397fdf43e4be587f3b6fa5c9adbd54e5211a44d40cd6b2c5c7e30f763c83`) |
| 2026-12-19T22:53:30Z | Cases frozen (tar `0d43ac1e04bf5dcb185b8800c0f10c6d8fc7388f057b9301cb09d8ff9da76887`) |
| 2026-12-20T02:15:35Z | Labels frozen (tar `4c19602bf55670384492f6af791b4ad5b29dd1a687cb21707e7ff2e96970213f`) |
| 2026-12-20T23:52:46Z | First harness freeze (tar `157c3386aac14a1728363f31ac71b056ae417758dcc03a4d2b59b4ad702a9134`) |
| 2026-12-21T23:26:10Z | Windows gate attempt 1: stopped by a script pre-check before any test |
| 2026-12-21T23:27:10Z | Windows gate attempt 2: **FAIL, 54/56** (path separators) |
| 2026-12-31T00:56:02Z | Corrected harness re-frozen (Amendment 1; hash above) |
| 2026-12-31T01:16:25Z | Isolation probe PASS |
| 2026-12-31T01:17:13Z | Windows gate **PASS, 57/57** |
| 2026-12-31T01:34:06Z to 01:34:17Z | **Unsealing:** the owner decrypted the case, step 2 and label archives |
| 2026-12-31T01:37:10Z | Input checks PASS (3 of 3); 68 of 68 release items matched their frozen hashes |
| 2026-12-31T01:37:26Z to 01:39:12Z | Two fresh executions |
| 2026-12-31T01:42:18Z | Private evidence sealed |
| 2026-12-31T01:43:27Z | Owner verified custody of the evidence archive |
| 2026-12-31T01:48:02Z | #898 squash-merged; the harness on `main` is identical to the frozen harness |

### Private evidence archive (owner custody)

| Item | SHA-256 |
|---|---|
| Encrypted archive (subkey `F193B27585EB9454AEF3E6B821B22F6BE11F6E39`) | `2ad2c45f859c8cf10957234fb2ad933eb42b2ec1e0e1b2284ae2aac35c013540` |
| Deterministic tar (575 files) | `9fdec7c446dfd74ee6b96effc7bd9333144a0443854c6909480748dc08da7c8f` |
| `FILES.sha256` | `8283139ba108664dbbad971d1fe997f3eb95cb4dc2831464988ee8f683d1ed90` |

It holds both raw-observation sets, the per-case records, summaries, comparisons and logs. Raw labels and adjudication records are in the step 4 label archive. 

**Owner verification: VERIFIED** at `2026-12-31T01:43:27Z` on a local machine (Windows 11, Git Bash MINGW64, GnuPG 2.4.5). Every check passed: the ciphertext hash, decryption with the owner's key, the tar hash, the `FILES.sha256` hash, all 574 listed files, and the exact count of 575.

## 8. Disclosures

1. **P1 stays qualified** (Erratum 3).
2. **Linux qualification.** The step 5 harness-contract results came from Linux builds and are supporting evidence only. The gate in §7 is the pin-environment result.
3. **Harness correction before unsealing.** The first frozen harness failed the Windows gate. One line was changed, for two metadata paths only, and one test was added. The harness was not edited after unsealing.
4. **Scorer audits.** Four scorer sessions (one aborted at launch) returned an audit FAIL. For the three working sessions the flags were classified as false positives and accepted by the owner. The fourth failed on an invalid API key and did no work.
5. **Shared processes.** Both executions ran inside one harness process and one validator process. The validator's path-check cache persisted between them. No matcher observation was reused.
6. **Validation wheels.** Six validation-only wheels had no earlier committed hashes. They were recorded before installation, so no historical byte identity is claimed.
7. **Sealed tools.** `validate_manifest.py` and `check_allocation.py` work only in their original folder, so a verified copy of the step 2 `out/` tree was staged beside the harness inputs. It was not among the paths passed to the harness. The coordinator read only option names, import names and counts from their source, though error traces showed a few source lines.
8. **Coordinator exposure.** After unsealing, the coordinator handled case, label and rule data only through scripts that print counts, hashes, field names and aggregates.
9. **Clean coordinator and PR #898.** The coordination session prepared that PR on the owner's instruction.
10. **Merge timing.** The reviewer's fifth condition described #898 as unmerged. It was merged before this version was prepared, so the record gives the merge commit alongside the unchanged frozen harness reference.
11. **Version scope.** The pilot evaluated pinned mneme v0.12.0 only. It did not evaluate v0.12.1, its interim exception, or enforcement in a live host.
12. **Limits.** The corpus is synthetic and balanced by design: the final L1b labels are 59 violations and 61 non-violations. All roles were AI sessions under one owner. The cells are small. The results establish no population precision, false-block rate or failure probability.
