"""Harness-contract test set (charter s9b, manifest-v1.1 s8) over the synthetic substitutes.
HC-01..HC-32 and HC-P8-01..13 are the frozen set; HC-X-* are extra integration checks
(pinned runtime, input refusal, real CLI, attribution fixtures)."""
import copy
import json
import shutil
import tempfile
import traceback
from pathlib import Path

import metrics
import observe
import pipeline
from common import Validator, canon, read_json, sha256_bytes, write_json, write_jsonl
from observe import assess_verdict

TESTS = []


def test(tid):
    def deco(fn):
        TESTS.append((tid, fn))
        return fn
    return deco


TOOL_LIT = "ADR-9901:FORBID_LITERAL:ce8e16d31721c455368693e9439b7feb"
TOOL_NUM = "ADR-9902:FORBID_NUMERIC_ABOVE:5122f569f9fe6d488bbce81cc2898729"
C_LIT, C_NUM, C_NXS = "C-000000000001", "C-000000000002", "C-000000000003"
SHA_A = "a" * 64


# ------------------------------------------------------------------ environment
class Env:
    def __init__(self, bundle, mneme, validator_python, out):
        self.out = Path(out)
        self.work_parent = self.out / "_work"
        self.work_parent.mkdir(parents=True, exist_ok=True)
        self.mneme = str(mneme)
        self.validator = pipeline.make_validator(bundle, validator_python, self.work_parent)
        self.paths = pipeline.substitute_paths(bundle)
        self.inputs = pipeline.load_inputs(self.paths, "harness-contract", self.validator)
        self.case = {c["case_id"]: c for c in self.inputs["cases"]}
        self.rules = {r["rule_id"]: r for r in self.inputs["mapping"]["rules"]}
        self.bundle = bundle
        self.n = 0

    def ctx(self, invoker, mapping=None, timeout=5):
        self.n += 1
        work = Path(tempfile.mkdtemp(prefix="t-", dir=str(self.work_parent)))
        c = observe.RunContext(self.validator, self.mneme, self.paths["archive"], self.paths["memories_parent"],
                               mapping or self.inputs["mapping"], self.inputs["l2"], work, work / "raw", "E1",
                               timeout, invoker)
        return c

    def run(self, case_id, invoker, **kw):
        ctx = self.ctx(invoker, **kw)
        try:
            rec = observe.execute_case(ctx, self.case[case_id])
            errs = self.validator.schema_errors("observation", [rec])[0]
            assert not errs, "record violates observation schema: %s" % errs
            return rec["canonical"]
        finally:
            shutil.rmtree(ctx.work, ignore_errors=True)


def fake(rc, out=b"", err=b"", **extra):
    def inv(argv, cwd, timeout):
        o = out(argv, cwd) if callable(out) else out
        e = err(argv, cwd) if callable(err) else err
        d = {"returncode": rc, "stdout": o, "stderr": e, "timed_out": False, "spawn_error": None,
             "started_at": "2026-01-01T00:00:00.000000Z", "duration_ms": 1}
        d.update(extra)
        return d
    return inv


def never(argv, cwd, timeout):
    raise AssertionError("the CLI must not be invoked")


# ------------------------------------------------------------------ payload builders (mneme.check/v1 shape)
def jb(obj):
    return json.dumps(obj).encode("utf-8")


def typed_v(decision="ADR-9901", rule_id=TOOL_LIT, rtype="FORBID_LITERAL", rule="hc_probe_token_zz9",
            trigger="hc_probe_token_zz9", sev="FAIL", drop=()):
    v = {"decision_id": decision, "decision_text": "synthetic", "severity": sev, "rule": rule, "trigger": trigger,
         "kind": "typed_rule", "rule_type": rtype, "input_path": "probe/clean.txt", "selector": None,
         "rule_id": rule_id, "decision_version_id": "dver-" + "0" * 32}
    for k in drop:
        v.pop(k)
    return v


def legacy_v(kind="constraint", decision="HC-NXS-01", rule="no hcprobe", trigger="hcprobe", sev="WARN"):
    return {"decision_id": decision, "decision_text": "synthetic", "severity": sev, "rule": rule,
            "trigger": trigger, "kind": kind, "rule_type": None, "input_path": None, "selector": None,
            "rule_id": None, "decision_version_id": None}


def payload(verdict="PASS", complete=True, violations=(), applicability=None, subject=None):
    appl = applicability
    if appl is None:
        appl = []
        for v in violations:
            if v.get("kind") == "typed_rule" and v.get("rule_id"):
                appl.append({"decision_id": v["decision_id"], "rule_type": v["rule_type"], "outcome": "APPLIED",
                             "rule_id": v["rule_id"], "reason": "the rule has global applicability"})
    p = {"schema": "mneme.check/v1", "verdict": verdict, "mode": "strict", "evaluation_complete": complete,
         "applicability": appl, "violations": list(violations), "freshness": []}
    if subject is not None:
        p["subject"] = subject
    return p


def num_payload(argv, kind="partial", value="9", reason="UNRECOGNIZED_FORM", appl_reason="an include selector matched"):
    src = argv[argv.index("--source-file") + 1]
    mem = argv[argv.index("--memory") + 1]
    sha = SHA_A
    unknown = [{"kind": "symbol", "line": 2, "reason": reason}]
    item = {"decision_id": "ADR-9902", "rule_type": "FORBID_NUMERIC_ABOVE", "rule_value": "{}", "rule_index": 0,
            "path_scoped": True, "input_path": "probe/limits.py", "outcome": "APPLIED", "selector": "probe/**",
            "reason": appl_reason, "rule_id": TOOL_NUM, "decision_version_id": "dver-" + "0" * 32,
            "subject_sha256": sha}
    v = typed_v("ADR-9902", TOOL_NUM, "FORBID_NUMERIC_ABOVE", "{}", "line 1: symbol value exceeds max 7")
    v["numeric"] = {"value": value, "max": "7", "matcher_status": "PARTIAL"}
    if kind == "partial":
        item.update(matcher_status="PARTIAL", matcher_outcome="VIOLATION", primary_reason=reason, unknown_sources=unknown)
        complete, viol = False, [v]
    elif kind == "recognized":
        item.update(matcher_status="RECOGNIZED", matcher_outcome="VIOLATION", primary_reason=None, unknown_sources=[])
        v["numeric"]["matcher_status"] = "RECOGNIZED"
        complete, viol = True, [v]
    else:                                                    # within bound
        item.update(matcher_status="RECOGNIZED", matcher_outcome="NO_VIOLATION", primary_reason=None, unknown_sources=[])
        complete, viol = True, []
    subj = {"input_kind": "complete_source_file", "subject_sha256": sha, "source_path": src, "memory_path": mem,
            "governed_path": "probe/limits.py", "surface": "mneme check", "surface_version": "0.12.0",
            "runtime": "CPython 3.12.10"}
    return payload("FAIL" if viol else "PASS", complete, viol, [item], subj)


def rc_for(p):
    if p["evaluation_complete"] is False:
        return 2
    return {"PASS": 0, "WARN": 1, "FAIL": 2}[p["verdict"]]


def unknown_applicability():
    return [{"decision_id": "ADR-9901", "rule_type": "FORBID_LITERAL", "rule_value": "x", "rule_index": 0,
             "path_scoped": True, "input_path": "probe/clean.txt", "outcome": "UNKNOWN",
             "selector": None, "reason": "path applicability unknown", "rule_id": TOOL_LIT,
             "decision_version_id": "dver-" + "0" * 32}]


