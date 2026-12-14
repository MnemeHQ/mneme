# CM-01 successor-r1: patched dependency environment

Successor dependency environment for the CM-01 harnesses (M1–M8, P0-F1, P0 cancellation, B0-M). In the successor environment it addresses the 11 npm advisories Socket reports on the CM-01 projects (10 medium or higher, plus the low Hono advisory GHSA-3gg2-335m-rxc6), without touching historical evidence. It is not a repository-wide security clearance: the historical locks still carry the vulnerable versions, and the twelfth alert (Python `opentelemetry-api`) is out of scope. Tracked under MnemeHQ/mneme-growth-ops#157.

## What changed

Each affected project under `validation/cm01/<project>/` has a successor copy of its `package.json` and `package-lock.json` here, at the same relative path. The successor locks differ from the historical ones only in these four packages:

| Package | Historical | Successor | Advisory floor |
|---|---|---|---|
| cross-spawn (via `@modelcontextprotocol/sdk`) | 7.0.6 | 7.1.2 | 7.1.1 |
| hono (via SDK) | 4.13.13 / 4.13.14 | 4.13.24 | 4.13.16 |
| @hono/node-server (via SDK) | 2.1.5 | 2.1.11 | 2.1.6 |
| ajv (direct pin, and via SDK) | 8.17.1 | 8.20.0 | 8.18.0 |

- All new versions are within the semver ranges the pinned SDK (1.32.2, still the latest) already declares.
- The direct `ajv` pin moved from `8.17.1` to `8.20.0`. M1 never pinned ajv directly and already resolved 8.20.0.
- No other package in any lock changed version.
- `npm audit --package-lock-only` reports 0 vulnerabilities for the successor locks.
- `s1a-local/package-lock.json` (E0: Code Mode + QuickJS) has none of the affected packages, so it has no successor copy.

## What did not change

- Every historical `package.json`, `package-lock.json`, source file, fixture and evidence file under `validation/cm01/` is unchanged. Their recorded digests still verify (see `b0-benchmark/VERIFICATION.md`).
- The original verdicts stand as recorded: M1–M3 and M5–M8 PASS, M4 FAIL, P0 cancellation FAIL, F1 PASS, B0-M PASS.
- The historical locks still carry the vulnerable versions, so Socket keeps reporting them. They are historical records, not for routine execution; see `../HISTORICAL.md`.
- The Python `opentelemetry-api` 1.45.1 alert comes from the trusted-gate evaluator lock. It is out of scope here and needs a separate owner decision.

## Replay

`replay.mjs` re-runs each harness with the successor locks, at the harness's own declared baseline commit, in a throwaway detached worktree, and compares the fresh verdict with the tracked historical verdict.

```text
node validation/cm01/successor-r1/replay.mjs            # all groups
node validation/cm01/successor-r1/replay.mjs s1a-m      # one group
```

| Group | Baseline | Runs | Expected harness exit | Expected verifier |
|---|---|---|---|---|
| `s1a-m` | `942de7b` | M1–M8 (`npm run mN`) | 0, except M4: 1 | none |
| `p0-f1` | `adf50933` | `run-f1.mjs` + `verify-f1-evidence.mjs` | 0 | exit 0, VERIFIED, no failed checks |
| `p0-cancellation` | `ddeb85e` | `run-cancellation.mjs` + `verify-evidence.mjs` | 1 (recorded FAIL) | exit 0, VERIFIED, no failed checks |
| `b0-benchmark` | `f8591102` | `run-b0m.mjs` + `verify-b0m-evidence.mjs` | 0 | exit 1, BLOCKED, exactly `B0M-ONLY-B0` |

A group is accepted only if all of these hold:

- **Committed inputs only.** The harness overlay comes from `git archive HEAD` and the successor pairs from `git show HEAD:…`. The runner refuses to start if anything under `successor-r1/` other than `evidence/` differs from HEAD. Reports record HEAD, the overlay tree ids, and the git blob id and SHA-256 of every pair applied.
- **Declared inventory.** Every installed project either has a successor pair or is declared unaffected (`s1a-local`). Each successor project must resolve all four patched packages at or above the floors. Malformed versions fail, and so does any patched package found in an unaffected project.
- **Fresh evidence.** Each run's historical evidence is deleted from the worktree before the harness starts, except declared inputs (F1's `calibration-100ms*.json` from its separate calibration run). The verdict file must then exist, be newer than the run's start, parse, and carry every summarized field. Reports record the SHA-256 of every evidence file the run produced.
- **Exit codes.** Each harness must exit with its declared code. A crash, timeout, signal or spawn failure is never read as a recorded FAIL. Each verifier must match its exit code, status and exact failed-check set.
- **Tree outside the overlay.** Compared with the baseline, it may differ only by the successor pairs applied there, each byte-identical to its committed blob (`node_modules` excluded).
- **Cleanup.** The worktree and the environment sandbox must both be removed.

