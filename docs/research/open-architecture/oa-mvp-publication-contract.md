# OA-MVP publication-only profile contract (v0)

Tracking: MnemeHQ/mneme#862 (parent: Growth Ops OA-MVP #161).

## (a) Purpose and status

This contract defines what one public, exploratory architecture profile may
contain and how it is sealed for publication. It is a research publication
contract, not a Core runtime capability. Nothing here is read by `mneme check`,
the MCP server, enforcement or the Canonical Decision Index.

Independent (blind) validation of OA-MVP profiles is **DEFERRED**. It is never
claimed and never waived. Every profile carries `independent_validation:
"deferred"` as a constant.

Artifacts:

- [`schema/oa-profile.v0.schema.json`](schema/oa-profile.v0.schema.json): the profile.
- [`schema/oa-snapshot-manifest.v0.schema.json`](schema/oa-snapshot-manifest.v0.schema.json): the snapshot manifest.
- `mneme/open_architecture/publication.py`: validators, anchor helpers and the
  fail-closed gate.
- `tests/open_architecture/fixtures/publication/`: a synthetic fixture only.

The validator loads the schemas as package data from
`mneme/open_architecture/schema/` through `importlib.resources`, so it works
from a non-editable install (the Data Engine #57 consumer installs `mneme-hq`
from git). The copies under `schema/` here are the documented reference; a test
pins the package and docs copies byte-identical, so edit both together. A
missing or unreadable schema yields the reason code `schema_unavailable`, never
an uncaught exception.

## (b) Four-way separation

| Kind | What it is | Where it lives |
| --- | --- | --- |
| Public profile evidence | Pinned, hashed spans of public upstream files, plus the interpretation they support | An approved OA-MVP snapshot |
| Benchmark gold | Frozen Batch 01 `ref-*` reference decisions, scenarios, labels, closures | Benchmark artifacts, never in a profile |
| Maintainer intent | What a maintainer says the project decided | Only through a scoped consent record |
| Canonical authority | Accepted, governed decisions | Canonical Decision Index via `DecisionProposal` ([ADR-023](../../adr/ADR-023-canonical-decision-index-and-runtime-projection-boundary.md), [ADR-027](../../adr/ADR-027-decision-mcp-proposal-ingestion-and-authority-boundary.md), [decision-research-store.md](decision-research-store.md)) |

### Relation to the O1A programme and Batch 01

[program.md](program.md) keeps research evidence out of project authority
(discovered intent, candidate, `DecisionProposal`, human acceptance, canonical
decision). An OA-MVP profile sits at the first step of that chain and never
moves along it by being published.

[benchmark-methodology.md](benchmark-methodology.md) defines Batch 01 benchmark
gold: reviewed reference decisions with classification, domain, purpose,
authority, scope, lifecycle and relationship labels, plus applicability
scenarios, scored against frozen baselines. Public profile evidence is a
different thing:

- Gold is a label set built to score Mneme. Profile evidence is a pinned,
  hashed source span that supports one stated interpretation for a reader.
- Gold carries benchmark labels and scenario expectations. A profile carries
  none of them; those keys are denylisted and the schema rejects unknown keys.
- Gold is frozen in benchmark artifacts and is never edited for publication. A
  profile is a new, versioned, separately approved artifact.

[`benchmarks/open_architecture/batch_01/manifest.yaml`](../../../benchmarks/open_architecture/batch_01/manifest.yaml)
pins the five Batch 01 repositories (adrkit, GSA agentic-coding-quickstart,
helix, archlint, modonome) at exact commits. Batch 01 records reach a profile
only through a bounded derivative snapshot: a small, paraphrased,
source-anchored selection that passes this contract and is approved by digest.
`ref-*` ids, labels, scenarios and corrections are never copied.

Batch 01 Stage B closed with `scope_accuracy` 0.00
([`batch_01_closure.json`](../../../benchmarks/open_architecture/batch_01/batch_01_closure.json)).
Machine scope labels are therefore never published as fact. A profile's `scope`
is either supported by cited source or `null` (unknown).

Review status is not authorisation. `maintainer_confirmed` is neither
endorsement nor canonical authority. A profile never becomes canonical because
it was published.

## (c) Publication policy (approved #439 OA-MVP extension)

