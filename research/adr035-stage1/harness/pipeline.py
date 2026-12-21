"""Input loading/refusal, execution of a case set, rows for scoring, canonical summary,
and the case-by-case comparison of two executions (P8; manifest-v1.1 s7.5)."""
import csv
import shutil
import tempfile
from pathlib import Path

from common import Validator, canon, canon_bytes, read_json, sha256_bytes, write_bytes, write_json, write_jsonl, write_text
import metrics
import observe

KIND = {"harness-contract": "harness-contract-substitute", "pilot": "pilot"}


class InputRefused(Exception):
    pass


def bundle_root(bundle):
    b = Path(bundle)
    return b / "out" if (b / "out" / "manifest-contract.md").is_file() else b


def substitute_paths(bundle):
    o = bundle_root(bundle)
    s = o / "interfaces" / "substitutes"
    return {"archive": s / "hc-case-archive", "mapping": s / "hc-rule-memory-mapping.json",
            "l2": s / "hc-l2-declaration.json", "labels": s / "hc-labels.json",
            "memories_parent": s, "allocation": s / "hc-allocation-table.csv",
            "catalogue": s / "hc-rule-catalogue.csv"}


def make_validator(bundle, validator_python, scratch=None):
    o = bundle_root(bundle)
    return Validator(validator_python, o / "validation" / "generic", o, scratch)


def _dups(ids):
    seen, d = set(), set()
    for i in ids:
        (d if i in seen else seen).add(i)
    return sorted(d)


def check_completeness(mapping, l2decls, labels, cases, catalogue):
    """Input completeness (H5-C3). Returns a list of problems; empty means complete. Nothing may be
    missing, extra, unknown or duplicated, so no case or rule can silently leave a metric denominator."""
    P = []
    if not catalogue:
        P.append("rule catalogue missing or empty")
    rule_ids = [r["rule_id"] for r in mapping["rules"]]
    case_ids = [c["case_id"] for c in cases]
    rs, cs = set(rule_ids), set(case_ids)
    for what, ids in (("mapping rules", rule_ids), ("manifest cases", case_ids)):
        if _dups(ids):
            P.append("duplicate %s: %s" % (what, _dups(ids)))
    unk = sorted({c["rule_id"] for c in cases} - rs)
    if unk:
        P.append("case rule_id not in mapping: %s" % unk)
    if catalogue:
        cat = [x["rule_id"] for x in catalogue]
        if _dups(cat) or set(cat) != rs:
            P.append("catalogue rule ids differ from mapping: missing %s, extra %s, duplicated %s"
                     % (sorted(rs - set(cat)), sorted(set(cat) - rs), _dups(cat)))
    l2 = [d["rule_id"] for d in l2decls]
    l3 = [x["rule_id"] for x in labels["l3"]["adjudicated"]]
    l1a = [x["case_id"] for x in labels["l1a"]["adjudicated"]]
    l1b = [x["case_id"] for x in labels["l1b"]["adjudicated"]]
    for what, ids, want in (("L2 declaration", l2, rs), ("final L3 label", l3, rs),
                            ("final L1a label", l1a, cs), ("final L1b label", l1b, cs)):
        miss, extra, dup = sorted(want - set(ids)), sorted(set(ids) - want), _dups(ids)
        if miss or extra or dup:
            P.append("%s ids: missing %s, extra/unknown %s, duplicated %s" % (what, miss, extra, dup))
        if len(ids) != len(want):
            P.append("%s count %d != manifest-derived count %d" % (what, len(ids), len(want)))
    return P


