# CM-01 successor-r1: patched dependency environment

Successor dependency environment for the CM-01 harnesses (M1–M8, P0-F1, P0 cancellation, B0-M). It clears the 11 medium-or-higher Socket repository alerts on the CM-01 npm projects, plus the low Hono advisory, without touching historical evidence. Tracked under MnemeHQ/mneme-growth-ops#157.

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

`replay.mjs` re-runs each harness with the successor locks, at the harness's own declared baseline commit, in a throwaway detached worktree. It uses a minimal environment that passes no API keys or tokens. It then compares the replay verdict with the tracked historical verdict.

```text
node validation/cm01/successor-r1/replay.mjs            # all groups
node validation/cm01/successor-r1/replay.mjs s1a-m      # one group
```

| Group | Baseline | Runs |
|---|---|---|
| `s1a-m` | `942de7b` | M1–M8 (`npm run mN`) |
| `p0-f1` | `adf50933` | `run-f1.mjs` + `verify-f1-evidence.mjs` |
| `p0-cancellation` | `ddeb85e` | `run-cancellation.mjs` + `verify-evidence.mjs` |
| `b0-benchmark` | `f8591102` | `run-b0m.mjs` + `verify-b0m-evidence.mjs` |

**Why each group replays at its own baseline.** The harnesses' M4 guard and declared-baseline checks are tied to those commits. Running from current `main` fails the guard because of later, legitimate ADR-034 M4 work, whatever the dependencies are. The same applies to M4's ADR-9902 checks, which behave differently with the current `mneme` code.

**Expected verifier result for B0.** `verify-b0m-evidence.mjs` check `B0M-ONLY-B0` requires the tree to differ from the baseline only under `b0-benchmark/`. B0 imports the F1 dependency tree, so the successor swaps `p0-f1/package.json` and `p0-f1/package-lock.json`, and that check fails by construction. `replay.mjs` lists it as the one expected failure, and any other failed verifier check fails the replay.

**Not replayed:** `verify-b0m-supplemental.mjs` pins the historical B0 and F1 lock digests by design, so under successor locks it fails on those digests and nothing else.

## Result (2026-12-11, Windows, Node 24.13.1, Python 3.12.10)

| Group | Verdict parity | Verifier |
|---|---|---|
| `s1a-m` | M1–M3 and M5–M8 PASS, M4 FAIL (same as recorded) | n/a |
| `p0-f1` | PASS (same as recorded) | VERIFIED |
| `p0-cancellation` | FAIL (same as the original P0 finding) | VERIFIED |
| `b0-benchmark` | PASS (same as recorded) | only `B0M-ONLY-B0`, expected (see above) |

Every installed tree resolved cross-spawn 7.1.2, hono 4.13.24, @hono/node-server 2.1.11 and ajv 8.20.0, all above the advisory floors.

Reports are written to `evidence/<group>.json`. Each one records:
- the baseline and source SHA;
- the lock digest and resolved versions of the patched packages for each project, with a floor check;
- harness and verifier exit codes;
- the historical and replay verdicts side by side.

Replay evidence carries its own provenance. It does not replace or re-sign the historical records.