- Only already-public Batch 01 references plus public upstream evidence at exact
  commit pins may inform a profile.
- Every decision is labelled `documented` or `inferred`, with a separate review
  status (including `maintainer_confirmed`, which needs a consent reference).
- Snapshots are immutable and versioned, each sealed with digests.
- No private artifacts, unpublished annotations or active held-out data.
- All ten OA-MVP repositories are excluded from future blind efficacy cohorts,
  whether or not a profile for them is ever published: adrkit
  (`mbeacom/adrkit`), archlint (`muhammetsafak/archlint`), modonome
  (`enumind/modonome`), helix (`AZX-PBC-OSS/helix`), GSA-TTS
  agentic-coding-quickstart (`GSA-TTS/agentic-coding-quickstart`), Backstage,
  Dapr, OpenTofu, Open Policy Agent and the OpenHands SDK. The first five
  repository names come from the Batch 01 manifest; the exact upstream
  repository for the other five is bound at snapshot time. Every bundle also
  carries `cohort_declaration: "disclosed_excluded_from_blind_efficacy"`, which
  the gate checks. Backstage is disclosed calibration only; no #843 release or
  closure is implied.
- A frozen Batch 01 record is never published just because it exists. It can
  only reach the public through a bounded derivative snapshot that passes this
  contract.
- Each final snapshot needs Theo's explicit approval bound to its digest. A
  correction means a new snapshot and a new approval.

Related: #390, #438, #439, #841, #843. None of them is claimed closed by this
contract.

## (d) Optional sourced structure

Per the Growth Ops #161 scope adjustment (component map, relationships and
control observations are optional, only when sourced) and
#862 deliverable 3:

- `components`, `relationships` and `controls` are published only when backed
  by cited evidence. Every entry carries `evidence_ids` (at least one).
- A relationship edge records only what its cited evidence states. It is not
  diagram inference. `kind` is a free snake_case label, not an ontology enum.
- There is no graph ontology and no component taxonomy. Unknown keys (for
  example a component `type`) are rejected.
- A control observation (`status: observed | candidate`) records that a control
  mechanism exists at the pinned revision. It is not enforcement proof and not a
  coverage claim. `coverage_percent` and Protected/enforced labels are rejected.

This is a **minimal, optional, sourced shape**. Empty arrays are valid and are
the expected value when nothing is sourced. The full relationship schema
(typed edge vocabulary, direction and cardinality semantics), the component
ontology and the control model (enforcement and coverage semantics) remain
**DEFERRED**.

**Divergence for owner review.** The reduced-scope guidance in the latest
Growth Ops #161 comments makes component map, relationships and control
observations optional and only when sourced. This contract keeps them in v0 as
required keys whose value may be `[]`, rather than omitting them or making the
keys optional. The reason is the explicit-unknowns rule in (e): a consumer can
tell "none published for this snapshot" from a malformed document. The shape is
kept to id, text and evidence so that it does not pre-empt the deferred
models. If the owner prefers the keys optional or absent in v0, that is a
schema change before any real snapshot.

## (e) Explicit unknowns

Per #862 ("Unknowns explicit/null, not invented"):

- Decision `rationale`, `scope` and `lifecycle` are required keys whose value is
  a non-empty string or `null`. `null` means "unknown, not invented". These
  fields are never machine-promoted.
- `components`, `relationships` and `controls` are required keys whose value may
  be `[]`, meaning "none published for this snapshot".
- Neither `null` nor `[]` is a negative claim about the project.
- A missing key is always a schema error.
- `license` and `license_ref` follow the same rule: explicit `null` is allowed
  in a schema-valid draft and fails the publish gate.

## (f) Source anchors

An anchor is `(repository, commit_sha, path, start_line..end_line,
content_sha256)`:

- `repository`: `owner/repo` on github.com.
- `commit_sha`: the exact 40-hex commit. It must match a `source_revisions`
  entry.
- `path`: repo-relative POSIX. No leading `/`, no backslash, no empty, `.` or
  `..` segment, no control characters. Spaces, `#`, `?` and non-ASCII are allowed.