def load_inputs(paths, mode, validator):
    """Reads frozen inputs only through their interfaces. mode: 'harness-contract' or 'pilot'.
    Refuses pilot-kind inputs in harness-contract mode and substitute-kind inputs in pilot mode."""
    want = KIND[mode]
    mapping, l2d, labels = read_json(paths["mapping"]), read_json(paths["l2"]), read_json(paths["labels"])
    for name, doc in (("mapping", mapping), ("l2", l2d), ("labels", labels)):
        if doc.get("kind") != want:
            raise InputRefused("%s input has kind %r; mode %r requires %r" % (name, doc.get("kind"), mode, want))
        errs = validator.schema_errors(name, [doc])[0]
        if errs:
            raise InputRefused("%s fails its schema: %s" % (name, errs[:2]))
    cases = [__import__("json").loads(l) for l in
             (Path(paths["archive"]) / "manifest.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    cat = None
    if paths.get("catalogue"):
        with open(paths["catalogue"], newline="", encoding="utf-8") as fh:
            cat = list(csv.DictReader(fh))
    problems = check_completeness(mapping, l2d["declarations"], labels, cases, cat)
    if problems and (mode == "pilot" or any(not p.startswith("rule catalogue missing") for p in problems)):
        raise InputRefused("input completeness check failed: " + " | ".join(problems))
    ok, out = validator.validate_archive(paths["archive"], paths["mapping"], paths["allocation"],
                                         paths["memories_parent"], "substitute" if mode == "harness-contract" else "pilot")
    if not ok:
        raise InputRefused("generic validator rejected the case archive:\n" + out[-1500:])
    return {"mapping": mapping, "l2": {d["rule_id"]: d["l2"] for d in l2d["declarations"]},
            "labels": labels, "cases": cases, "catalogue": cat, "paths": paths, "mode": mode}


def run_execution(inputs, validator, mneme, execution_id, out_dir, work_parent, timeout=observe.DEFAULT_TIMEOUT_S,
                  invoker=None, cases=None):
    """One fresh execution over all cases. Writes raw bytes under <out>/raw/<E>/ and returns records."""
    out_dir = Path(out_dir)
    work = Path(tempfile.mkdtemp(prefix="w-", dir=str(work_parent)))
    try:
        ctx = observe.RunContext(validator, mneme, inputs["paths"]["archive"], inputs["paths"]["memories_parent"],
                                 inputs["mapping"], inputs["l2"], work, out_dir / "raw", execution_id,
                                 timeout, invoker)
        recs = [observe.execute_case(ctx, c) for c in (cases if cases is not None else inputs["cases"])]
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return recs


def validate_records(validator, recs):
    errs = validator.schema_errors("observation", recs)
    return [(r["canonical"]["case_id"], e) for r, e in zip(recs, errs) if e]


def build_rows(inputs, recs):
    rules = {r["rule_id"]: r for r in inputs["mapping"]["rules"]}
    l1a = {x["case_id"]: x for x in inputs["labels"]["l1a"]["adjudicated"]}
    l1b = {x["case_id"]: x["label"] for x in inputs["labels"]["l1b"]["adjudicated"]}
    l3 = {x["rule_id"]: x["label"] for x in inputs["labels"]["l3"]["adjudicated"]}
    rows = []
    for r in recs:
        c = r["canonical"]
        rule = rules[c["rule_id"]]
        rows.append({"case_id": c["case_id"], "stratum": c["stratum"], "surface": c["surface"],
                     "rule_id": c["rule_id"], "rec": c, "l1b": l1b.get(c["case_id"]), "l1a": l1a.get(c["case_id"]),
                     "l3": l3.get(c["rule_id"]), "l2": inputs["l2"].get(c["rule_id"]),
                     "rule_kind": rule["rule_kind"], "tool_rule_id": rule["attribution"]["tool_rule_id"]})
    return rows


def canonical_summary(inputs, recs):
    s = metrics.score(build_rows(inputs, recs), inputs["labels"], inputs["cases"], inputs.get("catalogue"))
    b = canon_bytes(s)
    return s, b, sha256_bytes(b)


def compare_records(recs_a, recs_b):
    """Case by case on the full canonical record (C2)."""
    a = {r["canonical"]["case_id"]: r["canonical"] for r in recs_a}
    b = {r["canonical"]["case_id"]: r["canonical"] for r in recs_b}
    diffs = []
    for cid in sorted(set(a) | set(b)):
        if cid not in a or cid not in b:
            diffs.append({"case_id": cid, "fields": ["<case missing in one execution>"]})
        elif canon(a[cid]) != canon(b[cid]):
            diffs.append({"case_id": cid, "fields": sorted(k for k in set(a[cid]) | set(b[cid])
                                                           if canon(a[cid].get(k)) != canon(b[cid].get(k)))})
    return diffs


def compare_executions(inputs, recs_a, recs_b):
    """Manifest s7.5: (1) case by case on the full canonical records, and only then (2) the summaries."""
    diffs = compare_records(recs_a, recs_b)                       # step 1, before any aggregate exists
    res = {"step1_case_by_case": "IDENTICAL" if not diffs else "DIFFERENT", "differing_cases": diffs}
    _, _, ha = canonical_summary(inputs, recs_a)                  # step 2
    _, _, hb = canonical_summary(inputs, recs_b)
    res.update({"summary_sha256_E1": ha, "summary_sha256_E2": hb,
                "step2_summaries_byte_identical": ha == hb,
                "p8": "PASS" if (not diffs and ha == hb) else "FAIL"})
    return res


def write_observations(out_dir, recs, execution_id):
    """Preserves one execution's canonical records (its raw bytes are already on disk)."""
    write_jsonl(Path(out_dir) / ("observations-%s.jsonl" % execution_id), recs)


def write_summary(out_dir, inputs, recs, execution_id):
    s, b, h = canonical_summary(inputs, recs)
    write_bytes(Path(out_dir) / ("summary-%s.json" % execution_id), b)      # file bytes == hashed bytes
    write_text(Path(out_dir) / ("summary-%s.sha256" % execution_id), h + "\n")
    return h


def finalize_pair(out_dir, inputs, recs_e1, recs_e2):
    """P8 order (H5-C1): preserve both observation sets, compare case by case, and only then
    compute, write and compare the summaries. Returns the comparison document."""
    out_dir = Path(out_dir)
    write_observations(out_dir, recs_e1, "E1")
    write_observations(out_dir, recs_e2, "E2")
    diffs = compare_records(recs_e1, recs_e2)
    write_json(out_dir / "case-comparison.json", {"step1_case_by_case": "IDENTICAL" if not diffs else "DIFFERENT",
                                                  "differing_cases": diffs})
    write_summary(out_dir, inputs, recs_e1, "E1")
    write_summary(out_dir, inputs, recs_e2, "E2")
    cmp_ = compare_executions(inputs, recs_e1, recs_e2)
    write_json(out_dir / "comparison.json", cmp_)
    return cmp_