**Why each group replays at its own baseline.** The harnesses' M4 guard and declared-baseline checks are tied to those commits. Running from current `main` fails the guard because of later, legitimate ADR-034 M4 work, whatever the dependencies are. The same applies to M4's ADR-9902 checks, which behave differently with the current `mneme` code.

**Expected verifier result for B0.** `verify-b0m-evidence.mjs` check `B0M-ONLY-B0` requires the tree to differ from the baseline only under `b0-benchmark/`. B0 imports the F1 dependency tree, so the successor swaps `p0-f1/package.json` and `p0-f1/package-lock.json`, and that check fails by construction. The runner accepts it only together with the tree check above: the two F1 files must be the only difference outside `b0-benchmark/` and byte-identical to the committed pair. The historical verifier is unchanged.

**Not replayed:** `verify-b0m-supplemental.mjs` pins the historical B0 and F1 lock digests by design, so under successor locks it fails on those digests and nothing else. Full successor verification of the supplemental raw-transport evidence is therefore not claimed.

## Execution boundary

The runner reduces the environment. It does not sandbox anything.

- Harnesses, verifiers, `npm`, `git` and `tar` get a reduced environment. Only system variables, `PATH`, `TEMP`/`TMP` and `CM01_PYTHON` pass through. `HOME`, `USERPROFILE`, `APPDATA` and `LOCALAPPDATA` point to an empty per-group sandbox. npm uses a sandbox cache and an empty user config, so `~/.npmrc` is not read.
- `PATH` is inherited, because the harnesses resolve their Python through it. `node`, `npm-cli.js`, `git`, `tar` and Python are resolved once and their absolute paths recorded. The runner's own invocations use no shell (npm runs as `node npm-cli.js`). The processes they start can: npm runs package scripts through a shell, and the unchanged historical harnesses run shell commands themselves (for example `execSync("npm --version")` in `run-m1.mjs`). The harness sources are left unchanged to preserve the historical evidence.
- Every directly supervised process has a timeout: install 15 min, harness 30 min, verifier 10 min, git 5 min. A timeout stops that process. Processes it started are not guaranteed to stop. A non-zero or unexpected exit, a timeout, a signal or a spawn error fails the run, the install or the verifier.
- **Network access is not restricted.** `npm ci` needs the public registry, and the runner does not cut the network for later steps.
- A process can still read any file the operating-system user can read.

Run it only on a disposable machine or VM with no credentials, signed in as an unprivileged user. Never run it in CI or on a workstation that holds tokens. See `../HISTORICAL.md`.

## Result (2026-12-14, runner commit `0a1202f4`, Windows 11, Node 24.13.1, npm 11.8.0, Python 3.12.10)

| Group | Harness exit | Fresh verdict vs recorded | Verifier | Tree outside overlay |
|---|---|---|---|---|
| `s1a-m` | 0, M4: 1 | M1–M3 and M5–M8 PASS, M4 FAIL (same) | n/a | unchanged |
| `p0-f1` | 0 | PASS (same) | VERIFIED | unchanged |
| `p0-cancellation` | 1 | FAIL (same as the original P0 finding) | VERIFIED | unchanged |
| `b0-benchmark` | 0 | PASS (same) | BLOCKED, exactly `B0M-ONLY-B0` | only the two F1 pair files, byte-identical to HEAD |

Every successor tree resolved cross-spawn 7.1.2, hono 4.13.24, @hono/node-server 2.1.11 and ajv 8.20.0, all above the floors. `s1a-local` resolved none of them.

An earlier attempt at this commit was interrupted when the host slept and lost its network. `npm ci` and `git` timed out, and the runner rejected those groups instead of passing them. That attempt was discarded, and the clean rerun above produced the reports.

A fault probe replaced the F1 harness with a command that exits 0 and writes nothing. The runner rejected it: no fresh verdict, no parity, verifier mismatch.

**What this establishes.** Within the execution boundary above, the successor locks reproduce every recorded verdict from fresh runs on one Windows host. It does **not** establish:
- a Linux replay;
- network-isolated execution;
- successor verification of the supplemental raw-transport evidence;
- any model-mediated, efficiency or B0-A claim.

Reports are in `evidence/<group>.json`. Each one's `source_sha` names the commit whose runner and inputs produced it. Replay evidence carries its own provenance. It does not replace or re-sign the historical records.
