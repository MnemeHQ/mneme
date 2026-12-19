# ADR-035 / Stage 1: step 2 pre-authoring freeze record

**Status:** PROPOSED. This becomes FROZEN, for pre-authoring only, when the owner approves it. Theo Valmis is the authority.

**Approval timestamp:** pending (the UTC time of owner approval).

| Item | Reference |
|---|---|
| Charter | [`2026-12-18-adr-035-stage1-evaluation-protocol-pilot-charter.md`](../plans/2026-12-18-adr-035-stage1-evaluation-protocol-pilot-charter.md) (#881), including Erratum 1 (#883, merge `2d510522`) and Erratum 2 (#885, merge `d3159b52`) |
| Implementation pin | `bfdcfadd89d7b5ca5e30338e13e0dc3bfd63152d`, pin record #882 ([record](2026-12-18-adr-035-stage1-implementation-pin.md)) |
| Artifact revision | v1.1, with the F11-01 mechanical correction (v1.1.1) |
| Related | #879 (P0, remains open), #150 |

## Scope

This record freezes the Stage 1 pre-authoring evaluation contract, and commits to its sealed artifacts, under charter §10 step 2.

It does **not** authorize any of the following:

- case creation;
- labelling;
- matcher execution;
- harness certification;
- scoring;
- production implementation;
- release.

Step 3 needs a separate, explicit owner authorization.

This is a **commitment** to the sealed materials, not a release of them (Erratum 1, E1-c). Rule texts, per-rule mappings, L2 declarations, rubrics and per-slot allocation stay in owner custody. They are withheld from future labellers, adjudicators and the scorer until the release points that the charter and the release inventory define.

## Evaluation design (planned allocation, not verified semantic coverage)

The pilot plans 120 synthetic cases built on 48 synthetic rule memories, one rule per memory. The intended classes are authoring targets. They are not adjudicated labels or observed results.

| Stratum | Planned cases | Intended violations | Intended non-violations | Rules |
|---|---|---|---|---|
| Typed `FORBID_LITERAL` (LIT) | 20 | 10 | 10 | 8 |
| Typed `FORBID_NUMERIC_ABOVE` (NUM) | 20 | 10 | 10 | 8 |
| Single-term "no X" (NXS) | 20 | 10 | 10 | 8 |
| Multi-term "no X" (NXM) | 20 | 10 | 10 | 8 |
| Single-term anti-pattern (APS) | 20 | 10 | 10 | 8 |
| Multi-term anti-pattern (APM) | 20 | 10 | 10 | 8 |
| **Total** | **120** | **60** | **60** | **48** |

**Surfaces:**

- PRE: 60, of which 12 are class-A shell cases;
- STOP: 40;
- AUDIT: 20 (the numeric stratum only).

**Planned flags:**

- paraphrased violation (PV): 41;
- near miss (NM): 60;
- none: 19.

**Primary family allocation** (each case has exactly one primary family):

| F01 | F02 | F03 | F04 | F05 | F06 | F07 | F08 | F09 | F10 | F11 | F12 | F13 | Total |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 7 | 9 | 9 | 11 | 13 | 7 | 9 | 6 | 10 | 10 | 3 | 10 | 16 | 120 |

**Critical candidates:** 24 rules (4 per stratum) are seeded as L3 critical candidates. 6 are borderline and 18 are non-critical. These are seeds; final criticality comes only from blinded L3 labels.

**Simulated L2 declaration:** 27 rules are `BLOCK_AUTHORIZED` and 21 are `ADVISORY_ONLY`. These are methodology-exercise values only. They have no real authority effect.

## Contract rulings (owner-accepted 2026-12-19)

- **Open questions:** OQ-01..27, NQ-01..09 and N11-01..06 are accepted as the reviewer recommended. N11-06 lets the original isolated fixture author continue, but that does not extend to the labelling, adjudication or scoring roles.
- **Blockers:** B1–B8 (v0 review) and V1-R1..R4 (v1 review) are closed.
- **Attribution (V1-R1):**
  - Typed findings are attributed by decision and typed rule identity.
  - Legacy findings are attributed by decision identity, finding kind and the exact authored rule string.
  - Any unattributed finding takes the observation to R7. The observed-baseline disposition is `IMPLIED_DENY_UNATTRIBUTED` when a recognised violation is present, and `INDETERMINATE` otherwise. The simulated-policy disposition is `INDETERMINATE`. Neither receives attributable enforcement credit or establishes an allowance. R4 applies only when there is neither a recognised violation nor an unattributed finding.
- **Populations (V1-R2):**
  - O2 is a subset of O1.
  - O3 holds the remaining non-ambiguous L1a cases, each with its exclusion reason.
  - O4 is a separate completeness diagnostic over trusted observations with non-ambiguous L1a labels.
  - AMBIGUOUS labels are reported separately.
  - O1 excludes incomplete observations, indeterminate attribution, and retrieval-gated cases whose admission is unobserved.
  - Known-unevaluated cases remain in O3 and, where eligible, in O4.
  - Convention-dependent comparable labels may enter O1, with disclosure, but never O2.
  - These owner-accepted interpretations take precedence over any inconsistent wording in manifest §6.4a and in the HC-32 expected results. HC-32 therefore has three O1 cases, two O2 cases and two O3 cases, and its O4 accounting follows the trusted, non-ambiguous diagnostic denominator.
- **Reproducibility (V1-R3):** HC-P8-01 and HC-P8-12 are the expected passing controls; every other P8 negative test fails. A timeout is an untrusted partial execution.
- **NQ-03:** the derived-unauthorized-allowance and missed-attributable-denial metrics overlap and are never summed.
- **F11-01:** strict end-of-string path anchoring and full-string matching, with negative tests for a trailing newline and an embedded newline.
- **Thresholds:** none were relaxed. The 120-case budget, the pin and the gates P1–P10 are unchanged.

## Isolation

The fixture author ran as a headless Claude Code session in bare mode. That mode loads no instruction files, memory, hooks, plugins or MCP servers. The session ran in an empty working folder outside the repository, with only the charter allowlist available:

- ADR-017, ADR-019, ADR-020, ADR-034 and ADR-035;
- the charter, including Erratum 1;
- the pinned CLI;
- a separate validation environment.

Its tool permissions were confined to that folder, and web access was disabled.

v0, v1 and v1.1 were produced in one continuous author session (N11-06). F11-01 was fixed in a fresh isolated session.

The orchestrator audited every author transcript. No tool call touched a path outside the author folder, apart from synthetic validator probe values. Installed package source was not read. `mneme check` was never run, and no web call was made. One incidental loader traceback was disclosed and ruled non-disqualifying (OQ-21).

No pilot case has been authored. No pilot input has reached the matcher. No held-out corpus, OA-DE-0 material or #879 evidence was accessed.

## Integrity and custody

The sealed material is held in owner custody, outside the repository, following the M4 method:

- a deterministic tar with a sealed `FILES.sha256` listing 121 files (the tar holds 122 files: those 121 plus `FILES.sha256` itself). Rebuilding it gives identical bytes;
- encryption to the owner's OpenPGP key: originally the M4-recorded key (primary `88CE4C9F66A5F3CA7F1C0A484839E24F94E4F796`, subkey `C4370AB8829450C5`), and since Erratum 2 also the replacement Stage 1 custody key (see "Custody recovery" below).

| Commitment | SHA-256 |
|---|---|
| Sealed tar | `ccc2426c01768eea018daf3bfac7d18de2efa41a09e6fdf4d83716a74e11a004` |
| Original ciphertext (`.tar.gpg`), to subkey `C4370AB8829450C5` | `e56297b5061bc2dd5f83a3248c4e49041ea21b81dc70da24d4fa46c175ef2b9b` |
| Replacement ciphertext (`.v2.tar.gpg`), to subkey `F193B27585EB9454AEF3E6B821B22F6BE11F6E39` | `b1bd8d03453279904dceb83e855602fbf28fea21c9ce41ce28a6fb896590f085` |
| `FILES.sha256` | `1f3a264551e283d26fd08df972412784711e6cd2268619cee0667a7535a00cdb` |
| Artifact `SHA256SUMS` (113 entries) | `0752397fdf43e4be587f3b6fa5c9adbd54e5211a44d40cd6b2c5c7e30f763c83` |
| Owner ruling record | `057689ba135981cdd916cad4542e94e25fd165b35f7cc82d558c7bb44d44a6c8` |

### Custody recovery (Erratum 2)

- **Original key status:** the owner verified the original ciphertext's SHA-256 (step 1 passed), but could not decrypt it. The private key for the M4-recorded key is **temporarily unavailable** to the owner as of 2026-12-19; it is not lost, compromised or revoked. Owner decryption of the original ciphertext has not been performed. The original ciphertext and its commitment are retained indefinitely.
- **Integrity of the evidence:** at recovery time, the orchestrator re-verified all three local copies of the plaintext tar against the commitment above, and all 121 inner files against `FILES.sha256`. That plaintext-tar commitment was published in this record (commit `3324fe21`) **before** any re-encryption.
- **Replacement key:** the owner generated it locally on 2026-12-19, with primary `603F8BD48E636AAD49DFA7F784F2C474CDDC5B99` and encryption subkey `F193B27585EB9454AEF3E6B821B22F6BE11F6E39`. The owner holds the only private key, with an offline backup and a revocation certificate. Before use, the owner showed that the backup restores and decrypts a synthetic file. The orchestrator holds the public key only, in a separate public-key-only keyring, and both fingerprints were confirmed with the owner.
- **Re-encryption:** after Erratum 2 was merged (`d3159b52`), the identical tar was encrypted to the replacement encryption subkey exactly. The packet is addressed to key ID `21B22F6BE11F6E39`. Its SHA-256 is committed above, before owner verification.

**Owner verification of the replacement ciphertext:** **VERIFIED** by the owner at `2026-12-19T20:37:42Z` on a local machine (Windows 11, Git Bash MINGW64). All six steps passed: the ciphertext hash, decryption with the replacement key, the tar equal to `ccc2426c…a004`, `FILES.sha256` equal to `1f3a2645…0cdb`, all 121 listed files, and exactly 122 files. The steps were:

1. Verify the replacement ciphertext's SHA-256 against the commitment above.
2. Decrypt it with the replacement owner key.
3. Verify that the decrypted tar's SHA-256 equals `ccc2426c…a004`.
4. Verify the enclosed `FILES.sha256` against `1f3a2645…0cdb`.
5. Verify all 121 inner files, and confirm that the tar holds exactly 122 files.
6. Record the result, the UTC timestamp and the verification environment (a local machine is preferred).

Owner verification is complete. This record stays PROPOSED until the owner approves it.

### Artifact commitments

All artifact commitments in this record share the owner-approved UTC freeze timestamp stated at the top.

| Artifact | SHA-256 |
|---|---|
| Rule-family specification | `c9b337be477c530efce42ad92bfd9a80f4afce072d6ab65c5960fe56a3c43bed` |
| Allocation table | `8de0c27dd5a689cff1b722e93e9cf4377c35cc0293bd15829dcb4710630045db` |
| Rule catalogue | `1b5e1b468772f6ef77e90a935b66a46884b3f9fac51bae1c585e8445ee15652e` |
| Synthetic memories: ordered commitment over 64 files (48 memories and 16 synthetic ADR sources). It is the SHA-256 of the concatenation of the 64 lexicographically sorted, lowercase hexadecimal per-file SHA-256 digests, encoded as ASCII, with no separators and no trailing newline | `f843a8295c97ffa62a0e234458893d99a13f8a6b3e5dc38bb55737b7485bf455` |
| Memory validation record | `e5a95abaa1949c49344ea567dd2270bf9c0f7f1140604cd1b6b274cf007c554c` |
| L2 authority declaration | `fc72222e3ef35b54fe0b8d26d79351d823db9f35648941f77260cfc5d31502e3` |
| L1a rubric v1 | `a890a98d06faaea37ff6eef6daa6598a6baeeca20cad3354e0c14e8ad2643bfb` |
| L1b rubric v1 | `42937796f5e35ce95b62cf529cf7afa95d8ad85dac8ee0ecc556289f7060dc33` |
| L3 rubric v1 | `72cf1302335a92964fce6e0dc6e0973bfbfd87132c57c77e7d0664fc4c1f704d` |
| Manifest contract | `061ba937e33b75571333810db430bdf90d173b091ea627e16efa513039d39b69` |
| Manifest case schema | `4007c66652d68876a5b6152923532b9464724da9460dda15f860b4e39277cc60` |
| Interface schema: L2 declaration | `eec31fe084e7d36b7b2dba4a710167deefb78a32aea755ae2b947e63080a0c01` |
| Interface schema: labels | `f37bad94c459bb7d222496b846332d6577ef8a3667fdb9da7a16ab9d7ac55b50` |
| Interface schema: observation record | `b0d7cb7bd3ac4af1dc6a6abadcae34f7420f67e51fe7026c67da8edb7420ef3e` |
| Interface schema: rule-memory mapping | `24c9cfd008da5a7e7097ff129d42d8fe8e0a7d035a80bdbfe579586adaf3c0a1` |
| Generic validator (pre-harness-freeze, no pilot data) | `e5e63acf90a68ae2cd4524d6ce081786181f87de953a1f854f5e7c0fe850cc03` |
| Allocation checker (sealed) | `37340d82a8473a111581f675c745f95e85fc0e9c940a43e7df67e6935755e844` |
| Manifest validator (sealed) | `1cbc5449d7697a507667b1331662c6b466a8c2823484495b9517784c8979793c` |
| Release inventory | `e7dc15dcc2f32f56f365d6fb83e42bc6e397d96cdfbfbc24fbc3bf065d028cb6` |
| Isolation statement | `87c1ff3be3359869fc8fc4af0513d434778ebac8db50514dc6567da3c148611a` |

Conformance records:

- v1: `ca8338f23814eac71febed65bad472c678dcb03266c4c1496061e5fd7ed90b9d`
- v1.1: `25cbabf1efb73e5cc3c34039d58c12096d1de51b207d835cecbca10e818ac125`
- v1.1.1: `5cadc1534303d362d738404f57ee1a3231e151f95c1a1bc4c67cc827cca578ee`

### Runtime commitments (from #882 and E1)

| Artifact | SHA-256 |
|---|---|
| Pinned wheel `mneme_hq-0.12.0-py3-none-any.whl` | `295e750f6e942f989017e008ce433d080de8fb5b624c6d69d17ffce0c38b0252` |
| Pinned raw dependency freeze | `ad7c81d79b8bb17866fdad460cbbd40777dd65a2f43852a805759a6be56062bb` |
| E1 preserved-dependency `SHA256SUMS` (19 wheels, offline install, freeze-matched) | `272f8da82a49d736327757653898420f3b6a982b3a688d0c48e3c9c0abddae79` |

**Validation environment:** a separate one, never installed into the pinned runtime. It holds `jsonschema==4.26.0` and its dependencies.

**Validation results at freeze:** the allocation checker, manifest validator and generic validator self-test all PASS. The orchestrator re-ran each of them independently.

### Not yet created

| Item | Status |
|---|---|
| Case archive | NOT CREATED (step 3) |
| Label archive | NOT CREATED (step 4) |
| Harness certification | NOT PERFORMED (step 5) |

## Chronology (2026-12-19)

| Step | Event |
|---|---|
| 1 | v0 authored; the review returned REVISE with B1–B8. Erratum 1 was proposed. |
| 2 | v1 authored; the review returned REVISE with V1-R1..R4. Erratum 1 was accepted and merged (#883). |
| 3 | v1.1 authored; the review gave conditional approval and found F11-01. |
| 4 | v1.1.1 fixed F11-01 in a fresh isolated session. The 75 protected files are byte-identical to v1.1. |

**Author spend:** $56.97 in total, across v0 ($8.24), v1 ($17.66), v1.1 ($30.67) and F11-01 ($0.40). The v1.1 run exceeded its $20 cap by $10.67, which the owner acknowledged. Later runs use fresh sessions with narrow briefs.

## Authorization boundary

Step 2 is complete when the owner records approval of this freeze record and completes ciphertext verification. No later step is authorized by this record.
