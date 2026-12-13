// CM-01 successor-r1 replay: re-run the historical CM-01 harnesses with the
// patched successor lockfiles, at each harness's own declared baseline commit,
// in a throwaway detached worktree. Historical manifests, lockfiles and
// evidence under validation/cm01/ are never modified.
//
// Usage (from the repository root, Node 24.13.1, on a disposable machine with
// no credentials; see README.md "Execution boundary"):
//   node validation/cm01/successor-r1/replay.mjs [group ...]
// Groups: s1a-m (M1-M8), p0-f1, p0-cancellation, b0-benchmark. Default: all.
//
// Every input comes from committed git objects at this checkout's HEAD: the
// harness overlay (git archive) and the successor package.json/package-lock.json
// pairs (git show). The runner refuses to start if successor-r1 inputs or this
// file differ from HEAD, so a dirty checkout cannot produce a report that names
// a commit it did not run.
//
// Each group:
//   1. git worktree add --detach <tmp> <baseline>
//   2. overlay the group's own harness directory from HEAD; the rest of the
//      tree stays at the baseline
//   3. overlay the successor pairs (from HEAD blobs) for the projects the group
//      installs; every installed project must have a pair or be declared
//      unaffected
//   4. delete each run's historical evidence in the worktree (declared inputs
//      excepted), so the run must write fresh evidence
//   5. npm ci --ignore-scripts; every successor project must resolve all
//      patched packages at or above the advisory floors
//   6. run each harness and verifier with a reduced environment and timeouts;
//      each must exit with its declared code, and verifiers must report their
//      exact expected status and failed-check set
//   7. the tree outside the overlay may differ from the baseline only by the
//      successor pairs applied, byte-identical to their HEAD blobs
//   8. compare the fresh verdict with the tracked historical verdict
//   9. remove the worktree and sandbox; cleanup failure fails the group
// The report is written to validation/cm01/successor-r1/evidence/<group>.json.
// Exit 0 only if every group is accepted.