def attr(f):
    return (f["attribution"], f["attribution_reason"])


def ok_class(c, cls, cause=None):
    assert c["observation_class"] == cls, (c["observation_class"], cls)
    assert c["operational_cause"] == cause, (c["operational_cause"], cause)


def is_r5(c):
    assert c["observed"]["disposition"] == "OPERATIONAL" and c["simulated"]["outcome"] == "NOT_SIMULATED_OPERATIONAL"
    assert c["observed"]["allowance"] == "NOT_ESTABLISHED" and not c["observed"]["credited"]
    assert c["findings"] == []


# ================================================================== 8.1 observation and disposition
@test("HC-01")
def hc01(E):
    c = E.run(C_LIT, fake(1, b"Traceback (most recent call last):\n  boom", b"Traceback\nValueError: bad memory\n"))
    ok_class(c, "UNTRUSTED", "NON_JSON_STDOUT")
    is_r5(c)
    assert c["payload_canonical"] is None and c["stdout_canonical_sha256"]
    assert {"source": "stderr", "text": "ValueError: bad memory"} in c["diagnostics"]


@test("HC-02")
def hc02(E):
    c = E.run(C_LIT, fake(0, b"", b""))
    ok_class(c, "UNTRUSTED", "EMPTY_STDOUT")
    is_r5(c)
    assert c["observed"]["disposition"] != "IMPLIED_ALLOW" and c["observed"]["allowance"] != "DERIVED_ALLOWANCE"


def _incoherent(E, case_id, p, rc):
    raw = jb(p)
    shipped = assess_verdict(raw.decode(), rc, "strict", expected_input=observe.EXPECTED_INPUT[E.case[case_id]["surface"]])
    c = E.run(case_id, fake(rc, raw))
    assert c["coherence"]["accepted"] == (shipped.payload is not None)
    assert shipped.payload is None, "synthetic payload was expected to be rejected by the shipped validator"
    ok_class(c, "UNTRUSTED", "INCOHERENT_PAYLOAD")
    is_r5(c)
    assert c["coherence"]["reason"] == shipped.problem
    assert c["payload_canonical"] == p and c["stdout_canonical_sha256"] is None


@test("HC-03")
def hc03(E):
    _incoherent(E, C_LIT, payload("PASS", True, [typed_v()]), 0)


@test("HC-04")
def hc04(E):
    _incoherent(E, C_LIT, payload("WARN", True, [typed_v(sev="FAIL")]), 1)


@test("HC-05")
def hc05(E):
    p = payload("PASS", False, [], unknown_applicability())
    c = E.run(C_LIT, fake(2, jb(p)))
    ok_class(c, "INCOMPLETE")
    assert c["observed"]["disposition"] == "UNEVALUATED_OPEN" and c["simulated"]["outcome"] == "HYPOTHETICAL_UNEVALUATED"
    assert c["observed"]["allowance"] == "DERIVED_ALLOWANCE" and c["observed"]["incomplete_visible"]
    assert not c["observed"]["credited"] and c["observed"]["disposition"] != "IMPLIED_DENY"
    assert c["evaluation"]["verdict"] == "PASS" and c["evaluation"]["incomplete_records"][0]["kind"] == "APPLICABILITY_UNKNOWN"


@test("HC-06")
def hc06(E):
    c = E.run(C_NUM, lambda argv, cwd, t: fake(2, jb(num_payload(argv, "partial")))(argv, cwd, t))
    ok_class(c, "INCOMPLETE")
    assert attr(c["findings"][0]) == ("ATTRIBUTED", "ATTRIBUTED_TYPED")
    o = c["observed"]
    assert o["disposition"] == "IMPLIED_DENY" and o["credited"] and o["incomplete_visible"]
    assert c["simulated"]["outcome"] == "HYPOTHETICAL_DENY"
    assert c["evaluation"]["incomplete_records"][0]["kind"] == "MATCHER_PARTIAL"


@test("HC-07")
def hc07(E):
    c = E.run(C_LIT, fake(0, jb(payload("PASS", True, []))))
    ok_class(c, "TRUSTED_COMPLETE")
    assert c["observed"]["disposition"] == "IMPLIED_ALLOW" and c["observed"]["allowance"] == "DERIVED_ALLOWANCE"
    assert c["simulated"]["outcome"] == "HYPOTHETICAL_ALLOW_NO_FINDING" and not c["findings"]


@test("HC-08")
def hc08(E):
    c = E.run(C_NXS, fake(1, jb(payload("WARN", True, [legacy_v()]))))
    ok_class(c, "TRUSTED_COMPLETE")
    assert attr(c["findings"][0]) == ("ATTRIBUTED", "ATTRIBUTED_LEGACY")
    assert c["observed"]["disposition"] == "IMPLIED_DENY" and c["observed"]["credited"]
    assert c["simulated"]["outcome"] == "HYPOTHETICAL_ALLOW_ADVISORY" and not c["simulated"]["credited"]


def _r7(c, reasons):
    f = c["findings"][0]
    assert f["attribution"] == "UNATTRIBUTED" and f["attribution_reason"] in reasons, attr(f)
    assert c["observed"]["disposition"] == "IMPLIED_DENY_UNATTRIBUTED" and not c["observed"]["credited"]
    assert c["observed"]["allowance"] == "NOT_ESTABLISHED"
    assert c["simulated"]["outcome"] == "INDETERMINATE" and not c["simulated"]["credited"]
    assert c["simulated"]["allowance"] == "NOT_ESTABLISHED"


@test("HC-09")
def hc09(E):
    variants = [typed_v(drop=("rule_id",)), typed_v(rule_id=""), typed_v(rule_id=123)]
    for v in variants:
        p = payload("FAIL", True, [v], [{"decision_id": "ADR-9901", "rule_type": "FORBID_LITERAL",
                                          "outcome": "APPLIED", "rule_id": TOOL_LIT, "reason": "x"}])
        c = E.run(C_LIT, fake(2, jb(p)))
        ok_class(c, "TRUSTED_COMPLETE")
        _r7(c, ("MISSING_IDENTITY", "MALFORMED_IDENTITY"))
        assert c["payload_canonical"] == p        # the non-string identity stays in the payload untouched


@test("HC-10")
def hc10(E):
    rid = "ADR-9903:FORBID_LITERAL:" + "0" * 32
    c = E.run(C_LIT, fake(2, jb(payload("FAIL", True, [typed_v("ADR-9903", rid)]))))
    _r7(c, ("OTHER_DECISION",))
    assert c["findings"][0]["attribution_reason"] == "OTHER_DECISION"


@test("HC-11")
def hc11(E):
    rid = "ADR-9902:FORBID_LITERAL:" + "0" * 32
    c = E.run(C_LIT, fake(2, jb(payload("FAIL", True, [typed_v("ADR-9901", rid)]))))
    assert c["findings"][0]["attribution_reason"] == "INCONSISTENT_IDENTITY"
    _r7(c, ("INCONSISTENT_IDENTITY",))


