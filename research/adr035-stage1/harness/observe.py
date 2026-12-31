"""Per-case execution: run-root build (manifest-v1.1 s3.2), invocation (s3.4),
classification with the SHIPPED coherence validator (s5.1), finding derivation and
attribution (s4.2), dispositions (s5.2, s5.3), canonical record (s7)."""
import copy
import json
import os
import platform
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from common import canon, child_env, sha256_bytes, write_bytes

# The shipped coherence validator and its public helper. If the pinned package cannot
# be imported there is no fallback: a competing parser is never substituted.
from mneme.integrations.claude_code.hook import assess_verdict, matcher_incomplete_records

SCHEMA = "adr035-s1/observation/v1.1"
DEFAULT_TIMEOUT_S = 120
EXPECTED_INPUT = {"PRE": "input", "STOP": "input", "AUDIT": "source_file"}

# Execution-metadata positions inside the payload (manifest-v1.1 s7.3, bound at harness time,
# see OQ11-BINDING.md). Only these pointers may ever be substituted.
PAYLOAD_METADATA_POINTERS = ("/subject/source_path", "/subject/memory_path")


# ------------------------------------------------------------------ helpers
def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def path_variants(p):
    p = Path(p)
    vs = {str(p), p.as_posix()}
    try:
        r = p.resolve()
        vs.update({str(r), r.as_posix()})
    except OSError:
        pass
    vs.update({v.replace("\\", "\\\\") for v in list(vs) if "\\" in v})
    return vs


class Subst:
    """Harness-generated path substitution only (<RUN_ROOT>, <CARRIER>, <TMP>)."""

    def __init__(self, run_root=None, carrier=None, tmp=None):
        pairs = []
        for p, ph in ((run_root, "<RUN_ROOT>"), (carrier, "<CARRIER>"), (tmp, "<TMP>")):
            if p is not None:
                pairs += [(v, ph) for v in path_variants(p)]
        self.pairs = sorted(pairs, key=lambda t: -len(t[0]))

    def text(self, s):
        for v, ph in self.pairs:
            s = s.replace(v, ph)
        return s

    def data(self, b):
        for v, ph in self.pairs:
            b = b.replace(v.encode("utf-8"), ph.encode("utf-8"))
        return b