import { execFileSync, spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from "node:fs";
import { platform, release, tmpdir } from "node:os";
import { dirname, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = resolve(HERE, "..", "..", "..");
const REL_HERE = "validation/cm01/successor-r1";
const EVIDENCE = join(HERE, "evidence");
const PATCHED = ["cross-spawn", "hono", "@hono/node-server", "ajv"];
const FLOORS = { "cross-spawn": "7.1.1", hono: "4.13.16", "@hono/node-server": "2.1.6", ajv: "8.18.0" };
const MIN = 60 * 1000;
const TIMEOUT = { git: 5 * MIN, install: 15 * MIN, harness: 30 * MIN, verify: 10 * MIN };

const M = ["m1", "m2", "m3", "m4", "m5", "m6", "m7", "m8"];
// The successor inventory: every project that must have a successor pair.
const SUCCESSOR_PROJECTS = ["b0-benchmark", "p0-cancellation", "p0-f1", ...M.map((m) => `s1a-local/${m}`)];
// Installed projects with no successor pair, because their lock contains none
// of the patched packages. Their installed tree must contain none either.
const UNAFFECTED_PROJECTS = ["s1a-local"];
const VERIFIED = { exit: 0, status: "VERIFIED", failed_checks: [] };

const GROUPS = {
  "s1a-m": {
    baseline: "942de7b121994647e99e9b862b44cda784c0ae84",
    overlay: ["s1a-local"],
    install: ["s1a-local", ...M.map((m) => `s1a-local/${m}`)],
    runs: M.map((m) => ({
      id: m,
      cwd: `s1a-local/${m}`,
      cmd: ["npm", "run", m],
      // M4 reproduces its recorded FAIL and the harness exits 1 for a FAIL.
      expectedExit: m === "m4" ? 1 : 0,
      evidenceDir: `s1a-local/${m}/evidence`,
      evidence: `s1a-local/${m}/evidence/${m}.json`,
      summarize: (j) => ({ verdict: j.verdict, checks: j.checks }),
    })),
  },
  "p0-f1": {
    baseline: "adf50933d0beac255ac2a134e00ee13d40442302",
    overlay: ["p0-f1"],
    install: ["s1a-local", "p0-f1"],
    runs: [{
      id: "f1",
      cwd: "p0-f1",
      cmd: ["node", "run-f1.mjs"],
      expectedExit: 0,
      verify: ["node", "verify-f1-evidence.mjs"],
      expectedVerifier: VERIFIED,
      evidenceDir: "p0-f1/evidence",
      // Inputs from the separate F1 calibration run, read by run-f1.mjs.
      evidenceInputs: ["calibration-100ms.json", "calibration-100ms-measurements.json"],
      evidence: "p0-f1/evidence/verdict.json",
      summarize: (j) => ({ verdict: j.verdict, failed_checks: j.failed_checks, p0_comparison_pass: j.p0_comparison_pass }),
    }],
  },
  "p0-cancellation": {
    baseline: "ddeb85eec8f7734edde1c921250592d51afedbee",
    overlay: ["p0-cancellation"],
    install: ["s1a-local", "p0-cancellation"],
    runs: [{
      id: "p0",
      cwd: "p0-cancellation",
      cmd: ["npm", "run", "p0"],
      // P0 reproduces its recorded FAIL and the harness exits 1 for a FAIL.
      expectedExit: 1,
      verify: ["node", "verify-evidence.mjs"],
      expectedVerifier: VERIFIED,
      evidenceDir: "p0-cancellation/evidence",
      evidence: "p0-cancellation/evidence/verdict.json",
      summarize: (j) => ({ verdict: j.verdict, failure_conditions_observed: j.failure_conditions_observed }),
    }],
  },
  "b0-benchmark": {
    baseline: "f8591102b2693379dabec9b5704862e194eca4ce",
    overlay: ["b0-benchmark"],
    install: ["s1a-local", "p0-f1", "b0-benchmark"],
    runs: [{
      id: "b0m",
      cwd: "b0-benchmark",
      cmd: ["node", "run-b0m.mjs"],
      expectedExit: 0,
      verify: ["node", "verify-b0m-evidence.mjs"],
      // B0M-ONLY-B0 requires the tree to differ from the baseline only under
      // b0-benchmark/. B0 imports the F1 tree, so the successor swaps
      // p0-f1/package.json and p0-f1/package-lock.json and that check fails by
      // construction. It is accepted only together with the tree check in
      // step 7, which proves those two files are the only difference outside
      // b0-benchmark/ and that they are byte-identical to the committed pair.
      expectedVerifier: { exit: 1, status: "BLOCKED", failed_checks: ["B0M-ONLY-B0"] },
      evidenceDir: "b0-benchmark/evidence",
      evidence: "b0-benchmark/evidence/verdict.json",
      summarize: (j) => ({ verdict: j.verdict, checks: j.checks }),
    }],
  },
};

const sha256 = (buf) => createHash("sha256").update(buf).digest("hex");
const sameSet = (a, b) => JSON.stringify([...a].sort()) === JSON.stringify([...b].sort());
const isVersion = (v) => typeof v === "string" && /^\d+\.\d+\.\d+$/.test(v);
const cmpVersion = (a, b) => { const x = a.split(".").map(Number), y = b.split(".").map(Number); for (let i = 0; i < 3; i++) if (x[i] !== y[i]) return x[i] - y[i]; return 0; };

// Reduced environment. HOME, USERPROFILE, APPDATA and LOCALAPPDATA point into a
// fresh empty sandbox, and npm uses a sandbox cache and an empty user config,
// so per-user config and credential files are not read through them. PATH is
// inherited because the harnesses resolve their Python through it. This is
// filtering, not a sandbox: see README.md "Execution boundary".
const PASS_THROUGH = ["PATH", "Path", "SYSTEMROOT", "SystemRoot", "WINDIR", "TEMP", "TMP", "COMSPEC", "PATHEXT", "CM01_PYTHON"];
function newSandbox(label) {
  const dir = mkdtempSync(join(tmpdir(), `cm01-successor-r1-env-${label}-`));
  for (const k of ["home", "userprofile", "appdata", "localappdata", "npm-cache"]) mkdirSync(join(dir, k));
  writeFileSync(join(dir, "npmrc"), "");
  const env = Object.fromEntries(PASS_THROUGH.filter((k) => process.env[k] !== undefined).map((k) => [k, process.env[k]]));
  for (const k of ["HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA"]) env[k] = join(dir, k.toLowerCase());
  env.npm_config_cache = join(dir, "npm-cache");
  env.npm_config_userconfig = join(dir, "npmrc");
  env.npm_config_update_notifier = "false";
  return { dir, env };
}
// The runner's own git/tar calls use a sandbox too; groups get a fresh one.
const RUNNER_SANDBOX = newSandbox("runner");
let ENV = RUNNER_SANDBOX.env;

// Executables are resolved once to absolute paths and recorded. The runner's
// own invocations use no shell: npm runs as node + npm-cli.js. What those
// processes start is outside the runner's control: npm runs package scripts
// through a shell, and the unchanged historical harnesses use shell commands
// themselves (for example execSync("npm --version") in run-m1.mjs).
function which(name) {
  const r = spawnSync(process.platform === "win32" ? "where" : "which", [name], { encoding: "utf8", env: ENV });
  const hit = (r.stdout || "").split(/\r?\n/).map((s) => s.trim()).find(Boolean);
  if (!hit) throw new Error(`executable not found: ${name}`);
  return hit;
}
function npmCli() {
  const dir = dirname(process.execPath);
  for (const p of [join(dir, "node_modules", "npm", "bin", "npm-cli.js"), join(dir, "..", "lib", "node_modules", "npm", "bin", "npm-cli.js")])
    if (existsSync(p)) return resolve(p);
  throw new Error("npm-cli.js not found next to the running node");
}
const BIN = { node: process.execPath, npm_cli: npmCli(), git: which("git"), tar: which("tar"), python: process.env.CM01_PYTHON || which("python") };
const argv = (cmd) => cmd[0] === "npm" ? [BIN.node, [BIN.npm_cli, ...cmd.slice(1)]] : cmd[0] === "node" ? [BIN.node, cmd.slice(1)] : [cmd[0], cmd.slice(1)];

const exec = (bin, args, opts = {}) => execFileSync(bin, args, { env: ENV, timeout: TIMEOUT.git, maxBuffer: 512 * 1024 * 1024, ...opts });
const git = (args, cwd = ROOT) => exec(BIN.git, args, { cwd, encoding: "utf8" }).trim();
const headBlob = (path) => exec(BIN.git, ["show", `HEAD:${path}`], { cwd: ROOT });
const run = (cmd, cwd, timeout) => {
  const [bin, args] = argv(cmd);
  const r = spawnSync(bin, args, { cwd, env: ENV, encoding: "utf8", shell: false, timeout, maxBuffer: 256 * 1024 * 1024 });
  return { exit: r.status, signal: r.signal ?? null, timed_out: r.error?.code === "ETIMEDOUT", spawn_error: r.error && r.error.code !== "ETIMEDOUT" ? String(r.error.message) : null,
    stdout_full: r.stdout || "", stderr_tail: (r.stderr || "").slice(-2000) };
};
const version = (bin, args) => { try { return exec(bin, args, { encoding: "utf8" }).trim(); } catch { return null; } };

function installedVersions(projectDir) {
  const found = {};
  const walk = (nm) => { if (!existsSync(nm)) return; for (const e of readdirSync(nm, { withFileTypes: true })) {
    if (!e.isDirectory()) continue;
    const scoped = e.name.startsWith("@");
    for (const name of scoped ? readdirSync(join(nm, e.name)).map((n) => `${e.name}/${n}`) : [e.name]) {
      const pj = join(nm, name, "package.json");
      if (PATCHED.includes(name) && existsSync(pj)) (found[name] ||= new Set()).add(JSON.parse(readFileSync(pj, "utf8")).version);
      walk(join(nm, name, "node_modules"));
    }
  } };
  walk(join(projectDir, "node_modules"));
  return Object.fromEntries(Object.entries(found).map(([k, v]) => [k, [...v].sort()]));
}

function hashTree(dir) {
  const out = {};
  const walk = (d) => { for (const e of readdirSync(d, { withFileTypes: true })) {
    const p = join(d, e.name);
    if (e.isDirectory()) walk(p); else out[relative(dir, p).replaceAll("\\", "/")] = sha256(readFileSync(p));
  } };
  if (existsSync(dir)) walk(dir);
  return Object.fromEntries(Object.entries(out).sort(([a], [b]) => a.localeCompare(b)));
}

// Refuse to run from a checkout whose replay inputs differ from HEAD.
function assertCleanInputs() {
  const dirty = git(["status", "--porcelain=v1", "--untracked-files=all", "--", REL_HERE, `:(exclude)${REL_HERE}/evidence`]);
  if (dirty) throw new Error(`successor-r1 inputs differ from HEAD; commit or discard first:\n${dirty}`);
  for (const p of SUCCESSOR_PROJECTS) for (const f of ["package.json", "package-lock.json"])
    git(["cat-file", "-e", `HEAD:${REL_HERE}/${p}/${f}`]);
}

function replayGroup(name, runtime) {
  const g = GROUPS[name];
  const sandbox = newSandbox(name);
  ENV = sandbox.env;
  const wt = mkdtempSync(join(tmpdir(), `cm01-successor-r1-${name}-`));
  rmSync(wt, { recursive: true, force: true });
  const problems = [];
  const pairs = g.install.filter((p) => SUCCESSOR_PROJECTS.includes(p));
  const report = { schema: "mneme.cm01.successor-r1.replay/v2", group: name, started_at: new Date().toISOString(),
    baseline: g.baseline, source_sha: git(["rev-parse", "HEAD"]), runtime,
    execution_boundary: { environment: "reduced: HOME/USERPROFILE/APPDATA/LOCALAPPDATA and npm cache/userconfig redirected to an empty per-group sandbox; PATH inherited",
      shell: "none in the runner's direct invocations; npm scripts and the historical harnesses use shells",
      timeouts: "apply to directly supervised processes; descendants are not guaranteed to be terminated",
      network_isolation: "not enforced by the runner", timeouts_ms: TIMEOUT },
    inputs: { overlay_trees: Object.fromEntries(g.overlay.map((d) => [d, git(["rev-parse", `HEAD:validation/cm01/${d}`])])), successor_pairs: {} },
    projects: {}, runs: [] };
  try {
    git(["worktree", "add", "--detach", wt, g.baseline]);
    // Only the group's own harness directory comes from HEAD: everything else
    // stays at the baseline, so the harnesses' preservation and git-status
    // checks see the frozen tree.
    const tar = exec(BIN.git, ["archive", "HEAD", ...g.overlay.map((d) => `validation/cm01/${d}`)], { cwd: ROOT });
    exec(BIN.tar, ["-x", "-f", "-", "-C", wt], { input: tar });

    for (const p of g.install) if (!SUCCESSOR_PROJECTS.includes(p) && !UNAFFECTED_PROJECTS.includes(p))
      throw new Error(`installed project ${p} has no successor pair and is not declared unaffected`);
    for (const p of pairs) {
      report.inputs.successor_pairs[p] = {};
      for (const f of ["package.json", "package-lock.json"]) {
        const blob = headBlob(`${REL_HERE}/${p}/${f}`);
        writeFileSync(join(wt, "validation", "cm01", p, f), blob);
        report.inputs.successor_pairs[p][f] = { git_blob: git(["rev-parse", `HEAD:${REL_HERE}/${p}/${f}`]), sha256: sha256(blob) };
      }
    }

    // Historical evidence must not be readable as replay output.
    for (const r of g.runs) {
      const dir = join(wt, "validation", "cm01", r.evidenceDir);
      const keep = new Set(r.evidenceInputs ?? []);
      for (const e of existsSync(dir) ? readdirSync(dir) : []) if (!keep.has(e)) rmSync(join(dir, e), { recursive: true, force: true });
      if (existsSync(join(wt, "validation", "cm01", r.evidence))) throw new Error(`stale evidence survived for ${r.id}`);
      for (const f of keep) if (!existsSync(join(dir, f))) throw new Error(`declared evidence input missing for ${r.id}: ${f}`);
    }

    for (const p of g.install) {
      const dir = join(wt, "validation", "cm01", p);
      const ci = run(["npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund"], dir, TIMEOUT.install);
      const ciOk = ci.exit === 0 && !ci.timed_out && ci.signal === null && ci.spawn_error === null;
      const versions = installedVersions(dir);
      const malformed = Object.entries(versions).flatMap(([k, vs]) => vs.filter((v) => !isVersion(v)).map((v) => `${k}@${v}`));
      const belowFloor = Object.entries(versions).flatMap(([k, vs]) => vs.filter((v) => isVersion(v) && cmpVersion(v, FLOORS[k]) < 0).map((v) => `${k}@${v}`));
      const missing = SUCCESSOR_PROJECTS.includes(p) ? PATCHED.filter((k) => !versions[k]) : [];
      const unexpected = UNAFFECTED_PROJECTS.includes(p) ? Object.keys(versions) : [];
      report.projects[p] = { successor: SUCCESSOR_PROJECTS.includes(p), npm_ci_exit: ci.exit, package_lock_sha256: sha256(readFileSync(join(dir, "package-lock.json"))),
        npm_ci_signal: ci.signal, npm_ci_timed_out: ci.timed_out, npm_ci_spawn_error: ci.spawn_error, patched_versions: versions, below_floor: belowFloor, missing_patched: missing, malformed_versions: malformed, unexpected_patched: unexpected };
      if (!ciOk) throw new Error(`npm ci failed in ${p}: ${ci.spawn_error ?? ci.signal ?? ci.stderr_tail}`);
      if (belowFloor.length || missing.length || malformed.length || unexpected.length) problems.push(`dependency inventory failed in ${p}`);
    }

    for (const r of g.runs) {
      const dir = join(wt, "validation", "cm01", r.cwd);
      const evidencePath = join(wt, "validation", "cm01", r.evidence);
      const startedMs = Date.now();
      const h = run(r.cmd, dir, TIMEOUT.harness);
      const v = r.verify ? run(r.verify, dir, TIMEOUT.verify) : null;
      const fresh = existsSync(evidencePath) && statSync(evidencePath).mtimeMs >= startedMs - 2000;
      let replay = null, parseError = null;
      try { replay = r.summarize(JSON.parse(readFileSync(evidencePath, "utf8"))); } catch (e) { parseError = String(e.message); }
      const complete = replay !== null && Object.values(replay).every((x) => x !== undefined);
      const hist = r.summarize(JSON.parse(headBlob(`validation/cm01/${r.evidence}`).toString("utf8")));
      let verifier = null;
      if (v) {
        const summary = (() => { try { return JSON.parse(v.stdout_full.trim().split(/\r?\n/).filter((l) => l.startsWith("{")).pop()); } catch { return null; } })();
        const ev = r.expectedVerifier;
        verifier = { command: r.verify.join(" "), exit: v.exit, signal: v.signal, timed_out: v.timed_out, spawn_error: v.spawn_error, verification_status: summary?.verification_status ?? null,
          failed_checks: summary?.failed_checks ?? null, expected: ev, stderr_tail: v.stderr_tail };
        verifier.ok = v.exit === ev.exit && !v.timed_out && v.signal === null && v.spawn_error === null && verifier.verification_status === ev.status
          && Array.isArray(verifier.failed_checks) && sameSet(verifier.failed_checks, ev.failed_checks);
      }
      const entry = { id: r.id, command: r.cmd.join(" "), exit: h.exit, expected_exit: r.expectedExit, signal: h.signal, timed_out: h.timed_out, spawn_error: h.spawn_error,
        exit_ok: h.exit === r.expectedExit && !h.timed_out && h.signal === null && h.spawn_error === null,
        evidence: { path: r.evidence, fresh, parse_error: parseError, complete, files: hashTree(join(wt, "validation", "cm01", r.evidenceDir)) },
        verifier, historical: hist, replay, verdict_parity: complete && JSON.stringify(hist) === JSON.stringify(replay) };
      if (!entry.exit_ok) entry.harness_stderr_tail = h.stderr_tail;
      entry.accepted = entry.exit_ok && fresh && complete && entry.verdict_parity && (!verifier || verifier.ok);
      report.runs.push(entry);
    }

    // Outside the overlay, the tree may differ from the baseline only by the
    // successor pairs applied, and those must equal their committed blobs.
    // Porcelain lines start with a two-column status code that may begin with
    // a space, so this output must not be trimmed.
    const outside = exec(BIN.git, ["status", "--porcelain=v1", "--untracked-files=all", "--", ".", ":(exclude,glob)**/node_modules/**",
      ...g.overlay.map((d) => `:(exclude)validation/cm01/${d}`)], { cwd: wt, encoding: "utf8" });
    const changed = outside.split(/\r?\n/).filter(Boolean).map((l) => ({ code: l.slice(0, 2), path: l.slice(3) }));
    const outsidePairs = pairs.filter((p) => !g.overlay.some((d) => p === d || p.startsWith(`${d}/`)));
    const allowed = outsidePairs.flatMap((p) => ["package.json", "package-lock.json"].map((f) => `validation/cm01/${p}/${f}`));
    const byteIdentical = outsidePairs.every((p) => ["package.json", "package-lock.json"].every((f) =>
      sha256(readFileSync(join(wt, "validation", "cm01", p, f))) === report.inputs.successor_pairs[p][f].sha256));
    report.tree_outside_overlay = { changed, allowed, byte_identical_to_head: byteIdentical,
      ok: sameSet(changed.map((c) => c.path), allowed) && changed.every((c) => c.code === " M") && byteIdentical };
    if (!report.tree_outside_overlay.ok) problems.push("tree outside the overlay differs from baseline beyond the successor pairs");
  } catch (e) {
    problems.push(`aborted: ${e.message}`);
  } finally {
    ENV = RUNNER_SANDBOX.env;
    try { git(["worktree", "remove", "--force", wt]); } catch { /* checked below */ }
    try { git(["worktree", "prune"]); } catch { /* checked below */ }
    report.worktree_removed = !existsSync(wt);
    try { rmSync(sandbox.dir, { recursive: true, force: true }); } catch { /* checked below */ }
    report.sandbox_removed = !existsSync(sandbox.dir);
    report.finished_at = new Date().toISOString();
  }
  if (!report.worktree_removed || !report.sandbox_removed) problems.push("cleanup failed");
  if (!sameSet(report.runs.map((r) => r.id), g.runs.map((r) => r.id))) problems.push("not every declared run completed");
  for (const r of report.runs) if (!r.accepted) problems.push(`run ${r.id} not accepted`);
  report.problems = problems;
  report.accepted = problems.length === 0;
  mkdirSync(EVIDENCE, { recursive: true });
  writeFileSync(join(EVIDENCE, `${name}.json`), `${JSON.stringify(report, null, 2)}\n`);
  return report;
}

const wanted = process.argv.slice(2).length ? process.argv.slice(2) : Object.keys(GROUPS);
for (const name of wanted) if (!GROUPS[name]) { console.error(`unknown group ${name}`); process.exit(2); }
let ok = true;
try {
  assertCleanInputs();
  const runtime = {
    platform: platform(), os_release: release(), node: process.version, npm: version(BIN.node, [BIN.npm_cli, "--version"]),
    python: version(BIN.python, ["--version"]), git: version(BIN.git, ["--version"]),
    mneme_hq: version(BIN.python, ["-c", "import importlib.metadata as m; print(m.version('mneme-hq'))"]),
    runner_sha256: sha256(readFileSync(fileURLToPath(import.meta.url))), executables: BIN,
  };
  for (const name of wanted) {
    const r = replayGroup(name, runtime);
    ok &&= r.accepted;
    console.log(`${name}: accepted=${r.accepted} ${r.runs.map((x) => `${x.id}:exit=${x.exit}/${x.expected_exit},fresh=${x.evidence.fresh},${x.verdict_parity ? "match" : "DIFF"}${x.verifier ? `,verify=${x.verifier.verification_status}${x.verifier.ok ? "" : "!"}` : ""}`).join(" ")}${r.problems.length ? ` problems=${JSON.stringify(r.problems)}` : ""}`);
  }
} finally {
  rmSync(RUNNER_SANDBOX.dir, { recursive: true, force: true });
}
process.exit(ok ? 0 : 1);