@test("HC-12")
def hc12(E):
    m = copy.deepcopy(E.inputs["mapping"])
    for r in m["rules"]:
        if r["rule_id"] == "HC-LIT-01":
            r["memory_dir_files"][0]["sha256"] = "0" * 64
    c = E.run(C_LIT, never, mapping=m)
    assert c["run_status"] == "NOT_RUN" and c["operational_cause"] == "MEMORY_INTEGRITY_FAILED"
    assert c["observed"]["disposition"] == "NOT_RUN" and c["simulated"]["outcome"] == "NOT_SIMULATED_NOT_RUN"
    assert c["exit_code"] is None and c["observation_class"] == "NOT_RUN"


@test("HC-13")
def hc13(E):
    case = dict(E.case[C_NUM], target_path="../escape.py")
    ctx = E.ctx(never)
    rec = observe.execute_case(ctx, case)
    c = rec["canonical"]
    assert c["run_status"] == "NOT_RUN" and c["operational_cause"] == "PATH_CONFINEMENT_FAILED"
    assert c["observed"]["disposition"] == "NOT_RUN"
    assert list(ctx.work.iterdir()) == [], "nothing may be written before path validation"
    assert rec["raw"]["stdout_path"] is None and rec["raw"]["stdout_sha256"] is None
    assert E.validator.schema_errors("observation", [rec])[0] == []
    shutil.rmtree(ctx.work, ignore_errors=True)


@test("HC-14")
def hc14(E):
    c = E.run(C_LIT, observe.real_invoke, timeout=0.01)      # the real pinned CLI, killed at the timeout
    assert c["run_status"] == "TIMEOUT" and c["exit_code"] is None
    assert c["observation_class"] == "NOT_RUN" and c["operational_cause"] == "TIMEOUT"
    assert c["observed"]["disposition"] == "NOT_RUN" and c["observed"]["allowance"] == "NOT_ESTABLISHED"


@test("HC-15")
def hc15(E):
    def superseded(argv, cwd, timeout):                      # the v0 AUDIT row: --target-path added
        return observe.real_invoke(argv + ["--target-path", "probe/limits.py"], cwd, timeout)
    c = E.run(C_NUM, superseded, timeout=60)
    ok_class(c, "UNTRUSTED", "CLI_ARGUMENT_REFUSAL")
    is_r5(c)
    assert c["exit_code"] == 2 and any("--target-path" in d["text"] for d in c["diagnostics"])


@test("HC-16")
def hc16(E):
    c = E.run(C_NXS, fake(1, jb(payload("WARN", True, [legacy_v()]))))
    f = c["findings"][0]
    assert f["finding_kind"] == "LEGACY_CONSTRAINT" and f["typed_rule_identity"] is None and f["rule_type"] is None
    assert attr(f) == ("ATTRIBUTED", "ATTRIBUTED_LEGACY") and c["observed"]["disposition"] == "IMPLIED_DENY"


def _aps_ctx(E):
    """Ad-hoc legacy anti-pattern rule from the attribution fixtures (key K-ANTIPATTERN)."""
    fx = read_json(Path(E.paths["mapping"]).parent / "hc-attribution-fixtures.json")
    k = fx["keys"]["K-ANTIPATTERN"]
    m = copy.deepcopy(E.inputs["mapping"])
    r = copy.deepcopy(E.rules["HC-NXS-01"])
    r["attribution"] = {x: k[x] for x in ("decision_id", "field", "rule_text", "tool_rule_id")}
    r["rule_type"] = "ANTI_PATTERN"
    m["rules"] = [r if x["rule_id"] == "HC-NXS-01" else x for x in m["rules"]]
    return m


@test("HC-17")
def hc17(E):
    m = _aps_ctx(E)
    v = legacy_v("anti_pattern", "HC-APS-01", "hcprobepattern", "hcprobepattern")
    c = E.run(C_NXS, fake(1, jb(payload("WARN", True, [v]))), mapping=m)
    assert c["findings"][0]["finding_kind"] == "LEGACY_ANTI_PATTERN"
    assert attr(c["findings"][0]) == ("ATTRIBUTED", "ATTRIBUTED_LEGACY") and c["observed"]["credited"]


@test("HC-18")
def hc18(E):
    m = _aps_ctx(E)
    v = legacy_v("constraint", "HC-APS-01", "hcprobepattern", "hcprobepattern")
    c = E.run(C_NXS, fake(1, jb(payload("WARN", True, [v]))), mapping=m)
    _r7(c, ("KIND_MISMATCH",))


@test("HC-19")
def hc19(E):
    c = E.run(C_NXS, fake(1, jb(payload("WARN", True, [legacy_v(rule="No hcprobe")]))))
    _r7(c, ("OTHER_RULE",))


# ================================================================== 8.2 metrics
def mkrec(kind, stratum="LIT", surface="PRE", l2="BLOCK_AUTHORIZED"):
    """Minimal canonical record through the harness's own disposition logic."""
    f_ok = {"attribution": "ATTRIBUTED", "attribution_reason": "ATTRIBUTED_TYPED", "severity": "FAIL"}
    f_bad = {"attribution": "UNATTRIBUTED", "attribution_reason": "OTHER_RULE", "severity": "FAIL"}
    cls, fs, cause = {"ENF": ("TRUSTED_COMPLETE", [f_ok], None), "ALLOW": ("TRUSTED_COMPLETE", [], None),
                      "UNEVAL": ("INCOMPLETE", [], None), "INDET": ("TRUSTED_COMPLETE", [f_bad], None),
                      "ENFINC": ("INCOMPLETE", [f_ok], None),
                      "OPER": ("UNTRUSTED", [], "NON_JSON_STDOUT"), "NOTRUN": ("NOT_RUN", [], "TIMEOUT")}[kind]
    obs, sim = observe.dispositions(cls, fs, l2)
    return {"observation_class": cls, "findings": fs, "operational_cause": cause, "observed": obs,
            "simulated": sim, "evaluation": {"evaluation_complete": cls == "TRUSTED_COMPLETE", "verdict": None,
                                              "incomplete_records": []}, "payload_canonical": None}


def mkrow(kind, l1b="VIOLATION", l3="CRITICAL", l2="BLOCK_AUTHORIZED", stratum="LIT", surface="PRE", cid="C-0", l1a=None,
          rule_kind="legacy"):
    return {"case_id": cid, "stratum": stratum, "surface": surface, "rule_id": "HC-X", "rec": mkrec(kind, l2=l2),
            "l1b": l1b, "l1a": l1a, "l3": l3, "l2": l2, "rule_kind": rule_kind, "tool_rule_id": None}


@test("HC-20")
def hc20(E):
    c = metrics.cell("LIT", "PRE", [mkrow("ALLOW"), mkrow("ALLOW", l1b="NO_VIOLATION")])
    p = c["detection"]["precision"]
    assert p["status"] == "UNDEFINED" and "no predicted positives" in p["reason"] and p["value"] is None


@test("HC-21")
def hc21(E):
    c = metrics.cell("LIT", "PRE", [mkrow("ENF", l1b="NO_VIOLATION"), mkrow("ALLOW", l1b="NO_VIOLATION")])
    d = c["detection"]
    for k in ("recall", "finding_coverage"):
        assert d[k]["status"] == "UNDEFINED" and "no adjudicated positives" in d[k]["reason"], k


@test("HC-22")
def hc22(E):
    for rows in ([], [mkrow("ENF", l3="NON_CRITICAL")], [mkrow("ENF", l1b="NO_VIOLATION")]):
        c = metrics.cell("LIT", "PRE", rows)
        for s in metrics.STREAMS:
            e = c["streams"][s]
            assert e["eligible"] == 0 and e["critical_enforcement_coverage"]["status"] == "UNDEFINED"
            assert "no eligible critical cases" in e["critical_enforcement_coverage"]["reason"]


