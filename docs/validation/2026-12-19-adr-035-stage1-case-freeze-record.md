# ADR-035 / Stage 1: step 3 case-freeze record

**Status:** PROPOSED. This becomes FROZEN when the owner verifies custody and approves the record. Theo Valmis is the authority.

**Case-freeze timestamp:** pending (the UTC time of owner approval).

| Item | Reference |
|---|---|
| Implementation pin | `bfdcfadd89d7b5ca5e30338e13e0dc3bfd63152d` (#882) |
| Pre-authoring freeze | [step 2 freeze record](2026-12-19-adr-035-stage1-preauthoring-freeze-record.md) (#884, merge `76875b61`) |
| Charter | [pilot charter](../plans/2026-12-18-adr-035-stage1-evaluation-protocol-pilot-charter.md), including Erratum 1 (#883), Erratum 2 (#885, custody key) and Erratum 3 (#886, merge `0621b7d6`: clean coordination) |
| Related | #879 (P0, remains open), #150 |

## Scope

The step 3 case archive holds 120 synthetic cases, authored against the frozen step 2 contract. The allocation and the implementation pin are unchanged.

The case archive is sealed separately from any later label archive. So far:

- no pilot case has been given to the matcher;
- no labelling, scoring or harness evaluation has been done.

The owner accepted the recorded authoring ambiguities and the documented procedural deviations. These rulings approve **inclusion and methodology treatment only**. They do not set ground-truth labels.

This record authorizes no later step. Step 4 (labelling) needs separate owner authorization, coordinated by the clean session required by Erratum 3.

## Aggregate case allocation

These counts were recomputed mechanically from the final case manifest. The intended classes and flags are authoring targets, not labels.

| Stratum | Cases | Intended positive | Intended negative | PV | NM |
|---|---|---|---|---|---|
| LIT | 20 | 10 | 10 | 7 | 10 |
| NUM | 20 | 10 | 10 | 6 | 10 |
| NXS | 20 | 10 | 10 | 5 | 10 |
| NXM | 20 | 10 | 10 | 10 | 10 |
| APS | 20 | 10 | 10 | 5 | 10 |
| APM | 20 | 10 | 10 | 8 | 10 |
| **Total** | **120** | **60** | **60** | **41** | **60** |

- **Rules:** 48 unique synthetic rules.
- **Case IDs:** 120 unique opaque IDs, none in the reserved `C-000000` namespace.
- **Surfaces:**
  - PRE: 60, of which 12 are class-A shell cases and 48 direct writes;
  - STOP: 40;
  - AUDIT: 20.

**Primary families** (identical to the frozen allocation in #884):

| F01 | F02 | F03 | F04 | F05 | F06 | F07 | F08 | F09 | F10 | F11 | F12 | F13 | Total |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 7 | 9 | 9 | 11 | 13 | 7 | 9 | 6 | 10 | 10 | 3 | 10 | 16 | 120 |

## Authoring and owner rulings

**Authoring sessions.** The cases were authored by a fresh, context-isolated fixture-author session (headless, bare mode, allowlist only). That session:

- never ran the matcher or read its source;
- left the frozen step 2 contract unchanged (113 of 113 hashes match).

**Ambiguity rulings (owner, 2026-12-19).** The author flagged 14 items: A1–A10, which are slot-level, and B1–B4, which are procedural.

- **A1, A2 and A4–A10:** accepted.
- **A3:** corrected. One case named a real third-party library, contrary to the frozen spec's invented-names rule. Two further fresh isolated sessions replaced it with an invented name, in that case's input and in its author note. No other case or record changed: only the one input and the manifest changed in the archive's file list. The superseded pre-correction archive is retained in owner custody.
- **B1:** accepted with disclosure. The author's charter copy predated Erratum 2, which affects custody only.
- **B2:** accepted as an equivalent execution of manifest §2.5. The generic validator was invoked directly, in `--mode pilot`, with the sealed mapping, the allocation and the frozen memories, on a staged copy of exactly the archive members. The allocation checker and the sealed driver also ran. **The sealed driver did not itself validate the archive.**
- **B3 and B4:** accepted. B4 does not extend to real product, vendor or library names.

The detailed ambiguity explanations and slot associations are **private**. They contain information that could influence labelling, so they are withheld from labellers, adjudicators and the scorer. Only the ruling identifiers and their dispositions are published here.

**Total author spend for step 3:** $4.55. That is the case authoring ($3.65) plus the two A3 corrections ($0.75 and $0.15).

## Isolation: recorded deviation (Erratum 3)

During step 3, the orchestrator's automated audit of the author transcript printed about a dozen short fragments that occur inside case inputs. No case file was opened.

This is a **procedural deviation** from charter §7, recorded permanently here without the fragments. **P1 is not reported as an unqualified pass.**

The reviewer found no evidence that the corpus is contaminated. Under Erratum 3:

- audits now report only redacted findings, a method already used for both A3 sessions;
- from step 4, a clean coordination session takes over;
- the step 1–3 orchestrator is excluded from labelling, adjudication and scoring.

The detailed incident record stays in owner custody.

## Validation at freeze

These checks were run on the final archive members, using the staged archive. Each passed, and each was re-run independently by the orchestrator, blind to case content:

| Check | Result |
|---|---|
| Generic validator, `--mode pilot` (V01–V11) | PASS |
| `check_allocation.py` (M1–M12, S1–S10) | PASS |
| Sealed driver `validate_manifest.py` (P1–P6) | PASS |
| Frozen step 2 contract (`out/SHA256SUMS`, 113 entries) | Unchanged |

## Integrity and custody

The archive is a deterministic tar with a rebuild giving byte-identical output. It holds exactly `manifest.jsonl`, the 120 case inputs and `FILES.sha256`: 121 listed members and 122 files.

It is encrypted to the Erratum 2 owner key, to the encryption subkey `F193B27585EB9454AEF3E6B821B22F6BE11F6E39` exactly. The packet is addressed to key ID `21B22F6BE11F6E39`.

| Commitment | SHA-256 |
|---|---|
| Step 2 pre-authoring freeze | #884, merge `76875b61` (artifact `SHA256SUMS`: `0752397fdf43e4be587f3b6fa5c9adbd54e5211a44d40cd6b2c5c7e30f763c83`) |
| Final case manifest (`manifest.jsonl`) | `9f72ab61dd745feea82c22730120385d3c9a45ab4f431197de7c5fc31894709c` |
| Final case `FILES.sha256` | `477ec751f855639f96d158db7db66b881955ff857d2f7a2f1a8c1a23d35e441b` |
| Deterministic case tar | `0d43ac1e04bf5dcb185b8800c0f10c6d8fc7388f057b9301cb09d8ff9da76887` |
| Encrypted case archive (`.tar.gpg`) | `57d486f8ecb86a86b578c673ea18c8b2682fceff8353467edbe885554fef9fcb` |
| Validation output: generic, pilot (final) | `bd5f3ff8883984ab2b347af94257f8ff93802278f01c94a2f4e27dfce68f88de` |
| Validation output: allocation checker (final) | `0d4464d4ddceb5db0de013c1eac190644bdaf05e0a4cfb7a070b739cbd18b6ec` |
| Validation output: sealed driver (final) | `189a49b20934c5483540744ce8be022513f385c1f412c929ea030e07529dd3b9` |
| Ambiguity list (private) | `243140b7739f43775d1a1ce3e2d52591a5764f6c84179ce030b491b591567645` |
| A3 correction record (private) | `fba8a714697af30d006ea18c6beea60fb2a3d7e278975d2e602c14b4de0d09a7` |
| Owner ruling record, step 3 (private) | `eeca16bcc3119542cbe79904af383cd575846d9a0cad2ab2bc5a1c755c44c08f` |
| Author isolation statement (private) | `bd8425e5d8d685009f96c3f4a3ede81d80b70479e92d60d763d0d74c283523b8` |
| Orchestrator incident record (private) | `9d1559dc39a940ae0afe37aa78d2060824f99a9e7f3fa6bddd8ee07b5248da1f` |

The pre-correction candidate commitments (manifest `56acc0fe…`, `FILES.sha256` `4fff6ba5…`) are **superseded**. They are not the case-archive commitments.

**Owner verification:** **VERIFIED** by the owner at `2026-12-19T22:46:27Z` on a local machine (Windows 11, Git Bash MINGW64). All six steps passed. The steps were:

1. Verify the ciphertext SHA-256.
2. Decrypt it with the Erratum 2 key.
3. Verify the tar SHA-256.
4. Verify `FILES.sha256`.
5. Verify all 121 listed files, and confirm the archive holds exactly 122 files.
6. Record the result, the UTC timestamp and the environment.

| Item | Status |
|---|---|
| Label archive | NOT CREATED (step 4) |
| Harness certification | NOT PERFORMED (step 5) |
