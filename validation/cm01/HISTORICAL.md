# CM-01 historical dependency trees

The `package.json` / `package-lock.json` pairs under `validation/cm01/` (S1-A1 M1–M8, P0-F1, P0 cancellation, B0-M) are **historical evidence**. Their digests are part of the recorded verification, so they are kept byte-for-byte and are never refreshed in place.

They resolve dependency versions with published advisories. The most serious is cross-spawn 7.0.6, which has Windows command-injection issues. The others are in hono, @hono/node-server and ajv; see MnemeHQ/mneme-growth-ops#157.

**Do not install or run these historical trees for routine work, and never on a machine or CI runner that holds credentials.** To reproduce or extend a CM-01 result, use the patched successor environment and its replay runner in [`successor-r1/`](successor-r1/README.md).
