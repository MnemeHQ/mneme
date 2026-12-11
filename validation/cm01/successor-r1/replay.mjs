// CM-01 successor-r1 replay: re-run the historical CM-01 harnesses with the
// patched successor lockfiles, at each harness's own declared baseline commit,
// in a throwaway detached worktree. Historical manifests, lockfiles and
// evidence under validation/cm01/ are never modified.
//
// Usage (from the repository root, Node 24.13.1):
//   node validation/cm01/successor-r1/replay.mjs [group ...]
// Groups: s1a-m (M1-M8), p0-f1, p0-cancellation, b0-benchmark. Default: all.
//
// Each group:
//   1. git worktree add --detach <tmp> <baseline>
//   2. overlay the group's own harness directory from the source commit
//      (this checkout's HEAD); the rest of the tree stays at the baseline
//   3. overlay successor-r1 package.json/package-lock.json pairs for the
//      projects the group installs
//   4. npm ci --ignore-scripts in the group's projects
//   5. run the harness and its evidence verifier with a minimal environment
//      (no API keys, tokens or other inherited secrets)
//   6. compare the replay verdict with the tracked historical verdict
//   7. remove the worktree
// The report is written to validation/cm01/successor-r1/evidence/<group>.json.

import { execFileSync, spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, copyFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = resolve(HERE, "..", "..", "..");
const CM01 = join(ROOT, "validation", "cm01");
const EVIDENCE = join(HERE, "evidence");
const PATCHED = ["cross-spawn", "hono", "@hono/node-server", "ajv"];
const FLOORS = { "cross-spawn": "7.1.1", hono: "4.13.16", "@hono/node-server": "2.1.6", ajv: "8.18.0" };

const M = ["m1", "m2", "m3", "m4", "m5", "m6", "m7", "m8"];
const GROUPS = {
  "s1a-m": {
    baseline: "942de7b121994647e99e9b862b44cda784c0ae84",
    overlay: ["s1a-local"],
    install: ["s1a-local", ...M.map((m) => `s1a-local/${m}`)],
    runs: M.map((m) => ({
      id: m,
      cwd: `s1a-local/${m}`,
      cmd: ["npm", "run", m],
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
      verify: ["node", "verify-f1-evidence.mjs"],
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
      verify: ["node", "verify-evidence.mjs"],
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
      verify: ["node", "verify-b0m-evidence.mjs"],
      // B0M-ONLY-B0 requires the working tree to differ from the baseline only
      // under b0-benchmark/. The successor deliberately swaps p0-f1's
      // package.json/package-lock.json (B0 imports the F1 tree), so this one
      // check is expected to fail under replay and only this one.
      expectedVerifierFailures: ["B0M-ONLY-B0"],
      evidence: "b0-benchmark/evidence/verdict.json",
      summarize: (j) => ({ verdict: j.verdict, checks: j.checks }),
    }],
  },
};

const ENV_KEEP = ["PATH", "Path", "SYSTEMROOT", "SystemRoot", "WINDIR", "TEMP", "TMP", "USERPROFILE",
  "APPDATA", "LOCALAPPDATA", "COMSPEC", "PATHEXT", "HOME", "HOMEDRIVE", "HOMEPATH", "CM01_PYTHON"];
const minimalEnv = () => Object.fromEntries(ENV_KEEP.filter((k) => process.env[k] !== undefined).map((k) => [k, process.env[k]]));

const sha256 = (p) => createHash("sha256").update(readFileSync(p)).digest("hex");
const git = (args, cwd = ROOT) => execFileSync("git", args, { cwd, encoding: "utf8" }).trim();
const run = (cmd, cwd) => {
  const r = spawnSync(cmd[0], cmd.slice(1), { cwd, env: minimalEnv(), encoding: "utf8", shell: process.platform === "win32" && cmd[0] === "npm", maxBuffer: 256 * 1024 * 1024 });
  return { exit: r.status, stdout_full: r.stdout || "", stdout_tail: (r.stdout || "").slice(-2000), stderr_tail: (r.stderr || "").slice(-2000) };
};
const historical = (path) => JSON.parse(git(["show", `HEAD:validation/cm01/${path}`]));
const cmpVersion = (a, b) => { const x = a.split(".").map(Number), y = b.split(".").map(Number); for (let i = 0; i < 3; i++) if (x[i] !== y[i]) return x[i] - y[i]; return 0; };

function successorPairs() {
  const out = [];
  const walk = (d) => { for (const e of readdirSync(d, { withFileTypes: true })) {
    if (e.isDirectory() && e.name !== "evidence" && e.name !== "node_modules") walk(join(d, e.name));
    else if (e.name === "package-lock.json") out.push(relative(HERE, d).replaceAll("\\", "/"));
  } };
  walk(HERE);
  return out.sort();
}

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

function replayGroup(name) {
  const g = GROUPS[name];
  const sourceSha = git(["rev-parse", "HEAD"]);
  const wt = mkdtempSync(join(tmpdir(), `cm01-successor-r1-${name}-`));
  const report = { schema: "mneme.cm01.successor-r1.replay/v1", group: name, started_at: new Date().toISOString(),
    baseline: g.baseline, source_sha: sourceSha, node: process.version, environment: "minimal (no inherited secrets)", projects: {}, runs: [] };
  try {
    git(["worktree", "add", "--detach", wt, g.baseline]);
    // Only the group's own harness directory comes from the source commit:
    // everything else stays exactly as it was at the baseline, so the
    // harnesses' preservation and git-status checks see the frozen tree.
    const tar = execFileSync("git", ["archive", "HEAD", ...g.overlay.map((d) => `validation/cm01/${d}`)], { cwd: ROOT, maxBuffer: 512 * 1024 * 1024 });
    execFileSync("tar", ["-x", "-f", "-", "-C", wt], { input: tar });
    const pairs = successorPairs().filter((p) => g.install.includes(p));
    for (const p of pairs) for (const f of ["package.json", "package-lock.json"])
      copyFileSync(join(HERE, p, f), join(wt, "validation", "cm01", p, f));
    report.overlay = g.overlay;
    report.successor_pairs_applied = pairs;
    for (const p of g.install) {
      const dir = join(wt, "validation", "cm01", p);
      const ci = run(["npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund"], dir);
      const versions = installedVersions(dir);
      const belowFloor = Object.entries(versions).flatMap(([k, vs]) => vs.filter((v) => cmpVersion(v, FLOORS[k]) < 0).map((v) => `${k}@${v}`));
      report.projects[p] = { npm_ci_exit: ci.exit, package_lock_sha256: sha256(join(dir, "package-lock.json")), patched_versions: versions, below_floor: belowFloor };
      if (ci.exit !== 0) throw new Error(`npm ci failed in ${p}: ${ci.stderr_tail}`);
    }
    for (const r of g.runs) {
      const dir = join(wt, "validation", "cm01", r.cwd);
      const exec = run(r.cmd, dir);
      const verify = r.verify ? run(r.verify, dir) : null;
      if (verify) {
        // Verifiers print one JSON summary; keep its status and failed check ids.
        const summary = (() => { try { return JSON.parse(verify.stdout_full.trim().split(/\r?\n/).filter((l) => l.startsWith("{")).pop()); } catch { return null; } })();
        verify.verification_status = summary?.verification_status ?? null;
        verify.failed_checks = summary?.failed_checks ?? null;
        delete verify.stdout_full;
      }
      delete exec.stdout_full;
      const replay = r.summarize(JSON.parse(readFileSync(join(wt, "validation", "cm01", r.evidence), "utf8")));
      const hist = r.summarize(historical(r.evidence));
      report.runs.push({ id: r.id, command: r.cmd.join(" "), exit: exec.exit,
        verifier: verify && { command: r.verify.join(" "), exit: verify.exit, verification_status: verify.verification_status,
          failed_checks: verify.failed_checks, expected_failures: r.expectedVerifierFailures ?? [],
          unexpected_failures: (verify.failed_checks ?? ["<unparsed>"]).filter((c) => !(r.expectedVerifierFailures ?? []).includes(c)),
          stderr_tail: verify.stderr_tail },
        historical: hist, replay, verdict_parity: JSON.stringify(hist) === JSON.stringify(replay) });
    }
  } finally {
    try { git(["worktree", "remove", "--force", wt]); } catch { /* reported below */ }
    report.worktree_removed = !existsSync(wt);
    report.finished_at = new Date().toISOString();
  }
  report.parity = report.runs.length > 0 && report.runs.every((r) => r.verdict_parity);
  report.all_patched = Object.values(report.projects).every((p) => p.below_floor.length === 0);
  report.verifiers_ok = report.runs.every((r) => !r.verifier || r.verifier.unexpected_failures.length === 0);
  mkdirSync(EVIDENCE, { recursive: true });
  writeFileSync(join(EVIDENCE, `${name}.json`), `${JSON.stringify(report, null, 2)}\n`);
  return report;
}

const wanted = process.argv.slice(2).length ? process.argv.slice(2) : Object.keys(GROUPS);
let ok = true;
for (const name of wanted) {
  if (!GROUPS[name]) { console.error(`unknown group ${name}`); process.exit(2); }
  const r = replayGroup(name);
  ok &&= r.parity && r.all_patched && r.verifiers_ok;
  console.log(`${name}: parity=${r.parity} all_patched=${r.all_patched} verifiers_ok=${r.verifiers_ok} runs=${r.runs.map((x) => `${x.id}:${x.verdict_parity ? "match" : "DIFF"}${x.verifier ? `/verify=${x.verifier.verification_status}${x.verifier.failed_checks?.length ? `[${x.verifier.failed_checks.join(",")}]` : ""}` : ""}`).join(" ")}`);
}
process.exit(ok ? 0 : 1);
