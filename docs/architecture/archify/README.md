# Archify architecture view and boundary check

A supplementary view of the current architecture, plus a set of import rules
that can be checked against the Python package with
[Archify](https://github.com/tt-a1i/archify).

It is not a source of architectural truth. Accepted ADRs and the
[architecture overview](../README.md) stay authoritative. Nothing here runs in
CI, in the Git hooks or in the package.

![Simplified Mneme architecture](./mneme.svg)

| File | What it is |
| --- | --- |
| `mneme.architecture.json` | Diagram source (Archify architecture format). |
| `mneme.svg` | Static export of that source. |
| `boundaries.config.json` | Import rules between groups of files under `mneme/`. |

The diagram is simplified: the CLI, hooks and adapters share one box.

## Running the check

Archify is an optional local tool, installed separately (tested with v3.3.5).
From the repository root of a checkout without nested worktrees, with
`ARCHIFY_HOME` set to the installed skill folder and
`ARCHIFY_UPDATE_CHECK_DISABLED=1` to skip its update check:

```sh
node "$ARCHIFY_HOME/bin/archify.mjs" code-analysis check . --language py \
  --config docs/architecture/archify/boundaries.config.json --fail-on never \
  --out <directory-outside-the-repository>
```

Boundary results are the `architecture/boundary` entries in
`findings.json`. The same run also reports complexity and coupling signals.

## Where the rules come from

The diagram does not act as a rule. Only `boundaries.config.json` does.

| Rule | Basis |
| --- | --- |
| Research does not import authority, proposals or persistence, and the product does not import research. | O1A research boundary in the architecture overview. |
| Decision MCP does not import the authority group. | [ADR-027](../../adr/ADR-027-decision-mcp-proposal-ingestion-and-authority-boundary.md). |
| Integrations do not import authority or proposals. | Container invariant in the architecture overview. |
| Retrieval and enforcement do not import each other. | [ADR-017](../../adr/ADR-017-enforcement-scope-vs-retrieval-scope.md). |
| Core groups do not import the CLI, integrations or Decision MCP. | A layering assumption made for this check. No ADR states it. |

The assignment of files to groups is also a judgement made for this check. A
new file under `mneme/` must be added to a group, or no rule applies to it.

## Result at `322c6607`

Three boundaries were flagged. None was found to break an ADR.

| Flagged | Reading |
| --- | --- |
| `enforcer.py` imports `decision_retriever.py` | Takes the `ScoredDecision` type. ADR-017 keeps multi-term rules retrieval-gated. |
| `integrations/claude_code/availability.py` imports `availability_authority.py` | Calls the verifier and a comparison helper, not the operations that prepare authority events. |
| `protection.py` imports `setup.py` | Takes the `mneme_version` helper, which lives in the setup flow. |

## Limits

- Only direct imports are checked. A route through a third module, or a write
  through a permitted import, is not seen.
- Python only.
- A clean result is not evidence that an ADR is satisfied.