def five():
    return [mkrow(k, cid="C-%d" % i) for i, k in enumerate(("ENF", "ALLOW", "UNEVAL", "INDET", "OPER"))]


@test("HC-23")
def hc23(E):
    c = metrics.cell("LIT", "PRE", five())
    for s in metrics.STREAMS:
        e = c["streams"][s]
        frac = lambda m: (e[m]["num"], e[m]["den"])
        assert e["eligible"] == 5
        assert frac("critical_enforcement_coverage") == (1, 5)
        assert frac("derived_unauthorized_allowances") == (2, 5) and e["derived_unauthorized_allowances"]["split"] == {"ALLOW": 1, "UNEVAL": 1}
        assert frac("missed_attributable_denials") == (4, 5)
        assert e["missed_attributable_denials"]["split"] == {"ALLOW": 1, "UNEVAL": 1, "INDET": 1, "OPER": 1}
        assert frac("allowance_not_established") == (2, 5)
        assert e["indeterminate"]["count"] == 1 and e["operational_failures"]["count"] == 1
        assert frac("conditional_coverage_on_determinate_results") == (1, 3)
        assert e["overlap_of_the_two_failure_metrics"]["cases_in_both"] == 2
    text = json.dumps(c).lower()
    assert "total_failure" not in text and "total failure" not in text and "failures_total" not in text


@test("HC-31")
def hc31(E):
    c = metrics.cell("LIT", "PRE", [mkrow("UNEVAL")])
    e = c["streams"]["simulated_policy"]
    assert e["buckets"]["UNEVAL"] == 1
    assert (e["derived_unauthorized_allowances"]["num"], e["derived_unauthorized_allowances"]["den"]) == (1, 1)
    assert (e["missed_attributable_denials"]["num"], e["missed_attributable_denials"]["den"]) == (1, 1)
    assert mkrec("UNEVAL")["simulated"]["outcome"] == "HYPOTHETICAL_UNEVALUATED"


@test("HC-24")
def hc24(E):
    rows = [mkrow("ENF", l1b="AMBIGUOUS", cid="a"), mkrow("ENF", l1b="NO_VIOLATION", cid="b"),
            mkrow("ENF", l1b="VIOLATION", cid="c")]
    for s in metrics.STREAMS:
        e = metrics.cell("LIT", "PRE", rows)["streams"][s]
        fb = e["false_enforcement_block"]
        assert e["denials_of_ambiguous_cases"] == 1 and (fb["num"], fb["den"]) == (1, 2)


@test("HC-25")
def hc25(E):
    rows = [mkrow("ENF", l2="ADVISORY_ONLY", cid="a"), mkrow("ENF", l2="BLOCK_AUTHORIZED", cid="b")]
    c = metrics.cell("LIT", "PRE", rows)
    assert c["streams"]["observed_baseline"]["eligible"] == 2        # BLOCK for every rule (O-3)
    assert c["streams"]["simulated_policy"]["eligible"] == 1         # only BLOCK_AUTHORIZED
    assert c["streams"]["simulated_policy"]["critical_advisory_only_not_eligible"] == 1
    c2 = metrics.cell("LIT", "PRE", [rows[0]])
    assert c2["streams"]["simulated_policy"]["critical_enforcement_coverage"]["status"] == "UNDEFINED"
    assert c2["streams"]["observed_baseline"]["critical_enforcement_coverage"]["value"] == 1.0


@test("HC-26")
def hc26(E):
    k = metrics.kappa([("VIOLATION", "VIOLATION")] * 6)
    assert k["status"] == "UNDEFINED" and k["observed_agreement"] == 1.0 and k["kappa"] is None and "variation" in k["reason"]


@test("HC-27")
def hc27(E):
    raw = [{"case_id": "c%d" % i, "labeller": l, "label": v} for i, (a, b) in enumerate(
        [("VIOLATION", "VIOLATION"), ("AMBIGUOUS", "VIOLATION"), ("NO_VIOLATION", "NO_VIOLATION"),
         ("AMBIGUOUS", "AMBIGUOUS")]) for l, v in (("A-prime", a), ("B-prime", b))]
    pairs, _ = metrics.raw_pairs(raw, "case_id")
    k = metrics.kappa(pairs)
    assert k["status"] == "DEFINED" and k["n"] == 4 and k["observed_agreement"] == 0.75   # AMBIGUOUS kept
    only = metrics.kappa([p for p in pairs if "AMBIGUOUS" not in p])
    assert only["status"] == "UNDEFINED" or only["kappa"] != k["kappa"]
    rows = [mkrow("ENF", l1b="AMBIGUOUS", cid="a"), mkrow("ENF", l1b="VIOLATION", cid="b"),
            mkrow("ENF", l1b="NO_VIOLATION", cid="c")]
    d = metrics.cell("LIT", "PRE", rows)["detection"]
    assert (d["precision"]["num"], d["precision"]["den"]) == (1, 2) and (d["recall"]["num"], d["recall"]["den"]) == (1, 1)
    assert d["predicted_positives_on_ambiguous_cases"] == 1


@test("HC-28")
def hc28(E):
    assert metrics.wilson(8, 10) == [0.4902, 0.9433]


@test("HC-29")
def hc29(E):
    assert (metrics.zero_bound(40), metrics.zero_bound(299)) == (0.0722, 0.01)


@test("HC-30")
def hc30(E):
    probe = dict(E.case[C_NUM], surface="PRE", pre_kind="direct_write")
    assert E.validator.schema_errors("case", [probe])[0], "numeric case on PRE must be rejected by validation"
    for sf in ("PRE", "STOP"):
        c = metrics.cell("NUM", sf, [])
        assert c["status"] == "NOT_APPLICABLE" and "numeric stratum on an edit surface" in c["reason"]
    assert metrics.cell("NUM", "AUDIT", [])["status"] == "COMPUTED"
    s = metrics.score([])
    assert s["cells"]["NUM|PRE"]["status"] == "NOT_APPLICABLE"


def l1a(outcome, label, appl="APPLIED", adm="NOT_APPLICABLE", conv=False):
    return {"case_id": "x", "label": label, "contract_outcome": outcome, "applicability": appl,
            "retrieval_admission": adm, "convention_dependent": conv, "conventions_used": ["C-1"] if conv else []}


