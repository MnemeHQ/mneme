# Mneme for Claude Code

Architectural governance for [Claude Code](https://docs.anthropic.com/en/docs/claude-code).
Automatically enforce your project's architectural decisions before AI-generated edits
reach your repository.

---

## The hook as the hero

Every Edit, Write, or MultiEdit Claude Code attempts is intercepted by `mneme-hook`
before it writes to disk. The hook reconstructs the edit, checks only the non-blank
content it introduces, and passes the real edited-file path separately for typed-rule
applicability. It either allows the edit (exit 0) or blocks it with the violated
decision id surfaced as feedback (exit 2).

Claude Code sees the block as an error message, can read the decision id and rule, and
adjusts its approach without you having to intervene.

---

## Coverage: prevent -> catch -> verify

| Stage | Surface | What is guaranteed |
|---|---|---|
| **Prevent** | `PreToolUse` x `Edit\|Write\|MultiEdit` | Deterministic pre-mutation checks on the lines an edit introduces (ADR-018). |
| **Prevent** | `PreToolUse` x `Bash` | Pre-execution checks for explicitly supported reconstructable shell mutations: single simple `cat > path << 'EOF'` / `cat >> path << 'EOF'` commands with a quoted delimiter (ADR-021). Everything else passes through unblocked. |
| **Catch** | `Stop` | Post-mutation, pre-completion session-delta checks: content introduced during this Claude session through any mutation path that escaped pre-execution interception is evaluated before the turn ends; violations block completion with actionable reasons (ADR-021). Requires git. |
| **Verify** | CI (`mneme check`) | Final repository-boundary verification, unchanged. |

Precise claim boundaries:

- Not every shell command is understood. Commands outside the supported
  grammar (pipelines, substitutions, generators, scripts, unquoted heredoc
  delimiters) are never blocked on guessed semantics — they are caught by the
  Stop boundary instead of being prevented.
- The Stop boundary does not prevent the original mutation and is not
  pre-generation tooling; it audits what the session actually introduced,
  measured against a baseline captured at session start, so dirty state that
  existed beforehand is never attributed to the session.
- Retrieval quality does not control whether a deterministic typed rule is
  enforced (ADR-017); the shell and Stop surfaces reuse the same check path
  and real target paths, so ADR-020 applicability stays authoritative.
- Session attribution depends on git file discovery and UTF-8-readable
  artifacts within size budgets; degraded cases surface visible diagnostics
  rather than fabricated passes or silent blocks.

---

## Install

The Python runtime and the Claude Code plugin are **separate artifacts** — installing
one does not install the other. Mneme HQ publishes the plugin from this repository's
Claude Code marketplace; a community marketplace listing is a separate submission.

### 1. Install the runtime

```bash
pipx install "mneme-hq>=0.5.1"
```

`>=0.5.1` is a real requirement, not a preference: earlier releases do not support
the machine-readable `--json` verdict the hook relies on.

### 2. Initialise project memory (if you don't have one yet)

```bash
mneme init
```

`mneme init` creates `.mneme/project_memory.json` — including the `.mneme/`
directory — with an empty valid decision corpus. It deliberately seeds zero
decisions: every recorded decision is enforceable, so sample content would create
phantom rules. It refuses to overwrite an existing corpus unless `--force` is
supplied.

### 3. Install the plugin

Register the Mneme marketplace and install the plugin:

```bash
claude plugin marketplace add https://github.com/MnemeHQ/mneme.git --sparse .claude-plugin integrations/claude-code-plugin
claude plugin install mneme@mneme
```

The explicit HTTPS URL avoids requiring GitHub SSH credentials. Sparse checkout
keeps unrelated monorepo artifacts out of the marketplace clone and avoids
Windows path-length failures.

For local development from a checkout, load the plugin directory directly instead:

```bash
claude --plugin-dir ./integrations/claude-code-plugin
```

Reload in-session with `/reload-plugins` after changes.

A legacy flat installer (`python scripts/install_claude_code.py`, with `--user`
for user scope) still works from a git clone, but `scripts/` is not shipped in
the PyPI wheel. It registers the same commands under legacy hyphenated names
(`/mneme-check`, `/mneme-context`, …); prefer the plugin's namespaced commands.

### 4. Verify

Open Claude Code in your project, make an edit that violates a recorded decision, and
confirm the hook blocks it and surfaces the decision id.

---

## Slash commands

The plugin ships four namespaced slash commands:

| Command | Purpose |
|---------|---------|
| `/mneme:context` | Retrieve decisions relevant to your current task |
| `/mneme:check` | Check a file or draft against project memory |
| `/mneme:record` | Record a new architectural decision |
| `/mneme:review` | Audit all pending diff changes against decisions |

(The legacy flat installer registers the same commands with hyphens instead of
colons — the two naming schemes are not interchangeable.)

---

## Retrieval: what the hook checks and what it misses

The hook query is `"edit to <file_path>"`, relative to the project — tokens from the target file name determine
which decisions are retrieved for legacy heuristic checks. Typed
`FORBID_LITERAL` rules are checked across the corpus independently of retrieval
score, then filtered by their own path selectors when present. Decisions are
scored by keyword overlap between the query and their `scope`, `id`, decision
text, and anti-pattern fields.

**What this means in practice:**

- A decision with `scope: ["storage", "database"]` and a file named `storage_layer.py`
  will reliably be retrieved — "storage" appears in both the query and the scope.
- The same decision may **not** be retrieved for an edit to `models.py` — neither token
  overlaps with the scope.
- Generic file names like `utils.py` or `helpers.py` will rarely retrieve any decisions
  at all.

**Mitigations:**

1. Choose scope keywords when recording decisions that match file names in your project.
   Use `/mneme:record` and follow the scope tip in the command.

2. Run `/mneme:context` before non-trivial edits with a descriptive phrase describing
   the domain (e.g. "storage layer", "auth middleware"). This uses a richer query than
   the hook and surfaces decisions the hook might miss.

3. Run `/mneme:review` after a batch of edits to catch violations the per-edit hook
   missed due to retrieval gaps.

The hook is a first line of defence, not a complete audit. Use the slash commands for
coverage on domains where file names are not self-describing.

---

## Modes

| Mode | Behaviour | Set via |
|------|-----------|---------|
| `strict` (default) | Block on a trusted, complete WARN or FAIL verdict | `export MNEME_HOOK_MODE=strict` |
| `warn` | Surface warning to Claude, never block | `export MNEME_HOOK_MODE=warn` |

Switch to `warn` while you're iterating on decisions to avoid friction:
```bash
export MNEME_HOOK_MODE=warn
```

---

## Fail-open guarantees

The hook **never blocks** on execution errors. It exits 0 (allow) when:

- `mneme` is not found on `$PATH`
- The target file cannot be read (common for Write — the file doesn't exist yet)
- `mneme check` times out (limit: 10 s)
- Any other OS-level error occurs
- A scoped typed rule's target path cannot be resolved against its policy root

The last case emits an explicit applicability reason before failing open; an
unknown path is never reported as `PASS`. Only a complete, trusted verdict
returned by `mneme check` can cause a block, unless the repository opts in
to fail-closed availability (next section).

---

## Opt-in fail-closed availability (ADR-033)

A repository can opt in to refusing direct writes (`Edit|Write|MultiEdit`)
when the check cannot run or cannot be trusted. The opt-in is the file
`.mneme/availability.json`. It counts only when the live default branch of
the repository's `origin` holds a reviewed authorization event for it
([ADR-033](../adr/ADR-033-opt-in-fail-closed-enforcement.md), Architecture A;
[C2b charter](../plans/2026-10-21-reliable-enforcement-c2b-availability-authorization-charter.md)).

```bash
mneme availability status      # read-only: verify the baseline, compare the local file
mneme availability authorize   # interactive; writes the declaration, never commits
mneme availability revoke      # interactive; writes the declaration, never commits
```

`authorize` needs protection already activated (`mneme protect activate`) and
merged to the default branch. It writes one event into the declaration and
stops. You commit it, open a PR, and have it reviewed and merged.
Authorization starts only when the event is on the default branch. `revoke`
works the same way. Deleting the file is not a revocation.

While the baseline is verified as authorized, the hook refuses a direct write
(exit 2, "operational refusal (UNEVALUATED: ...)", never a decision violation)
when:

- canonical memory is missing,
- the check did not run, was untrusted, or was incomplete,
- the local declaration differs from the baseline (including an older copy:
  update from the default branch), or
- the selected memory is not the declared `.mneme/project_memory.json`. Since
  T-08 P2-first this happens when the declared memory is missing and another
  memory is selected (a parent-directory memory, or `MNEME_MEMORY` filling the
  absence); the remediation then says to restore the declared memory.

If the baseline cannot be verified (network, DNS, TLS, authentication,
timeout, missing ref, invalid evidence, or no usable `origin`), the hook does
not refuse. It writes the reason to stderr, and it also tells Claude through
one PreToolUse `additionalContext` message ("authorization could not be
verified … proceeded without fail-closed availability enforcement"). That
message means Mneme did not refuse the attempted edit. It is not evidence
that the file was changed, and it is not a check result. In warn mode the
text is appended to the warn-mode `defer` reason instead, which Claude Code
does not show to Claude. A trusted strict `FAIL` still blocks as usual. A
revoked or never-authorized baseline never refuses on availability.

Limits:

- **Deleting the local declaration can silently disable opt-in fail-closed
  protection.**
- Only `origin` remotes that can be read anonymously over HTTPS are supported.
  Private repositories cannot enroll yet.
- Nothing is cached. Every direct write in an enrolled repository makes
  live Git requests: about 2 s median to github.com in our measurements, with
  a 15 s budget.
- Review, approver independence and branch protection are recorded as
  attestations and never verified. Edits to `.git/config`, removal of the
  hook, and verifier denial are not protected against.
- The benchmark-only `MNEME_HOOK_CHECK_TRANSPORT=inprocess` transport exits 0
  on its own timeout and is not supported in an authorized repository.

---

## Troubleshooting

**Hook is not firing**
- Confirm `mneme-hook` is on `$PATH`: `which mneme-hook` (or `where mneme-hook` on Windows).
- If not, the pip scripts directory may not be on `$PATH`. Add it, or install with `pipx`.
- Confirm `.claude/settings.json` contains the `PreToolUse` entry (run the installer again).

**Hook fires but nothing is blocked**
- Confirm `.mneme/project_memory.json` exists in the project root (or a parent directory).
- Check your decision scope keywords against the file names being edited — see the
  retrieval section above.
- Switch to warn mode temporarily and check stderr output from `mneme-hook` for clues.

**Too many false positives / blocks**
- Switch to `MNEME_HOOK_MODE=warn` while refining your decisions.
- Review the triggered anti-patterns with `/mneme:context` to see if they're too broad.

**`mneme check` is slow**
- The hook has a 10 s timeout and fails open on expiry. Retrieval is fully local and
  deterministic — keyword-overlap scoring over your decisions, with no network calls,
  no embeddings, and no Anthropic API round-trip — so any slowness is local work, not
  API latency. If it's consistently slow, the usual causes are a very large
  `.mneme/project_memory.json` (every decision is parsed and scored on each check) or
  CLI process startup overhead. Trimming or splitting an oversized memory file and
  pruning stale decisions are the effective fixes.