- Lines are 1-indexed and inclusive. They are delimited by LF in the raw blob
  bytes at that commit. A line's bytes include its terminator, a CR before LF is
  retained, a lone CR is not a delimiter, and nothing is normalised. The final
  line may lack a terminator. An out-of-range span is an error.
- `content_sha256` is `sha256:<hex>` of the exact concatenated raw bytes of the
  range.

The pinned link is derived, never stored:
`https://github.com/{repository}/blob/{commit_sha}/{path}#L{start}-L{end}`,
where `path` is percent-encoded per segment as UTF-8 (`urllib.parse.quote(path,
safe="/")`). For example `docs/my adr #1?.md` becomes `docs/my%20adr%20%231%3F.md`.

An evidence anchor supports a stated interpretation (a decision, component,
relationship or control observation) only. It is not proof of enforcement,
coverage, correctness or maintainer intent.

## (g) Fail-closed public export gate

`check_publishable(bundle_dir, *, source_reader, allow_synthetic=False)`
returns sorted reason codes. An empty list is the only pass. There is no partial
pass. `assert_publishable` raises on any reason.

`source_reader(repository, commit_sha, path) -> bytes` is a required keyword
argument with no default. `None` yields `anchor_verification_unavailable`, so a
bundle whose anchors cannot be verified never passes. The reader must return the
exact raw blob at the pinned commit (no text-mode reads, no newline
normalisation). The contract cannot detect a reader that returns wrong bytes for
the right path. `directory_source_reader(root)` reads
`root/<owner>/<repo>/<commit_sha>/<path>` for fixtures and local mirrors and
refuses paths that resolve outside `root`. Fetching from GitHub is the
consumer's job (#57).

Checks:

1. File set is exactly `{profile.json, manifest.json}` (regular files).
2. Strict JSON load (UTF-8, no duplicate keys, no NaN/Infinity, no floats;
   oversized integers and pathological nesting fail as `json_invalid`), then
   `validate_profile` and `validate_manifest` (`schema_unavailable` if a
   packaged schema cannot be loaded).
3. Every evidence anchor is verified through `source_reader`
   (`anchor_hash_mismatch`, `anchor_span_out_of_range`,
   `anchor_source_unreadable`).
4. Approval block present with non-empty fields (`approval_missing`).
5. No null licence basis in source revisions, approved refs or attribution
   (`license_basis_missing`).
6. `cohort_declaration` present and exact (`active_holdout_risk`).
7. Every source revision and the `upstream_url` repository are in
   `approved_public_source_refs`, and the host is github.com (`private_source`).
8. No denylisted key anywhere (`denylisted_key`): gold, adjudication,
   expected_governing_decision_ids, scenario, reference_decision_id, holdout,
   credential, token, api_key, password, secret, private, coverage, protected,
   enforced.
9. No unsafe string (`unsafe_string_content`): control characters other than
   `\n` and `\t`, Unicode bidi controls (U+202A-U+202E, U+2066-U+2069),
   zero-width and invisible format characters (U+200B-U+200F, U+2060-U+2064,
   U+FEFF), `-----BEGIN`, `ghp_`, `AKIA`, `<script`.
10. `synthetic: true` fails unless `allow_synthetic` is set (`synthetic_bundle`),
    so the committed fixture can never pass the real gate.

The denylist and unsafe-pattern checks are heuristics. The primary guarantees
are the schema allowlist (`additionalProperties: false` everywhere), the exact
bundle file set and mandatory anchor verification.

## (g1) Deriving profiles from Batch 01

Rules for the Data Engine #57 export adapter and any manual derivation, binding
before the first real snapshot. They restate how a Batch 01 record becomes
public profile evidence without copying benchmark gold.

- `content_sha256` is computed from the raw blob fetched at the pinned commit,
  over the exact line range. It is never computed from Batch 01 `raw_evidence`,
  which is an excerpt and not byte-exact.
- One evidence entry per span. Batch 01 `source_location` is free text and
  includes multi-span and multi-file cases; parse it into separate per-span
  evidence entries, each with its own path, line range and digest.
- `dec-*` ids are semantic slugs (for example `dec-adr-markdown-format`). They
  never encode or echo `ref-*` numbers.
- `statement` is a paraphrase of what the cited source says, not the verbatim
  Batch 01 `normalized_decision`.