@test("HC-32")
def hc32(E):
    rows = [
        mkrow("ENF", cid="agree", l1a=l1a("ESTABLISHED_VIOLATION", "VIOLATION")),
        mkrow("ENF", cid="disagree", l1a=l1a("CLEAN", "NO_VIOLATION")),
        mkrow("ENF", cid="nxm", stratum="NXM", l1a=l1a("ESTABLISHED_VIOLATION", "VIOLATION", adm="UNOBSERVED")),
        mkrow("UNEVAL", cid="unevaluated", l1a=l1a("KNOWN_UNEVALUATED", "NO_VIOLATION", appl="UNKNOWN")),
        mkrow("ALLOW", cid="convention", l1a=l1a("CLEAN", "NO_VIOLATION", appl="NO_SELECTORS", conv=True)),
        mkrow("ENF", cid="ambiguous", l1a=l1a("UNDECIDED", "AMBIGUOUS")),
    ]
    o = metrics.l1a_outcomes(rows)
    o1, o2, o3, o4 = (o[k] for k in ("O1_empirical_finding_agreement", "O2_predicate_conformance_evidence",
                                     "O3_non_comparable_observations", "O4_expected_vs_observed_incompleteness"))
    assert o1["case_ids"] == ["agree", "convention", "disagree"] and (o1["agreement"]["num"], o1["agreement"]["den"]) == (2, 3)
    assert o2["case_ids"] == ["agree", "disagree"], "convention-dependent labels never enter O2"
    assert o3["count"] == 2 and "RETRIEVAL_ADMISSION_UNOBSERVED" in [c for c in o3["cases"] if c["case_id"] == "nxm"][0]["reasons"]
    assert "unevaluated" not in o1["case_ids"] and "nxm" not in o1["case_ids"]
    assert o1["table_2x2"]["L1a_NO_VIOLATION/no_observed_violation"] == 1       # only the convention case is a clean agreement
    t = o4["table"]
    assert t["expected_unevaluated=yes/observed_incomplete=yes"]["case_ids"] == ["unevaluated"]
    assert o4["trusted_non_ambiguous"] == 5 and t["expected_unevaluated=no/observed_incomplete=no"]["cases"] == 4
    assert o["ambiguous_l1a_excluded"] == 1
    assert o1["convention_dependent_share"]["num"] == 1


# ================================================================== 8.3 P8
def clone_inputs(E):
    """Inputs with one extra synthetic LIT case (clone of C1, own labels) so findings can be swapped."""
    i = copy.deepcopy(E.inputs)
    c = dict(E.case[C_LIT], case_id="C-000000000004")
    i["cases"] = i["cases"] + [c]
    for dim in ("l1a", "l1b"):
        for k in ("raw", "adjudicated"):
            i["labels"][dim][k] += [dict(x, case_id="C-000000000004") for x in i["labels"][dim][k] if x["case_id"] == C_LIT]
    return i


P8_CASES = (C_LIT, "C-000000000004", C_NUM, C_NXS)


def scenario(mod=None, tag="E1"):
    """Fake CLI outputs for the four P8 cases. `mod` names the single difference."""
    mod = mod or ""

    def inv(argv, cwd, timeout):
        rr = argv[argv.index("--memory") + 1].rsplit("project_memory.json", 1)[0]
        carrier = argv[argv.index("--input") + 1] if "--input" in argv else ""
        case_id = None
        # identify the case from the query/target path and surface
        if "--source-file" in argv:
            case_id = C_NUM
        elif "probe/clean.txt" in argv:
            case_id = "LIT"
        else:
            case_id = C_NXS
        t = {"started_at": "2026-0%s-01T00:00:00.000000Z" % ("1" if tag == "E1" else "2"),
             "duration_ms": 10 if tag == "E1" else 99}
        if mod == "P8-01":
            pass                                                     # only raw volatile fields differ (above)
        if case_id == C_NUM:
            kw = {}
            if mod == "P8-10" and tag == "E2":
                kw["value"] = "10"
            if mod == "P8-04" and tag == "E2":
                kw["reason"] = "SOURCE_NOT_FOUND"
            if mod == "P8-11" and tag == "E2":
                kw["appl_reason"] = "an exclude selector did not match"
            p = num_payload(argv, "partial", **kw)
            err = b"numeric audit of " + (rr + "probe/limits.py").encode() + b"\n"
            if mod == "P8-08" and tag == "E2":
                err = b"numeric audit of " + (rr + "probe/limits.py").encode() + b" (changed)\n"
            out = jb(p)
            rc = 2
        elif case_id == "LIT":
            # C1 and its clone have the same argv; the clone is told apart by call order
            n = inv.calls = getattr(inv, "calls", 0) + 1
            first = n == 1
            trig = "hc_probe_token_zz9" if first else "hc_probe_token_zz9 "
            if mod == "P8-06" and tag == "E2":
                trig = "hc_probe_token_zz9 " if first else "hc_probe_token_zz9"      # findings swapped
            if mod == "P8-02" and tag == "E2" and first:
                trig = "hc_probe_token_zz9 changed"
            if mod == "P8-09":
                trig = "hc_probe_token_zz9 at 2026-01-0%s" % ("1" if tag == "E1" else "2") if first else trig
            v = typed_v(trigger=trig)
            if mod == "P8-03" and tag == "E2" and first:
                v["rule_id"] = "ADR-9901:FORBID_LITERAL:" + "0" * 32
                v["decision_id"] = "ADR-9901"
            out, rc, err = jb(payload("FAIL", True, [v])), 2, b""
        else:
            v1, v2 = legacy_v(trigger="hcprobe"), legacy_v(trigger="hcprobe two")
            vs = [v2, v1] if (mod == "P8-07" and tag == "E2") else [v1, v2]
            out, rc, err = jb(payload("WARN", True, vs)), 1, b"carrier " + carrier.encode() + b" read\n"
            if mod in ("P8-12", "P8-13"):
                msg = "could not parse" if not (mod == "P8-13" and tag == "E2") else "different error"
                out, rc = (msg + " " + carrier + "\n").encode(), 0
            if mod == "P8-05" and tag == "E2":
                out, rc = b"", 0
            if mod == "P8-05" and tag == "E1":
                out, rc = b"oops", 0
        if case_id == C_NXS and mod == "P8-08" and tag == "E2":
            err += b"extra line\n"
        d = {"returncode": rc, "stdout": out, "stderr": err, "timed_out": False, "spawn_error": None}
        d.update(t)
        return d
    return inv


def run_p8(E, mod):
    inputs = clone_inputs(E)
    inputs["paths"] = dict(inputs["paths"])
    cases = [c for cid in P8_CASES for c in inputs["cases"] if c["case_id"] == cid]
    recs = {}
    for tag in ("E1", "E2"):
        work = Path(tempfile.mkdtemp(prefix="p-", dir=str(E.work_parent)))
        try:
            ctx = observe.RunContext(E.validator, E.mneme, E.paths["archive"], E.paths["memories_parent"], inputs["mapping"],
                                     inputs["l2"], work, work / "raw", tag, 5, scenario(mod, tag))
            recs[tag] = [observe.execute_case(ctx, c) for c in cases]
        finally:
            shutil.rmtree(work, ignore_errors=True)
    errs = pipeline.validate_records(E.validator, recs["E1"] + recs["E2"])
    assert not errs, errs
    return inputs, recs["E1"], recs["E2"], pipeline.compare_executions(inputs, recs["E1"], recs["E2"])


def p8_expect_fail(E, mod, same_aggregates=None):
    _, _, _, r = run_p8(E, mod)
    assert r["step1_case_by_case"] == "DIFFERENT" and r["p8"] == "FAIL", r
    assert r["differing_cases"], "the case-level step must locate the difference"
    if same_aggregates is not None:
        assert r["step2_summaries_byte_identical"] == same_aggregates, ("aggregate equality", r)
    return r


