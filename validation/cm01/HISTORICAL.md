# CM-01 historical dependency trees

The `package.json` / `package-lock.json` pairs under `validation/cm01/` (S1-A1 M1–M8, P0-F1, P0 cancellation, B0-M) are **historical evidence**. Their digests are part of the recorded verification, so they are kept byte-for-byte and are never refreshed in place.

They resolve dependency versions with published advisories. The most serious is cross-spawn 7.0.6, which has Windows command-injection issues. The others are in hono, @hono/node-server and ajv; see MnemeHQ/mneme-growth-ops#157.

**Do not install or run these historical trees for routine work, and never on a machine or CI runner that holds credentials.** To reproduce or extend a CM-01 result, use the patched successor environment and its replay runner in [`successor-r1/`](successor-r1/README.md).

## Accepted advisory register

The advisories below are known, open, and deliberately **not remediated in place**, because fixing them would rewrite historical evidence. Each one is fixed in the patched successor tree that supersedes the historical one. This register is the auditable record of that risk acceptance. The matching Socket triage entries ("ignore", with a note pointing here) live in the Socket organisation, not in this repository, so this file is the version-controlled source of truth.

- **Scope:** the 11 historical trees only: `s1a-local/m1`–`m8`, `p0-f1`, `p0-cancellation` and `b0-benchmark` (`package-lock.json` in each).
- **Superseded by:** the same 11 paths under `successor-r1/`. Those pin cross-spawn 7.1.2, hono 4.13.24, @hono/node-server 2.1.11 and ajv 8.20.0, so they satisfy every patched version below and stay fully scanned.
- **Owner:** repository owner. **Accepted:** 2026-12-14. Analysis: MnemeHQ/mneme-growth-ops#157; successor and replay: MnemeHQ/mneme#869.

| Advisory | Package @ historical version | Severity | First patched | Exposure in these trees |
| --- | --- | --- | --- | --- |
| [GHSA-ghv9-86vm-4v8m](https://github.com/advisories/GHSA-ghv9-86vm-4v8m) | cross-spawn @ 7.0.6 | Critical | 7.1.0 | Local, operator-controlled: only if a historical harness is run on Windows with `CM01_PYTHON` set to a batch shim |
| [GHSA-w3gc-668g-rf8f](https://github.com/advisories/GHSA-w3gc-668g-rf8f) | cross-spawn @ 7.0.6 | High | 7.1.1 | Local, operator-controlled (as above) |
| [GHSA-m6qr-m48x-3xhh](https://github.com/advisories/GHSA-m6qr-m48x-3xhh) | cross-spawn @ 7.0.6 | High | 7.1.0 | Local, operator-controlled (as above) |
| [GHSA-46wx-v44x-9hh2](https://github.com/advisories/GHSA-46wx-v44x-9hh2) | hono @ 4.13.13 / 4.13.14 (B0) | Medium | 4.13.16 | Not reachable: harnesses use stdio transport only, no HTTP |
| [GHSA-4h7h-rv7c-7m2v](https://github.com/advisories/GHSA-4h7h-rv7c-7m2v) | hono @ 4.13.13 / 4.13.14 | Medium | 4.13.16 | Not reachable (stdio only) |
| [GHSA-4m76-xfj5-7975](https://github.com/advisories/GHSA-4m76-xfj5-7975) | hono @ 4.13.13 / 4.13.14 | Medium | 4.13.16 | Not reachable (stdio only) |
| [GHSA-h7mg-cq63-vhpq](https://github.com/advisories/GHSA-h7mg-cq63-vhpq) | hono @ 4.13.13 / 4.13.14 | Medium | 4.13.16 | Not reachable (stdio only) |
| [GHSA-3gg2-335m-rxc6](https://github.com/advisories/GHSA-3gg2-335m-rxc6) | hono @ 4.13.13 / 4.13.14 | Low | 4.13.16 | Not reachable (stdio only) |
| [GHSA-jpvv-r467-5p4w](https://github.com/advisories/GHSA-jpvv-r467-5p4w) | @hono/node-server @ 2.1.5 | Medium | 2.1.6 | Not reachable (stdio only) |
| [GHSA-qv5m-9pm6-hqp3](https://github.com/advisories/GHSA-qv5m-9pm6-hqp3) | @hono/node-server @ 2.1.5 | Medium | 2.1.6 | Not reachable (stdio only) |
| [GHSA-2g4f-4pwh-qvx6](https://github.com/advisories/GHSA-2g4f-4pwh-qvx6) | ajv @ 8.17.1 (10 trees; M1 resolves 8.20.0) | Medium | 8.18.0 | Not reachable from harness code (`$data` not enabled); the SDK's internal Ajv use was not inspected |

Exposure classifications come from the #157 analysis. They are not exploit tests.

### Conditions of acceptance

- No workflow, installer, test suite or script installs or runs these trees. As of 2026-12-14 none does: `successor-r1/replay.mjs` reads them only to check that they are unchanged.
- The trees are not published. The `mneme-hq` package includes only `mneme*` packages, not `validation/`.
- Socket exceptions are entered per advisory **and** exact package version, never as a directory-wide `socket.yml` ignore, so new advisories on these trees and any alert on the successor trees still surface.

### Review triggers

Re-review this register, and the matching Socket triage entries, when any of the following happens:

- A new advisory is published against any package version pinned in these trees.
- A workflow, script or test starts installing or running a historical tree.
- An exact version listed here appears anywhere else in the Socket organisation. Org-scoped triage would hide it there too.
- 12 months have passed since the last review (next: 2027-12-14).
