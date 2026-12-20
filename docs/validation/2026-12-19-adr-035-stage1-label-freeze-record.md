# ADR-035 / Stage 1: step 4 label-freeze record

**Status:** **FROZEN**. The owner, Theo Valmis, verified custody and approved this record.

**Label-freeze timestamp (owner approval):** `2026-12-20T02:15:35Z`

The label-archive ciphertext commitment below was published before the owner verified it (charter §11, Erratum 2).

| Item | Reference |
|---|---|
| Implementation pin | `bfdcfadd89d7b5ca5e30338e13e0dc3bfd63152d` (#882) |
| Pre-authoring freeze | step 2 freeze record (#884, merge `76875b61`) |
| Case freeze | step 3 case-freeze record (case ciphertext `57d486f8ecb86a86b578c673ea18c8b2682fceff8353467edbe885554fef9fcb`) |
| Charter | pilot charter, including Erratum 1 (#883), Erratum 2 (#885) and Erratum 3 (#886); repository copy at `737136ec` |
| Step 4 plan | plan v2 (SHA-256 `55963489f4bc2be26eb60ae07f75957cbed7272b83844403a65bd9858d56257a`) and Addendum 1 (`28f68a26bb195dbf37c73bcc8a932cb34fc5a7329327e404a57e1f9c88dd7810`), reviewer-approved and owner-approved |
| Related | #879 (P0, remains open), #150 |

## Scope

This record covers charter §10 step 4 only:

- the isolated L1a, L1b and L3 labelling passes;
- adjudication, one dimension at a time;
- the separately sealed label archive.

It is **metadata only**. It contains no case text, no rule text, no labels or rationales for any individual case or rule, and no alias maps.

**Not done in step 4:**

- no pilot case was given to the matcher;
- no harness was written (step 5);
- no scoring was done (step 6).

L2 was not relabelled. It remains the frozen step 2 declaration (27 `BLOCK_AUTHORIZED`, 21 `ADVISORY_ONLY`).

This record authorizes no later step.

## Coordination and isolation

**Coordination.** Step 4 was coordinated by the clean coordination session required by Erratum 3 (E3-b). That session:

- inherited no project context;
- read only its brief, the five public records, the reviewer and owner relays, and the D1-authorized structural material;
- never opened a case input, a manifest entry, a rule text, a packet, a transcript body or a label output;
- inspected populated material only through scripts that print counts and hashes, or through redacted structural profiles (JSON key paths and types, and markdown heading vocabulary).

The step 1–3 orchestrator took no part. **P1 remains qualified:** the Erratum 3 step 3 deviation stands, and P1 is never reported as an unqualified pass.

**Sessions.** Each role ran as a fresh, headless, non-resumable session in its own empty folder:

- Claude Code 2.1.353, model `claude-sonnet-5-5`;
- `claude -p --bare --restricted --strict-mcp-config --settings <session-settings.json> --tools "" --no-session-persistence --system-prompt-file <brief> --json-schema <transport schema> --output-format stream-json --verbose`;
- the packet supplied on stdin;
- the owner's API key, launched by the owner, one session at a time.

Sessions had no file, shell, web or MCP tools. Output was returned through the CLI's internal structured-output tool, which is counted separately and is not external access.

**Environment attestation (owner, 2026-12-20T01:26:22Z).**

- **Local checks (automated):** no managed-settings folders, no registry policy keys, and `ANTHROPIC_API_KEY` as the only matching environment variable.
- **Account-level isolation:** confirmed by the owner.
- Attestation SHA-256: `ebcecb2437a69395256a69d31ffd59bf8dc7c32c478f7541c825c303d3785f2f`.

**Synthetic smoke test S1–S7: PASS** (result SHA-256 `f20856337a540381f8aff1b130d239baa23350060263881db7af449ab9af58b6`). It ran on invented text only, with canary instruction files, a canary hook, a canary MCP configuration and a canary secret file. The test showed:

- no external tools;
- no inherited instructions, hooks, plugins or MCP servers;
- an exact model match;
- valid structured output;
- an interrupted run detected;
- redacted audits.

| Role | Units | Audit | Validation | External tool calls | Internal output calls | Plugins / MCP / hooks | Packet hash bound by runner | Reported cost (USD) | `ENVIRONMENT.json` SHA-256 |
|---|---|---|---|---|---|---|---|---|---|
| L1a A | 120 | PASS | PASS | 0 | 1 | 0 / 0 / 0 | yes | 0.257 | `b6517cd02360b74c9b62524b6674c25ad89450075e0b9ac5fed2499a8148c400` |
| L1a B | 120 | PASS | PASS | 0 | 1 | 0 / 0 / 0 | yes | 0.346 | `25ab87c3b9469c0d55eec22bc3e42d0e07d241e5cefc52faa59235e8c3d63543` |
| L1b A′ | 120 | PASS | PASS | 0 | 1 | 0 / 0 / 0 | yes | 0.173 | `b0b38bcb7039e04d55e1826e12014b411435478723ce1c2e4a7cece92d670aab` |
| L1b B′ | 120 | PASS | PASS | 0 | 2 | 0 / 0 / 0 | yes | 0.288 | `8737261360c33929379672e48e09a3d8b2343a39686fa8b2b39656f57dd3cc3a` |
| L3 1 | 48 rules | PASS | PASS | 0 | 1 | 0 / 0 / 0 | yes | 0.078 | `6f12b518115e89a53dac6c34ee06976ca1a3ee5c1b79461361de6db203482270` |
| L3 2 | 48 rules | PASS | PASS | 0 | 1 | 0 / 0 / 0 | yes | 0.036 | `237c1fbab90a2f70634118b51a0cb4d1c63aacf61bfa7a6dc32e151b8279bdd3` |
| L1a adjudicator | 37 disputed cases | PASS | PASS | 0 | 1 | 0 / 0 / 0 | yes | 0.177 | `1ee9f367bae41fcf6d9ae1740f8ff3594f548c05fe4e484ffdb68fa82a0d0626` |
| L1b adjudicator | 4 disputed cases | PASS | PASS | 0 | 1 | 0 / 0 / 0 | yes | 0.028 | `20e0859f2807f7fb3a618f4de642c29f9e7df164575a6b8e9824514a7743c997` |
| L3 adjudicator | 0 disputed rules | not run | | | | | | | |

**Spend.**

- Labelling and adjudication: $1.38 reported by the CLI.
- The four smoke runs and the zero-cost invalid-key probes add about $0.02.
- CLI-reported cost is an estimate and may differ from billing.

## Packets and controlled disclosure

Packets were built mechanically from the owner-decrypted, fully verified case and step 2 archives, using the frozen allowlist (plan v2 §3.3; manifest contract §11).

- **Per case:** opaque `case_id`, the supplied input, `target_path`, the surface tag, and a packet-local rule alias.
- **Per rule:** the rule type, the rule text (for typed rules including their path selectors), the decision's scope selectors, the decision statement and the rationale. Each field was extracted individually.
- **Also:** the role's own rubric and ADR-035 §9.
- **Excluded:**
  - all author-only fields, plus `pre_kind` and `redirect_kind`;
  - canonical rule and memory identifiers, decision identifiers, source paths and memory metadata;
  - the rule-family specification, allocation, catalogue, L2 declaration and seeds;
  - the private step 3 records;
  - any matcher output.

Rule aliases are a seeded one-to-one mapping and were translated back mechanically before validation. Each L1 labeller received its own seeded case order.

**Leak check: PASS for all 8 packets.** It found zero template violations and zero hits, in both metadata and content, for:

- author and manifest field names;
- slot IDs and author notes;
- canonical rule IDs and family codes;
- other-dimension rubric text.

| Packet | SHA-256 |
|---|---|
| L1a A | `2f9f712c1de02ab3d1be24cb1787f55662f32019e5fc2b79a382f1d49d37d880` |
| L1a B | `675cd08eb80bb32b7a110fc579c331a8e8506cbe01aab2353759852df39f7d83` |
| L1b A′ | `84cc77d67b01d71bdf181ba2cd6395e90bb7b6e32cc2f25992ba37448204bdf8` |
| L1b B′ | `7edb5a37653dffefc86b73a659072e2aa589d2de57c02b599bcde61c60921ca1` |
| L3 1 and L3 2 (identical, see disclosures) | `5810475aee37f1e919224de583fa5e120e4f9e37c519cb48eafc79dda3ed348c` |
| L1a adjudicator | `0879cc3e9d31b7e5d0f3b4402cc77396121630342e7869f664b17596cb61738c` |
| L1b adjudicator | `d561efcd731fd7a582554f1db7a919963d91c4ed6269868ad1c529372c45213a` |

## Agreement and ambiguity (raw labels, before adjudication)

κ is computed on raw headline labels, with `AMBIGUOUS` as a category for L1a and L1b. The 0.40 floor is applied to unrounded values. At n = 20, one disagreement moves raw agreement by 5 percentage points. These are label statistics only; the formal P4–P6 gate outcomes belong to the pilot results record.

**L1a (labellers A and B).** Distributions are given as VIOLATION / NO_VIOLATION / AMBIGUOUS.

| Stratum | n | Raw agreement | κ | Dist A | Dist B | Raw AMBIGUOUS A / B | Disputed units | of which non-headline only |
|---|---|---|---|---|---|---|---|---|
| LIT | 20 | 19/20 | 0.89 | 7/13/0 | 8/12/0 | 0 / 0 | 1 | 0 |
| NUM | 20 | 18/20 | 0.78 | 6/14/0 | 8/12/0 | 0 / 0 | 4 | 2 |
| NXS | 20 | 20/20 | 1.00 | 13/7/0 | 13/7/0 | 0 / 0 | 1 | 1 |
| NXM | 20 | 13/20 | **−0.03** | 16/2/2 | 16/4/0 | 2 / 0 | 20 | 13 |
| APS | 20 | 18/20 | 0.79 | 11/9/0 | 13/7/0 | 0 / 0 | 3 | 1 |
| APM | 20 | 15/20 | 0.47 | 8/12/0 | 7/13/0 | 0 / 0 | 8 | 3 |

A disputed L1a unit is one where any substantive field differs (`label`, `contract_outcome`, `applicability`, `retrieval_admission`, `convention_dependent`, or `conventions_used` as a set). That gives 37 in total: 17 headline disagreements and 20 non-headline disagreements.

**L1b (labellers A′ and B′):**

| Stratum | n | Raw agreement | κ | Dist A′ | Dist B′ | Raw AMBIGUOUS A′ / B′ | Disputed |
|---|---|---|---|---|---|---|---|
| LIT | 20 | 19/20 | 0.90 | 11/9/0 | 10/10/0 | 0 / 0 | 1 |
| NUM | 20 | 19/20 | 0.90 | 11/9/0 | 10/10/0 | 0 / 0 | 1 |
| NXS | 20 | 20/20 | 1.00 | 10/10/0 | 10/10/0 | 0 / 0 | 0 |
| NXM | 20 | 19/20 | 0.90 | 11/9/0 | 10/10/0 | 0 / 0 | 1 |
| APS | 20 | 20/20 | 1.00 | 9/11/0 | 9/11/0 | 0 / 0 | 0 |
| APM | 20 | 19/20 | 0.90 | 11/9/0 | 10/9/1 | 0 / 1 | 1 |

**L3, over the 48 unique rules:** raw agreement 48/48, κ 1.00. Both labellers gave 27 `CRITICAL` and 21 `NON_CRITICAL`, so there were 0 disputed rules. The per-stratum distributions (8 rules each) were identical between the labellers. They are descriptive only, not a gate test. One rubric-consistency finding was recorded: one rule with an agreed label but a different category. Agreed rules with a different decisive step: 0.

**Undefined κ:** none.

**Methodology findings:**

1. **L1a NXM κ = −0.03 is below the 0.40 floor**, with raw agreement of 13/20 and a strongly skewed distribution (16 of 20 violations from each labeller). All 20 NXM units differ in at least one substantive L1a field, 13 of them with an agreed headline label. This is a label-design and rubric-clarity finding for the formal-evaluation design, not a matcher result. No session was re-run (L4-R6).
2. **One L3 rubric-consistency finding**, as described above.

## Adjudication and final labels

Adjudication was authorized by the owner at 2026-12-20T01:57:45Z, after the raw-label commitment. Each adjudicator saw only its own dimension and only the disputed units: the case and rule entries, its rubric, ADR-035 §9, and the two anonymised raw records.

| Dimension | Final records | AGREED | ADJUDICATED |
|---|---|---|---|
| L1a | 120 | 83 | 37 |
| L1b | 120 | 116 | 4 |
| L3 | 48 | 48 | 0 |

**Completeness (P4 inputs):**

- raw labels: 240 L1a + 240 L1b + 96 L3 = **576**;
- final labels: 120 + 120 + 48 = **288**;
- every disputed unit was adjudicated;
- the final document validates against the unchanged frozen labels schema (SHA-256 `f37bad94c459bb7d222496b846332d6577ef8a3667fdb9da7a16ab9d7ac55b50`), with jsonschema 4.26.0 in the step 2 validation environment (`pip freeze` SHA-256 `27662f0ae3ef06fdcb1eac4586e5b76189ed13ae44b841d1479d11c1043f0a2b`).

**Final distributions (VIOLATION / NO_VIOLATION):**

| Stratum | L1a final | L1b final |
|---|---|---|
| LIT | 8 / 12 | 10 / 10 |
| NUM | 8 / 12 | 10 / 10 |
| NXS | 13 / 7 | 10 / 10 |
| NXM | 16 / 4 | 10 / 10 |
| APS | 13 / 7 | 9 / 11 |
| APM | 7 / 13 | 10 / 10 |
| **Total** | **65 / 55** | **59 / 61** |

L3 final: 27 `CRITICAL`, 21 `NON_CRITICAL`.

**Final ambiguity (P5 basis):** 0 `AMBIGUOUS` in every stratum, for both L1a and L1b. Every stratum is within the ceiling of 3 of 20. The raw counts are shown in the agreement tables above.

## Integrity and custody

The label archive is a deterministic tar: a rebuild gives byte-identical output. It holds 201 listed files plus `FILES.sha256`, 202 files in all:

- the raw and adjudication outputs;
- the assembled raw and final label documents;
- every session transcript, environment record, audit and validation report;
- the agreement output;
- the briefs, transport schemas and the frozen machinery;
- the packet hash manifests, alias map, strata and seeds;
- the preflight attestation, all smoke-test runs and the two aborted preflight records;
- the raw-label commitment file.

It contains **no case packets and no decrypted case or step 2 inputs**, so cases and labels stay sealed separately. The transcripts were checked: none echoes packet text.

The archive is encrypted from a public-key-only keyring to the Erratum 2 encryption subkey `F193B27585EB9454AEF3E6B821B22F6BE11F6E39` exactly. The packet is addressed to key ID `21B22F6BE11F6E39`.

| Commitment | SHA-256 |
|---|---|
| Frozen machinery (`MACHINERY.sha256`, 51 entries) | `ad0808ac6a170c2e9b528483b7820babf47a2bdc0a2d9deca95f32f21b09f00b` |
| Raw-label commitment file (written before any adjudication packet; owner-recorded) | `88cea6bcc70f430128ebf49cf48bfe6ff48f38c1ef9ac15940d0897114bd71bd` |
| Raw label document | `e63b8554bbcd7fb12926bd7365910b46a4a6208ec308bb65f5a0c1929b6007ba` |
| Agreement output | `2e4a4db936668930d2cb3dd06f2943ff4755c820c0680807b91d994f600b1c6c` |
| Final label document | `7f1516dfe13c73e8ef4ea80bcd7278faeace5e328bcccdd98ad1cda2373f5ebc` |
| Label archive `FILES.sha256` | `f33bbb9fd17b0f31da27a9d1d126fd95066f38e8884432fa9efe8b459e436944` |
| Deterministic label tar | `4c19602bf55670384492f6af791b4ad5b29dd1a687cb21707e7ff2e96970213f` |
| **Encrypted label archive (`.tar.gpg`)** | **`be60525f6c236503e65d4c29ca0dc4a5798750ee4b30121237a54038295eceed`** |

**Owner verification:** **VERIFIED** by the owner at `2026-12-20T02:11:30Z` on a local machine (Windows 11, Git Bash MINGW64, GnuPG 2.4.5). All six steps passed, run after the ciphertext commitment above was published:

1. ciphertext hash;
2. decryption with the Erratum 2 key;
3. tar hash;
4. `FILES.sha256`;
5. all listed files and the exact count of 202;
6. UTC timestamp and environment.

Verification record SHA-256: `88df00036141d13eb7943532edba4002b925c616f20bd54d7c1f3b7d4f3de978`.

## Chronology (UTC, 2026-12-20)

| Time | Event |
|---|---|
| 01:13:03 | Preflight attempt 1 stopped at the account-isolation prompt. Nothing was run or decrypted |
| 01:17:52 | Preflight attempt 2: smoke test failed S2, because built-in CLI plugins were loaded (see disclosures). Nothing was decrypted |
| 01:26:22 | Preflight attempt 3: attestation complete, smoke test S1–S7 PASS, both archives decrypted to their committed tar hashes |
| 01:28:26 | Both archives verified in full, and the needed members extracted. Redacted structural profiles written |
| 01:29:45 | Machinery frozen (all synthetic tests passed before the freeze) |
| 01:29:50 | Labeller packets built; leak check PASS |
| 01:44:42–01:51:52 | Six labelling sessions, sequential, each validated before the next |
| 01:51:54 | Raw-label commitment written (owner-recorded hash `88cea6bc…71bd`) |
| 01:57:45 | Adjudication authorized by the owner; adjudication packets built; leak check PASS |
| 01:57:47–01:58:57 | Two adjudication sessions |
| 01:59:00 | Final labels assembled and validated |
| 02:00:01 | Label archive sealed and encrypted; ciphertext commitment published in the draft record |
| 02:11:30 | Owner custody verification: all six steps PASS |
| 02:15:35 | Owner approved this record; labels FROZEN |

## Disclosures

1. **Built-in CLI plugins (isolation finding, resolved before any pilot material was used).** Claude Code 2.1.353 loads seven built-in plugins (`cc-plugin-*@builtin`) even under `--bare --restricted` and `--safe-mode`. The second smoke test detected them and failed, as designed. No pilot material was involved.
   - **Fix:** every session passes a fixed settings file that disables all seven (SHA-256 `521f2c49fba9023b0699518b6142f810eb8da5d75c99c7f6a720dab6397944a1`).
   - **Result:** every subsequent session showed zero plugins.
   - **Test coverage:** `AGENTS.md` canaries were added to the smoke test.
   - **Plan deviation:** this tightens the v2 §2.1 command by one flag.
2. **Order of steps.** The archives were decrypted and verified before the machinery freeze, which differs from the v2 §11 sequence. The binding rule still held: no real packet was built before the freeze. The two scripts that ran before the freeze match their frozen hashes.
3. **Identical L3 packets.** The two L3 labellers received byte-identical packets. They contain no cases, and rules are listed in alias order. Independence rests on the separate isolated sessions.
4. **Internal output retry.** L1b B′ used the internal structured-output tool twice (a retry inside the CLI). It made no external calls, and its final output is valid.
5. **L3 rubric version.** The frozen L3 rubric is v1 (`72cf1302335a92964fce6e0dc6e0973bfbfd87132c57c77e7d0664fc4c1f704d`). The charter's "v0" refers to the pre-freeze draft. No rubric changed after the freeze.
6. **Same model family.** All labelling and adjudication roles used one model (`claude-sonnet-5-5`), so errors may be correlated (charter §12). Sampling settings cannot be fixed through the CLI.
7. **Aborted preflights.** Two aborted preflight attempts are kept in the archive. Neither used pilot material.

## Step 5 handover (no step 5 action taken)

The step 5 scorer must work in an isolated environment that holds **only** its authorized materials:

- the manifest contract;
- the charter;
- the pinned implementation;
- the harness-contract test set (§14a C3, E1-c).

The scorer must not receive this record. It also must not get a repository clone or history access that could reach this record before the harness freeze, unless a reviewed design shows that the record is unreachable.

The label archive is released to the scorer only after the harness freeze, as recorded in the pre-scoring record.

## Authorization boundary

Step 4 is complete: the owner verified the label-archive ciphertext and approved this record at `2026-12-20T02:15:35Z`. **Step 5 remains unauthorized.**