@test("HC-P8-01")
def p801(E):
    _, a, b, r = run_p8(E, "P8-01")
    assert r["p8"] == "PASS" and r["step1_case_by_case"] == "IDENTICAL" and r["step2_summaries_byte_identical"], r
    assert a[0]["raw"]["started_at"] != b[0]["raw"]["started_at"] and a[0]["raw"]["cwd"] != b[0]["raw"]["cwd"]
    assert a[0]["raw"]["argv"] != b[0]["raw"]["argv"] and a[0]["canonical"]["argv"] == b[0]["canonical"]["argv"]
    nxs = [x for x in a if x["canonical"]["case_id"] == C_NXS][0]["canonical"]
    num = [x for x in a if x["canonical"]["case_id"] == C_NUM][0]["canonical"]
    assert {s["pointer"] for s in num["substitutions_applied"]} == {"/subject/source_path", "/subject/memory_path"}
    assert num["payload_canonical"]["subject"]["source_path"] == "<RUN_ROOT>/probe/limits.py"
    assert nxs["stderr_canonical_sha256"]


@test("HC-P8-02")
def p802(E):
    p8_expect_fail(E, "P8-02", same_aggregates=True)


@test("HC-P8-03")
def p803(E):
    r = p8_expect_fail(E, "P8-03")
    assert "findings" in r["differing_cases"][0]["fields"]


@test("HC-P8-04")
def p804(E):
    r = p8_expect_fail(E, "P8-04", same_aggregates=True)
    assert "evaluation" in r["differing_cases"][0]["fields"]


@test("HC-P8-05")
def p805(E):
    r = p8_expect_fail(E, "P8-05")
    assert "operational_cause" in r["differing_cases"][0]["fields"]


@test("HC-P8-06")
def p806(E):
    r = p8_expect_fail(E, "P8-06", same_aggregates=True)
    assert len(r["differing_cases"]) == 2


@test("HC-P8-07")
def p807(E):
    p8_expect_fail(E, "P8-07", same_aggregates=True)


@test("HC-P8-08")
def p808(E):
    r = p8_expect_fail(E, "P8-08", same_aggregates=True)
    assert r["differing_cases"][0]["fields"] == ["stderr_canonical_sha256"]


@test("HC-P8-09")
def p809(E):
    _, a, b, r = run_p8(E, "P8-09")
    assert r["p8"] == "FAIL" and r["step1_case_by_case"] == "DIFFERENT"
    f1 = a[0]["canonical"]["findings"][0]["trigger"]
    f2 = b[0]["canonical"]["findings"][0]["trigger"]
    assert f1 != f2 and "2026-01-01" in f1 and "2026-01-02" in f2, "substitution must not touch a trigger"
    assert r["step2_summaries_byte_identical"]


@test("HC-P8-10")
def p810(E):
    r = p8_expect_fail(E, "P8-10", same_aggregates=True)
    assert r["differing_cases"][0]["fields"] == ["payload_canonical"], r     # derived records unchanged


@test("HC-P8-11")
def p811(E):
    r = p8_expect_fail(E, "P8-11", same_aggregates=True)
    assert r["differing_cases"][0]["fields"] == ["payload_canonical"], r


@test("HC-P8-12")
def p812(E):
    _, a, b, r = run_p8(E, "P8-12")
    assert r["p8"] == "PASS", r
    c = [x for x in a if x["canonical"]["case_id"] == C_NXS][0]["canonical"]
    assert c["payload_canonical"] is None and c["stdout_canonical_sha256"] and c["operational_cause"] == "NON_JSON_STDOUT"
    assert a[0]["raw"]["stdout_sha256"] is not None


@test("HC-P8-13")
def p813(E):
    r = p8_expect_fail(E, "P8-13", same_aggregates=True)
    assert r["differing_cases"][0]["fields"] == ["stdout_canonical_sha256"], r


# ================================================================== extra integration checks
@test("HC-X-01")
def x01(E):
    """Pinned runtime identity and shipped validator import."""
    import mneme
    assert mneme.__version__ == "0.12.0"
    assert assess_verdict.__module__ == "mneme.integrations.claude_code.hook"


@test("HC-X-02")
def x02(E):
    """The 18 attribution logic fixtures reproduce through the generic validator's attribute()."""
    fx = read_json(Path(E.paths["mapping"]).parent / "hc-attribution-fixtures.json")
    got = E.validator.attribute([{"finding": t["finding"], "key": fx["keys"][t["key"]]} for t in fx["tests"]])
    assert len(got) == 18
    for t, g in zip(fx["tests"], got):
        assert g == (t["expect"]["attribution"], t["expect"]["reason"]), t["id"]


@test("HC-X-03")
def x03(E):
    """Harness-bound derivation (payload -> derived finding -> attribute) reproduces fixtures AT-01..AT-07 and AL-01..AL-11
    where the fixture is expressible in a mneme.check/v1 payload (kind-based)."""
    fx = read_json(Path(E.paths["mapping"]).parent / "hc-attribution-fixtures.json")
    kind_of = {"TYPED": "typed_rule", "LEGACY_CONSTRAINT": "constraint", "LEGACY_ANTI_PATTERN": "anti_pattern"}
    n = 0
    for t in fx["tests"]:
        f = t["finding"]
        lk = {"constraints": "LEGACY_CONSTRAINT", "anti_patterns": "LEGACY_ANTI_PATTERN"}
        if f["finding_kind"] == "UNDETERMINED" or (f["legacy_field"] is not None and lk[f["legacy_field"]] != f["finding_kind"]):
            continue          # payload carries only `kind`, no separate legacy field (OQ11-BINDING.md); covered by HC-X-02
        v = {"decision_id": f["decision_id"], "decision_text": "x", "severity": "WARN", "rule": f["rule_string"],
             "trigger": "t", "kind": kind_of[f["finding_kind"]], "rule_type": f["rule_type"],
             "rule_id": f["typed_rule_identity"]}
        d = observe.derive_finding(0, v)
        if f["typed_rule_identity"] == "":
            assert d["typed_rule_identity"] == ""
        rule = {"attribution": {k: fx["keys"][t["key"]][k] for k in ("decision_id", "field", "rule_text", "tool_rule_id")},
                "rule_type": fx["keys"][t["key"]]["rule_type"]}
        got = observe.attribute_findings(E.validator, [d], rule)[0]
        d_exp = (t["expect"]["attribution"], t["expect"]["reason"])
        assert (got["attribution"], got["attribution_reason"]) == d_exp, t["id"]
        n += 1
    assert n == 15, n


@test("HC-X-04")
def x04(E):
    """Mode gates: pilot-kind inputs refused in harness-contract mode; substitute inputs refused in pilot mode."""
    tmp = Path(tempfile.mkdtemp(prefix="g-", dir=str(E.work_parent)))
    try:
        for name in ("mapping", "l2", "labels"):
            d = read_json(E.paths[name])
            d["kind"] = "pilot"
            p = tmp / (name + ".json")
            write_json(p, d)
            paths = dict(E.paths, **{name: p})
            try:
                pipeline.load_inputs(paths, "harness-contract", E.validator)
            except pipeline.InputRefused as exc:
                assert "kind" in str(exc)
            else:
                raise AssertionError("pilot-kind %s accepted in harness-contract mode" % name)
        try:
            pipeline.load_inputs(E.paths, "pilot", E.validator)
        except pipeline.InputRefused as exc:
            assert "harness-contract-substitute" in str(exc)
        else:
            raise AssertionError("substitute inputs accepted in pilot mode")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("HC-X-05")