- `lifecycle` and `scope` come only from cited source text. Batch 01 benchmark
  labels are never a source for them; with no cited support the value is
  `null`.
- Batch 01 `human_review_status: reviewed` does not carry over. A profile
  decision starts `unreviewed`. `mneme_reviewed` means reviewed by Mneme against
  the pinned sources for this profile version, and a new profile version needs
  that review again.
- Interpretation: explicit ADR or documentation text gives `documented`;
  code-derived or ambiguous support gives `inferred`.
- `license` and `license_ref` are looked up upstream at the pinned commit, not
  inherited from Batch 01 or from a later revision.

Architecture Audit JSON as an input:

- It carries no commit SHA. Bind `commit_sha` from the audit database record
  for that run, never from the default branch at export time.
- Placeholder line ranges (`1-50`, `1-100`, `ADR import`) are not anchors.
  Re-resolve them against the raw blob at the pinned commit or drop them.
- `summary.coverage` is never carried over (coverage keys are denylisted and
  coverage is not a claim this contract makes).

## (h) Field reference and versioning

Profile (`oa-profile/0.1`): `project_slug`, `project_name`, `upstream_url`,
`summary`, `reviewed_at`, `methodology_version`, `independent_validation`,
`source_revisions[]`, `decisions[]`, `components[]`, `relationships[]`,
`controls[]`, `evidence[]`, `limitations[]`. See the schema for each entry.
Semantic rules: ids unique within and across decisions, components and
controls; evidence ids unique; no dangling or unreferenced evidence; no
duplicate or self relationship; relationship endpoints resolve to components;
`end_line >= start_line`; evidence pinned to a listed source revision; `ref-`,
`cand-` and `ddec-` ids rejected; `maintainer_consent_ref` present iff
`review_status` is `maintainer_confirmed` or `maintainer_corrected`. The consent
reference is scoped to that decision id and that profile version.

Manifest (`oa-snapshot-manifest/0.1`): `snapshot_id` (`<slug>@v<version>`),
`profile_slug`, `profile_version` (≥1), `parent_snapshot_digest` (null iff
version 1), `profile_sha256`, `approved_public_source_refs[]`, `exclusions[]`,
`license_attribution`, `approval`, `publication_purpose`, `cohort_declaration`,
`synthetic`, `snapshot_digest`.

Digests: `canonical_json` reuses `mneme.rule_identity.canonical_json`
(`sort_keys=True`, `separators=(",", ":")`, `ensure_ascii=True`) and first
rejects NaN and Infinity, which `rule_identity` itself allows. The output is
ASCII bytes. Digests use the `sha256:<hex>` convention.

Approval ordering, to avoid circularity:

1. `profile_sha256` = digest of the canonical profile.
2. The owner approves that value (`approval.approved_profile_sha256`).
3. `snapshot_digest` = digest of the canonical manifest without
   `snapshot_digest`, so it seals the manifest including the approval.

The approval never covers a digest that includes the approval itself.

Versioning: a correction is a new snapshot with `profile_version + 1`,
`parent_snapshot_digest` equal to the previous `snapshot_digest`, the same slug
and a new approval (`check_successor`). A version number is never reused.
Narrowing a free field (for example `relationship.kind`) or adding keys needs a
new schema version.

Divergence from the #862 suggested field list, for consumer agreement:

- `approval` is a nested object so the approved digest travels with who and when.
- `independent_validation` is a constant so no profile can claim validation.
- `cohort_declaration` makes the blind-cohort exclusion machine-checkable.
- `synthetic` lets fixtures exist without ever passing the real gate.
- `maintainer_consent_ref` replaces a free maintainer flag with a scoped reference.
- `components`, `relationships` and `controls` are kept minimal (id, text,
  evidence) because richer modelling is deferred.

## (i) Deferred and consumers

Deferred: relationship schema and typed vocabulary, component ontology,
control model (enforcement or coverage semantics), online blob fetching,
independent validation, any real profile or snapshot, and the #862 exit gate
(owner review plus consumer sign-off).

Consumers read only approved bundles that pass the gate:

- Data Engine #57 export adapter: supplies a source reader over raw pinned blobs.
- Site #389 static pages: must still HTML-escape every string. The gate's
  `<script` check does not replace output escaping.