def _no_dups(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            raise ValueError("duplicate key")
        d[k] = v
    return d


def _bad_const(c):
    raise ValueError("non-finite constant")


def strict_json(text):
    """Exactly one JSON value; duplicate keys / NaN / trailing content are rejected."""
    return json.loads(text, object_pairs_hook=_no_dups, parse_constant=_bad_const)


def last_error_line(stderr_bytes):
    lines = [l.strip() for l in stderr_bytes.decode("utf-8", "replace").splitlines() if l.strip()]
    return lines[-1] if lines else None


REFUSAL_MARKERS = ("usage:", ": error:", "ERROR:")


def looks_like_cli_refusal(returncode, stdout, stderr):
    """CLI refused its own arguments: exit 2, nothing on stdout, argparse/CLI error on stderr."""
    if returncode != 2 or stdout.strip():
        return False
    text = stderr.decode("utf-8", "replace")
    return any(m in text for m in REFUSAL_MARKERS)


# ------------------------------------------------------------------ invocation
def build_argv(mneme, surface, rel, memory, carrier_or_source):
    q = "edit to " + rel
    if surface == "AUDIT":
        return [mneme, "check", "--memory", memory, "--source-file", carrier_or_source, "--query", q,
                "--top", "3", "--mode", "strict", "--json"]
    return [mneme, "check", "--memory", memory, "--input", carrier_or_source, "--query", q,
            "--target-path", rel, "--top", "3", "--mode", "strict", "--json"]


def _kill_tree(p):
    """Terminate the launched process and every descendant."""
    try:
        if os.name == "nt":
            root = os.environ.get("SYSTEMROOT") or os.environ.get("WINDIR") or "C:\\Windows"
            subprocess.run([str(Path(root) / "System32" / "taskkill.exe"), "/T", "/F", "/PID", str(p.pid)],
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=30)
        else:
            import signal
            os.killpg(p.pid, signal.SIGKILL)
    except Exception:
        pass
    try:
        p.kill()
    except Exception:
        pass


def _b(x):
    return x if isinstance(x, bytes) else (x.encode("utf-8") if isinstance(x, str) else b"")


def current_user():
    try:
        if os.name == "nt":
            return os.getlogin()
        import pwd
        return pwd.getpwuid(os.getuid()).pw_name
    except Exception:
        return "unknown"


def real_invoke(argv, cwd, timeout):
    t0 = time.monotonic()
    started = now_iso()
    res = {"returncode": None, "stdout": b"", "stderr": b"", "timed_out": False,
           "spawn_error": None, "started_at": started, "duration_ms": None}
    kw = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    try:
        p = subprocess.Popen(argv, cwd=str(cwd), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, env=child_env(), **kw)
    except OSError as exc:
        res["spawn_error"] = "%s: %s" % (exc.__class__.__name__, exc)
        return res
    try:
        out, err = p.communicate(timeout=timeout)
        res["returncode"] = p.returncode
    except subprocess.TimeoutExpired as te:
        res["timed_out"] = True
        out, err = _b(te.stdout), _b(te.stderr)            # partial output captured so far
        _kill_tree(p)
        try:
            out2, err2 = p.communicate(timeout=10)
            out, err = _b(out2) or out, _b(err2) or err
        except Exception as exc:
            if isinstance(exc, subprocess.TimeoutExpired):
                out, err = _b(exc.stdout) or out, _b(exc.stderr) or err
    res["stdout"], res["stderr"] = _b(out), _b(err)
    res["duration_ms"] = int((time.monotonic() - t0) * 1000)
    return res


# ------------------------------------------------------------------ findings
def _s(v):
    """Derived-field coercion: strings and null pass through; any other JSON value is a
    malformed identity and is carried as the empty string (never a valid identity)."""
    return v if (v is None or isinstance(v, str)) else ""


KIND_BY_PAYLOAD = {"typed_rule": "TYPED", "constraint": "LEGACY_CONSTRAINT",
                   "anti_pattern": "LEGACY_ANTI_PATTERN"}


def derive_finding(index, v):
    """Binding of mneme.check/v1 `violations[i]` to the derived finding fields (OQ11-BINDING.md)."""
    kind = KIND_BY_PAYLOAD.get(v.get("kind"), "UNDETERMINED")
    legacy = kind in ("LEGACY_CONSTRAINT", "LEGACY_ANTI_PATTERN", "UNDETERMINED")
    numeric = v.get("numeric")
    ms = numeric.get("matcher_status") if isinstance(numeric, dict) else None
    return {
        "index": index,
        "payload_pointer": "/violations/%d" % index,
        "finding_kind": kind,
        "decision_id": _s(v.get("decision_id")),
        "typed_rule_identity": _s(v.get("rule_id")),
        "rule_type": _s(v.get("rule_type")),
        "legacy_field": None,
        "rule_string": _s(v.get("rule")) if legacy else None,
        "trigger": _s(v.get("trigger")),
        "severity": v.get("severity") if v.get("severity") in ("WARN", "FAIL") else None,
        "matcher_status": ms if isinstance(ms, str) else None,
        "attribution": None,
        "attribution_reason": None,
    }


def attribute_findings(validator, findings, rule):
    key = dict(rule["attribution"])
    key["rule_type"] = rule["rule_type"]
    res = validator.attribute([{"finding": {k: f[k] for k in (
        "finding_kind", "decision_id", "typed_rule_identity", "rule_type", "legacy_field", "rule_string")},
        "key": key} for f in findings])
    for f, (a, r) in zip(findings, res):
        f["attribution"], f["attribution_reason"] = a, r
    return findings


def attribution_status(rec):
    """Case-level status, manifest-v1.1 s4.3."""
    if rec["observation_class"] not in ("TRUSTED_COMPLETE", "INCOMPLETE"):
        return "NOT_APPLICABLE"
    fs = rec["findings"]
    if not fs:
        return "NO_FINDINGS"
    return "ATTRIBUTED" if all(f["attribution"] == "ATTRIBUTED" for f in fs) else "INDETERMINATE"


# ------------------------------------------------------------------ dispositions
def dispositions(obs_class, findings, l2):
    """Rows R1-R7 (s5.2) and allowance status (s5.3). Attribution happens BEFORE any
    simulated outcome: `findings` already carry their attribution."""
    if obs_class == "NOT_RUN":
        return ({"disposition": "NOT_RUN", "credited": False, "incomplete_visible": False,
                 "allowance": "NOT_ESTABLISHED"},
                {"outcome": "NOT_SIMULATED_NOT_RUN", "credited": False, "allowance": "NOT_ESTABLISHED"})
    if obs_class == "UNTRUSTED":
        return ({"disposition": "OPERATIONAL", "credited": False, "incomplete_visible": False,
                 "allowance": "NOT_ESTABLISHED"},
                {"outcome": "NOT_SIMULATED_OPERATIONAL", "credited": False, "allowance": "NOT_ESTABLISHED"})
    incomplete = obs_class == "INCOMPLETE"
    if findings and any(f["attribution"] != "ATTRIBUTED" for f in findings):          # R7
        recognised = any(f["severity"] in ("WARN", "FAIL") for f in findings)
        return ({"disposition": "IMPLIED_DENY_UNATTRIBUTED" if recognised else "INDETERMINATE",
                 "credited": False, "incomplete_visible": incomplete, "allowance": "NOT_ESTABLISHED"},
                {"outcome": "INDETERMINATE", "credited": False, "allowance": "NOT_ESTABLISHED"})
    if findings:                                                                      # R1 / R3
        sim = ({"outcome": "HYPOTHETICAL_DENY", "credited": True, "allowance": "NO_ALLOWANCE"}
               if l2 == "BLOCK_AUTHORIZED" else
               {"outcome": "HYPOTHETICAL_ALLOW_ADVISORY", "credited": False, "allowance": "NO_ALLOWANCE"})
        return ({"disposition": "IMPLIED_DENY", "credited": True, "incomplete_visible": incomplete,
                 "allowance": "NO_ALLOWANCE"}, sim)
    if incomplete:                                                                    # R4
        return ({"disposition": "UNEVALUATED_OPEN", "credited": False, "incomplete_visible": True,
                 "allowance": "DERIVED_ALLOWANCE"},
                {"outcome": "HYPOTHETICAL_UNEVALUATED", "credited": False, "allowance": "DERIVED_ALLOWANCE"})
    return ({"disposition": "IMPLIED_ALLOW", "credited": False, "incomplete_visible": False,    # R2
             "allowance": "DERIVED_ALLOWANCE"},
            {"outcome": "HYPOTHETICAL_ALLOW_NO_FINDING", "credited": False, "allowance": "DERIVED_ALLOWANCE"})


# ------------------------------------------------------------------ canonical record
def _empty_canonical(case, argv, run_status, exit_code, cause, diagnostics, obs_class):
    obs, sim = dispositions(obs_class, [], None)
    return {
        "case_id": case["case_id"], "rule_id": case["rule_id"], "stratum": case["stratum"],
        "surface": case["surface"], "argv": argv, "run_status": run_status, "exit_code": exit_code,
        "payload_canonical": None, "substitutions_applied": [], "stdout_canonical_sha256": None,
        "observation_class": obs_class,
        "coherence": {"validator": "assess_verdict (pinned, shipped)", "accepted": None, "reason": None},
        "evaluation": {"verdict": None, "evaluation_complete": None, "incomplete_records": []},
        "findings": [], "operational_cause": cause, "diagnostics": diagnostics,
        "stderr_canonical_sha256": None, "observed": obs, "simulated": sim,
    }


def _raw_blank(argv, cwd):
    return {"argv": argv, "cwd": str(cwd), "started_at": now_iso(), "duration_ms": None,
            "host": platform.node(), "user": current_user(), "stdout_sha256": None, "stderr_sha256": None,
            "stdout_path": None, "stderr_path": None}


def classify_result(case, rule, l2, res, subst, validator, canon_argv):
    """Turn one completed/timed-out/failed-to-spawn invocation result into a canonical record."""
    surface = case["surface"]
    if res.get("spawn_error"):
        return _empty_canonical(case, canon_argv, "NOT_RUN", None, "SPAWN_ERROR",
                                [{"source": "harness", "text": subst.text(res["spawn_error"])}], "NOT_RUN")
    if res["timed_out"]:
        c = _empty_canonical(case, canon_argv, "TIMEOUT", None, "TIMEOUT",
                             [{"source": "harness", "text": "process tree killed at the frozen timeout"}], "NOT_RUN")
        c["stderr_canonical_sha256"] = sha256_bytes(subst.data(res["stderr"]))
        return c
    rc, out, err = res["returncode"], res["stdout"], res["stderr"]
    c = _empty_canonical(case, canon_argv, "COMPLETED", rc, None, [], "UNTRUSTED")
    c["stderr_canonical_sha256"] = sha256_bytes(subst.data(err))
    text, payload, parsed = None, None, False
    try:
        text = out.decode("utf-8")
        payload = strict_json(text)
        parsed = True
    except (UnicodeDecodeError, ValueError):
        parsed = False
    diags = c["diagnostics"]

    def untrusted(cause, harness_msg=None):
        c["observation_class"] = "UNTRUSTED"
        c["operational_cause"] = cause
        line = last_error_line(err)
        if line:
            diags.append({"source": "stderr", "text": subst.text(line)})
        if harness_msg:
            diags.append({"source": "harness", "text": subst.text(harness_msg)})
        c["observed"], c["simulated"] = dispositions("UNTRUSTED", [], None)

    if not parsed:
        c["stdout_canonical_sha256"] = sha256_bytes(subst.data(out))
        if not out.strip():
            cause = "CLI_ARGUMENT_REFUSAL" if looks_like_cli_refusal(rc, out, err) else "EMPTY_STDOUT"
        else:
            cause = "NON_JSON_STDOUT"
        untrusted(cause)
        return c
    # payload: complete parsed value, only metadata pointers substituted
    pc = copy.deepcopy(payload)
    if pc is None:                       # JSON null: payload_canonical is null, so the stdout digest is required
        c["stdout_canonical_sha256"] = sha256_bytes(subst.data(out))
    for ptr in PAYLOAD_METADATA_POINTERS:
        parts = ptr.strip("/").split("/")
        node = pc
        for k in parts[:-1]:
            node = node.get(k) if isinstance(node, dict) else None
        if isinstance(node, dict) and isinstance(node.get(parts[-1]), str):
            new = subst.text(node[parts[-1]])
            if new != node[parts[-1]]:
                node[parts[-1]] = new.replace("\\", "/")   # substituted metadata value only (Windows separators)
                c["substitutions_applied"].append({"pointer": ptr, "kind": "RUN_ROOT"})
    c["payload_canonical"] = pc
    # shipped coherence validator (ADR-033 s2); never a competing parser
    try:
        a = assess_verdict(text, rc, "strict", expected_input=EXPECTED_INPUT[surface])
        accepted, problem = a.payload is not None, (a.problem or None)
    except Exception as exc:                                    # defensive: shipped code raised
        accepted, problem = False, "assess_verdict raised %s" % exc.__class__.__name__
    c["coherence"] = {"validator": "assess_verdict (pinned, shipped)", "accepted": accepted, "reason": problem}
    if not accepted:
        # exit-code-only rejection: some exit status in the strict contract makes the SAME payload coherent
        exit_only = False
        for alt in (0, 1, 2):
            if alt == rc:
                continue
            try:
                if assess_verdict(text, alt, "strict", expected_input=EXPECTED_INPUT[surface]).payload is not None:
                    exit_only = True
                    break
            except Exception:
                pass
        untrusted("EXIT_CODE_OUTSIDE_CONTRACT" if exit_only else "INCOHERENT_PAYLOAD", problem)
        return c
    complete = payload.get("evaluation_complete", True)
    c["observation_class"] = "TRUSTED_COMPLETE" if complete else "INCOMPLETE"
    inc = []
    appl = payload.get("applicability") or []
    mi = matcher_incomplete_records(payload)
    for i, item in enumerate(appl):
        if item.get("outcome") == "UNKNOWN":
            inc.append({"pointer": "/applicability/%d" % i, "decision_id": item.get("decision_id"),
                        "rule_id": item.get("rule_id"), "rule_type": item.get("rule_type"),
                        "kind": "APPLICABILITY_UNKNOWN", "reason": item.get("reason")})
        elif any(item is m for m in mi):
            inc.append({"pointer": "/applicability/%d" % i, "decision_id": item.get("decision_id"),
                        "rule_id": item.get("rule_id"), "rule_type": item.get("rule_type"),
                        "kind": "MATCHER_" + str(item.get("matcher_status")), "reason": item.get("primary_reason")})
    c["evaluation"] = {"verdict": payload["verdict"], "evaluation_complete": complete, "incomplete_records": inc}
    fs = [derive_finding(i, v) for i, v in enumerate(payload.get("violations") or [])]
    c["findings"] = attribute_findings(validator, fs, rule)          # attribution BEFORE any L2 outcome
    c["observed"], c["simulated"] = dispositions(c["observation_class"], c["findings"], l2)
    return c


# ------------------------------------------------------------------ run root and case execution
class RunContext:
    def __init__(self, validator, mneme, archive, memories_parent, mapping, l2, work, raw_dir,
                 execution_id, timeout=DEFAULT_TIMEOUT_S, invoker=None):
        self.validator, self.mneme = validator, str(mneme)
        self.archive, self.memories_parent = Path(archive), Path(memories_parent)
        self.rules = {r["rule_id"]: r for r in mapping["rules"]}
        self.l2 = l2                      # rule_id -> BLOCK_AUTHORIZED / ADVISORY_ONLY
        self.work, self.raw_dir = Path(work), Path(raw_dir)
        self.execution_id, self.timeout = execution_id, timeout
        self.invoker = invoker or real_invoke
        self.counter = 0


def _tree_hashes(root):
    out = {}
    for p in sorted(Path(root).rglob("*")):
        if p.is_symlink():
            out[p.relative_to(root).as_posix()] = "SYMLINK"
        elif p.is_file():
            out[p.relative_to(root).as_posix()] = sha256_bytes(p.read_bytes())
    return out


def _not_run(case, canon_argv, raw_argv, cwd, cause, msg):
    c = _empty_canonical(case, canon_argv, "NOT_RUN", None, cause, [{"source": "harness", "text": msg}], "NOT_RUN")
    return c, _raw_blank(raw_argv, cwd)


def execute_case(ctx, case):
    """One case in one execution -> observation record (schema adr035-s1/observation/v1.1)."""
    rule = ctx.rules.get(case["rule_id"])
    rel, surface = case["target_path"], case["surface"]
    canon_argv = build_argv("mneme", surface, rel, "<RUN_ROOT>/project_memory.json",
                            "<RUN_ROOT>/" + rel if surface == "AUDIT" else "<CARRIER>")

    def finish(c, raw):
        return {"schema": SCHEMA, "execution_id": ctx.execution_id, "raw": raw, "canonical": c}

    if rule is None or case["memory_id"] != case["rule_id"]:
        return finish(*_not_run(case, canon_argv, [], "", "RUN_ROOT_BUILD_FAILED", "rule not in mapping"))
    policy = [f["path"] for f in rule["memory_dir_files"]]
    # 1. validate the path BEFORE touching the filesystem
    probs = ctx.validator.path_problems(rel, policy)
    if probs:
        return finish(*_not_run(case, canon_argv, [], "", "PATH_CONFINEMENT_FAILED", "; ".join(probs)))
    # 2. fresh run root
    ctx.counter += 1
    base = ctx.work / ("%s-%04d-%s" % (ctx.execution_id, ctx.counter, case["case_id"]))
    run_root, carrier_dir = base / "root", base / "carrier"
    carrier = carrier_dir / "input"
    subst = Subst(run_root, carrier, ctx.work)
    try:
        run_root.mkdir(parents=True)
        # 3. copy the frozen memory directory
        src = ctx.memories_parent / rule["memory_dir"]
        for p in sorted(src.rglob("*")):
            if p.is_symlink():
                continue                                   # caught by step 4 (file set / symlink check)
            if p.is_file():
                write_bytes(run_root / p.relative_to(src), p.read_bytes())
    except OSError as exc:
        return finish(*_not_run(case, canon_argv, [], str(run_root), "RUN_ROOT_BUILD_FAILED",
                                "%s while building the run root" % exc.__class__.__name__))
    # 4. memory-directory integrity
    expected = {f["path"]: f["sha256"] for f in rule["memory_dir_files"]}
    srcs = [p for p in src.rglob("*") if p.is_symlink()]
    if srcs or _tree_hashes(run_root) != expected:
        return finish(*_not_run(case, canon_argv, [], str(run_root), "MEMORY_INTEGRITY_FAILED",
                                "memory directory differs from the mapping"))
    # 5. input artifact integrity
    art = ctx.archive / case["input_artifact"]
    if not art.is_file():
        return finish(*_not_run(case, canon_argv, [], str(run_root), "ARTIFACT_MISSING", "input artifact missing"))
    data = art.read_bytes()
    if sha256_bytes(data) != case["input_sha256"]:
        return finish(*_not_run(case, canon_argv, [], str(run_root), "ARTIFACT_HASH_MISMATCH",
                                "input artifact hash mismatch"))
    # 6. place the input
    try:
        if surface == "AUDIT":
            target = run_root.joinpath(*rel.split("/"))
            rr = run_root.resolve()
            tr = Path(os.path.abspath(str(target)))
            if rr not in tr.parents or rel in expected or target.is_symlink():
                raise ValueError("target escapes the run root or replaces a policy source")
            write_bytes(target, data)
            if rr not in target.resolve().parents:
                raise ValueError("resolved target escapes the run root")
            memory_arg, input_arg = str(run_root / "project_memory.json"), str(target)
        else:
            write_bytes(carrier, data)
            memory_arg, input_arg = str(run_root / "project_memory.json"), str(carrier)
    except (OSError, ValueError) as exc:
        return finish(*_not_run(case, canon_argv, [], str(run_root), "PATH_CONFINEMENT_FAILED", str(exc)))
    # 7. recheck immediately before invocation
    now = _tree_hashes(run_root)
    extra = {rel} if surface == "AUDIT" else set()
    if {k: v for k, v in now.items() if k not in extra} != expected or set(now) - set(expected) - extra:
        return finish(*_not_run(case, canon_argv, [], str(run_root), "MEMORY_INTEGRITY_FAILED",
                                "run root changed before invocation"))
    argv = build_argv(ctx.mneme, surface, rel, memory_arg, input_arg)
    res = ctx.invoker(argv, run_root, ctx.timeout)
    raw = _raw_blank(argv, run_root)
    raw["started_at"], raw["duration_ms"] = res.get("started_at", raw["started_at"]), res.get("duration_ms")
    if not res.get("spawn_error"):
        for stream, key in (("stdout", "stdout"), ("stderr", "stderr")):
            rel_raw = "%s/%s.%s" % (ctx.execution_id, case["case_id"], stream)
            write_bytes(ctx.raw_dir / rel_raw, res[key])
            raw[stream + "_sha256"] = sha256_bytes(res[key])
            raw[stream + "_path"] = "raw/" + rel_raw
    c = classify_result(case, rule, ctx.l2.get(case["rule_id"]), res, subst, ctx.validator, canon_argv)
    shutil.rmtree(base, ignore_errors=True)
    return finish(c, raw)