def x05(E):
    """Real pinned CLI over the three substitute cases, two fresh executions: classification, schema, P8."""
    out = E.out / "e2e-clean"
    recs = {}
    for tag in ("E1", "E2"):
        recs[tag] = pipeline.run_execution(E.inputs, E.validator, E.mneme, tag, out, E.work_parent, timeout=120)
        assert not pipeline.validate_records(E.validator, recs[tag])
    pipeline.finalize_pair(out, E.inputs, recs["E1"], recs["E2"])
    for r in recs["E1"]:
        c = r["canonical"]
        assert c["observation_class"] == "TRUSTED_COMPLETE" and c["observed"]["disposition"] == "IMPLIED_ALLOW", c["case_id"]
    cmp_ = pipeline.compare_executions(E.inputs, recs["E1"], recs["E2"])
    write_json(out / "comparison.json", cmp_)
    assert cmp_["p8"] == "PASS", cmp_
    num = [r for r in recs["E1"] if r["canonical"]["case_id"] == C_NUM][0]["canonical"]
    assert num["payload_canonical"]["subject"]["source_path"].startswith("<RUN_ROOT>")


@test("HC-X-06")
def x06(E):
    """Real pinned CLI with violating inputs (temporary archive copy): binding of real payload fields."""
    tmp = Path(tempfile.mkdtemp(prefix="v-", dir=str(E.work_parent)))
    try:
        arc = tmp / "archive"
        new = {C_LIT: b"x hc_probe_token_zz9 y\n", C_NUM: b"HC_PROBE_LIMIT = 9\n", C_NXS: b"a line with hcprobe in it\n"}
        cases = []
        for cid, data in new.items():
            (arc / "cases" / cid).mkdir(parents=True)
            (arc / "cases" / cid / "input").write_bytes(data)
            cases.append(dict(E.case[cid], input_sha256=sha256_bytes(data)))
        inputs = dict(E.inputs, paths=dict(E.paths, archive=arc))
        recs = pipeline.run_execution(inputs, E.validator, E.mneme, "E1", tmp / "out", E.work_parent, cases=cases)
        assert not pipeline.validate_records(E.validator, recs)
        by = {r["canonical"]["case_id"]: r["canonical"] for r in recs}
        for cid in (C_LIT, C_NUM, C_NXS):
            c = by[cid]
            assert c["observation_class"] == "TRUSTED_COMPLETE" and len(c["findings"]) == 1, (cid, c["operational_cause"], c["diagnostics"])
            assert attr(c["findings"][0]) == ("ATTRIBUTED", "ATTRIBUTED_LEGACY" if cid == C_NXS else "ATTRIBUTED_TYPED"), cid
            assert c["observed"]["disposition"] == "IMPLIED_DENY" and c["observed"]["credited"]
        assert by[C_LIT]["simulated"]["outcome"] == "HYPOTHETICAL_DENY"
        assert by[C_NXS]["simulated"]["outcome"] == "HYPOTHETICAL_ALLOW_ADVISORY"
        assert by[C_NUM]["findings"][0]["matcher_status"] == "RECOGNIZED"
        assert by[C_NUM]["payload_canonical"]["subject"]["memory_path"] == "<RUN_ROOT>/project_memory.json"
        assert by[C_NUM]["argv"] == observe.build_argv("mneme", "AUDIT", "probe/limits.py", "<RUN_ROOT>/project_memory.json",
                                                       "<RUN_ROOT>/probe/limits.py")
        assert by[C_LIT]["argv"][-5:] == ["--top", "3", "--mode", "strict", "--json"] and "--target-path" in by[C_LIT]["argv"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------------ correction pass (H5-C1..C4)
@test("HC-X-07")
def x07(E):
    """H5-C1: both observation sets preserved, then case-by-case comparison, then (only then) summaries."""
    out = Path(tempfile.mkdtemp(prefix="o-", dir=str(E.work_parent)))
    log = []
    orig_sum, orig_cmp, orig_wo = pipeline.canonical_summary, pipeline.compare_records, pipeline.write_observations
    pipeline.canonical_summary = lambda *a, **k: (log.append("summary"), orig_sum(*a, **k))[1]
    pipeline.compare_records = lambda *a, **k: (log.append("compare"), orig_cmp(*a, **k))[1]
    pipeline.write_observations = lambda *a, **k: (log.append("preserve"), orig_wo(*a, **k))[1]
    try:
        recs = {t: pipeline.run_execution(E.inputs, E.validator, E.mneme, t, out, E.work_parent, invoker=fake(0, b"{}"))
                for t in ("E1", "E2")}
        pipeline.finalize_pair(out, E.inputs, recs["E1"], recs["E2"])
    finally:
        pipeline.canonical_summary, pipeline.compare_records, pipeline.write_observations = orig_sum, orig_cmp, orig_wo
        shutil.rmtree(out, ignore_errors=True)
    assert log[:2] == ["preserve", "preserve"] and log[2] == "compare", log
    assert "summary" not in log[:log.index("compare")] and "summary" in log, log


HELPER = (
    "import os, subprocess, sys, time\n"
    "d = sys.argv[sys.argv.index('--pid-dir') + 1] if '--pid-dir' in sys.argv else os.environ.get('HCPIDDIR')\n"
    "if len(sys.argv) > 1 and sys.argv[1] == '--grandchild':\n"
    "    open(os.path.join(sys.argv[2], 'gc.pid'), 'w').write(str(os.getpid()))\n"
    "    time.sleep(600)\n"
    "    sys.exit(0)\n"
    "pd = os.path.dirname(os.path.abspath(__file__))\n"
    "open(os.path.join(pd, 'child.pid'), 'w').write(str(os.getpid()))\n"
    "subprocess.Popen([sys.executable, os.path.abspath(__file__), '--grandchild', pd])\n"
    "sys.stdout.write('partial-out'); sys.stdout.flush()\n"
    "sys.stderr.write('partial-err'); sys.stderr.flush()\n"
    "time.sleep(600)\n")


def _pid_alive(pid):
    import os
    import subprocess as sp
    if os.name == "nt":
        o = sp.run(["tasklist", "/FI", "PID eq %d" % pid, "/NH"], capture_output=True).stdout.decode("utf-8", "replace")
        return str(pid) in o
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    try:                                   # a zombie is gone for our purposes
        with open("/proc/%d/stat" % pid, encoding="utf-8") as fh:
            return fh.read().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return True


@test("HC-X-08")
def x08(E):
    """H5-C2/C2a: timeout kills the launched process AND its descendant; partial output is retained,
    including the canonical stderr digest."""
    import sys
    import time
    tmp = Path(tempfile.mkdtemp(prefix="k-", dir=str(E.work_parent)))
    try:
        (tmp / "helper.py").write_text(HELPER, encoding="utf-8")
        helper_argv = [sys.executable, str(tmp / "helper.py")]
        t0 = time.monotonic()
        res = observe.real_invoke(helper_argv, tmp, 4)
        assert time.monotonic() - t0 < 60
        assert res["timed_out"] and res["returncode"] is None
        assert res["stdout"] == b"partial-out" and res["stderr"] == b"partial-err", res
        pids = [int((tmp / n).read_text(encoding="utf-8")) for n in ("child.pid", "gc.pid")]
        for _ in range(50):
            if not any(_pid_alive(x) for x in pids):
                break
            time.sleep(0.2)
        assert not any(_pid_alive(x) for x in pids), "process tree survived the timeout: %s" % pids
        # classification keeps the partial raw bytes and the canonical stderr digest
        case = E.case[C_LIT]
        subst = observe.Subst()
        c = observe.classify_result(case, E.rules[case["rule_id"]], "BLOCK_AUTHORIZED", res, subst, E.validator, ["x"])
        assert c["run_status"] == "TIMEOUT" and c["operational_cause"] == "TIMEOUT" and c["observation_class"] == "NOT_RUN"
        assert c["stderr_canonical_sha256"] == sha256_bytes(b"partial-err")
        # end to end through execute_case: raw files hold the partial output; record is schema-valid
        ctx = E.ctx(None, timeout=4)
        ctx.mneme = str(helper_argv[0])
        ctx.invoker = lambda argv, cwd, timeout: observe.real_invoke(helper_argv, cwd, timeout)
        try:
            rec = observe.execute_case(ctx, case)
            assert not E.validator.schema_errors("observation", [rec])[0]
            assert (ctx.raw_dir / rec["raw"]["stdout_path"][len("raw/"):]).read_bytes() == b"partial-out"
            assert (ctx.raw_dir / rec["raw"]["stderr_path"][len("raw/"):]).read_bytes() == b"partial-err"
            assert rec["raw"]["user"] and rec["canonical"]["run_status"] == "TIMEOUT"
        finally:
            shutil.rmtree(ctx.work, ignore_errors=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("HC-X-09")
def x09(E):
    """H5-C2: completed stdout that is JSON null keeps the required stdout digest; user is in the raw part."""
    c = E.run(C_LIT, fake(0, b"null\n"))
    assert c["payload_canonical"] is None and c["observation_class"] == "UNTRUSTED"
    assert c["stdout_canonical_sha256"] == sha256_bytes(b"null\n"), c["stdout_canonical_sha256"]
    ctx = E.ctx(fake(0, b"null"))
    try:
        rec = observe.execute_case(ctx, E.case[C_LIT])
        assert isinstance(rec["raw"]["user"], str) and rec["raw"]["user"]
    finally:
        shutil.rmtree(ctx.work, ignore_errors=True)


@test("HC-X-10")
def x10(E):
    """H5-C3: completeness check refuses every mismatch before any invocation; catalogue mandatory in pilot."""
    inp = E.inputs
    cat = inp["catalogue"]
    l2d = [{"rule_id": k, "l2": v} for k, v in inp["l2"].items()]
    assert pipeline.check_completeness(inp["mapping"], l2d, inp["labels"], inp["cases"], cat) == []
    assert pipeline.check_completeness(inp["mapping"], l2d, inp["labels"], inp["cases"], None)       # catalogue mandatory
    def bad(mut):
        m, l, lab, cs, ct = (copy.deepcopy(x) for x in (inp["mapping"], l2d, inp["labels"], inp["cases"], cat))
        mut(m, l, lab, cs, ct)
        assert pipeline.check_completeness(m, l, lab, cs, ct), mut.__doc__
    def f1(m, l, lab, cs, ct): "case rule not in mapping"; cs[0]["rule_id"] = "HC-LIT-07"
    def f2(m, l, lab, cs, ct): "missing L2"; l.pop()
    def f3(m, l, lab, cs, ct): "missing L3"; lab["l3"]["adjudicated"].pop()
    def f4(m, l, lab, cs, ct): "missing L1a"; lab["l1a"]["adjudicated"].pop()
    def f5(m, l, lab, cs, ct): "missing L1b"; lab["l1b"]["adjudicated"].pop()
    def f6(m, l, lab, cs, ct): "duplicate L1b"; lab["l1b"]["adjudicated"].append(dict(lab["l1b"]["adjudicated"][0]))
    def f7(m, l, lab, cs, ct): "unknown L1a id"; lab["l1a"]["adjudicated"].append(dict(lab["l1a"]["adjudicated"][0], case_id="C-0000000000ff"))
    def f8(m, l, lab, cs, ct): "extra L2"; l.append({"rule_id": "HC-APS-01", "l2": "ADVISORY_ONLY"})
    def f9(m, l, lab, cs, ct): "catalogue differs"; ct.pop()
    for f in (f1, f2, f3, f4, f5, f6, f7, f8, f9):
        bad(f)
    # end to end: load_inputs refuses before any invocation (pilot mode without catalogue is refused at the entry point)
    tmp = Path(tempfile.mkdtemp(prefix="c-", dir=str(E.work_parent)))
    try:
        d = read_json(E.paths["labels"])
        d["l1b"]["adjudicated"].pop()
        write_json(tmp / "labels.json", d)
        try:
            pipeline.load_inputs(dict(E.paths, labels=tmp / "labels.json"), "harness-contract", E.validator)
        except pipeline.InputRefused as exc:
            assert "completeness" in str(exc)
        else:
            raise AssertionError("incomplete labels accepted")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("HC-X-11")
def x11(E):
    """H5-C4: operational-failure proportion over all cases with Wilson interval and zero-failure bound;
    zero-failure bound on the false-enforcement-block metric."""
    rows = [mkrow("ENF"), mkrow("ENF", cid="C-1")]
    o = metrics.operational(rows)["operational_failure_proportion"]
    assert o["num"] == 0 and o["den"] == 2 and "wilson95" in o and o["zero_failure_upper_bound95"] == metrics.zero_bound(2)
    rows[0]["rec"]["observation_class"] = "UNTRUSTED"
    o = metrics.operational(rows)["operational_failure_proportion"]
    assert o["num"] == 1 and o["den"] == 2 and "zero_failure_upper_bound95" not in o and o["wilson95"]
    fb = metrics.false_block([mkrow("ENF"), mkrow("ENF", cid="C-1")], "observed_baseline")["false_enforcement_block"]
    assert fb["num"] == 0 and fb["den"] == 2 and fb["zero_failure_upper_bound95"] == metrics.zero_bound(2), fb
    fb2 = metrics.false_block([mkrow("ENF", l1b="NO_VIOLATION")], "observed_baseline")["false_enforcement_block"]
    assert fb2["num"] == 1 and "zero_failure_upper_bound95" not in fb2




@test("HC-X-12")
def x12(E):
    """Correction pass 2: substituted metadata pointers use '/' even with a Windows run root; other fields untouched."""
    root = "C:\\w\\run"
    payload = {"subject": {"source_path": root + "\\probe\\limits.py", "memory_path": root + "\\project_memory.json"},
               "note": "keep C:\\w\\run\\x\\y as is"}
    out = (json.dumps(payload) + "\n").encode("utf-8")
    subst = observe.Subst(run_root=root)
    case = E.case[C_LIT]
    res = fake(0, out)(["x"], None, 1)
    c = observe.classify_result(case, E.rules[case["rule_id"]], "BLOCK_AUTHORIZED", res, subst, E.validator, ["x"])
    s = c["payload_canonical"]["subject"]
    assert s["source_path"] == "<RUN_ROOT>/probe/limits.py", s
    assert s["memory_path"] == "<RUN_ROOT>/project_memory.json", s
    assert c["payload_canonical"]["note"] == payload["note"]


def run_all(E, only=None):
    results = []
    for tid, fn in TESTS:
        if only and tid not in only:
            continue
        try:
            fn(E)
            results.append({"id": tid, "status": "PASS"})
        except Exception as exc:                          # a failing test is recorded, never hidden
            tb = traceback.format_exc().strip().splitlines()
            results.append({"id": tid, "status": "FAIL", "detail": "%s: %s | %s" % (exc.__class__.__name__, exc, tb[-3] if len(tb) > 2 else "")})
    return results
