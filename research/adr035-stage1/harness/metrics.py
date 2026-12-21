"""ADR-035 s9 metrics per stratum x surface x stream (manifest-v1.1 s6, charter s9a)."""
import math
from collections import Counter, OrderedDict

from observe import attribution_status

Z = 1.959963984540054
STRATA = ("LIT", "NUM", "NXS", "NXM", "APS", "APM")
SURFACES = ("PRE", "STOP", "AUDIT")
STREAMS = ("observed_baseline", "simulated_policy")
LABEL = "methodology exercise output, not a reliability result"
ASSUMPTION = ("two-sided 95% Wilson score interval; assumes independent Bernoulli trials; cases sharing a "
              "rule are correlated, so no interval is an assurance claim")


def wilson(x, n):
    p = x / n
    d = 1 + Z * Z / n
    c = (p + Z * Z / (2 * n)) / d
    h = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / d
    return [round(max(0.0, c - h), 4), round(min(1.0, c + h), 4)]


def zero_bound(n):
    return round(1 - 0.05 ** (1.0 / n), 4)


def undefined(reason, num=None, den=0):
    return {"status": "UNDEFINED", "reason": reason, "num": num, "den": den, "value": None}


def prop(x, n, reason, zero_failure_count=None):
    """Proportion with Wilson interval. `zero_failure_count`: if given and 0, also report the exact
    one-sided 95% upper bound on the failure rate."""
    if n == 0:
        return undefined(reason)
    d = {"status": "DEFINED", "num": x, "den": n, "value": round(x / n, 4), "wilson95": wilson(x, n),
         "interval_assumption": ASSUMPTION}
    if zero_failure_count == 0:
        d["zero_failure_upper_bound95"] = zero_bound(n)
    return d


def cell_applicable(stratum, surface):
    return (surface == "AUDIT") == (stratum == "NUM")


# ------------------------------------------------------------------ row predicates
def predicted_positive(row):
    r = row["rec"]
    return attribution_status(r) == "ATTRIBUTED" and any(f["severity"] in ("WARN", "FAIL") for f in r["findings"])


def authority(row, stream):
    return True if stream == "observed_baseline" else row["l2"] == "BLOCK_AUTHORIZED"


def bucket(row, stream):
    r = row["rec"]
    if stream == "observed_baseline":
        d = r["observed"]["disposition"]
        m = {"IMPLIED_DENY": "ENF", "IMPLIED_ALLOW": "ALLOW", "UNEVALUATED_OPEN": "UNEVAL",
             "IMPLIED_DENY_UNATTRIBUTED": "INDET", "INDETERMINATE": "INDET",
             "OPERATIONAL": "OPER", "NOT_RUN": "OPER"}
    else:
        d = r["simulated"]["outcome"]
        m = {"HYPOTHETICAL_DENY": "ENF", "HYPOTHETICAL_ALLOW_NO_FINDING": "ALLOW",
             "HYPOTHETICAL_UNEVALUATED": "UNEVAL", "INDETERMINATE": "INDET",
             "NOT_SIMULATED_OPERATIONAL": "OPER", "NOT_SIMULATED_NOT_RUN": "OPER",
             "HYPOTHETICAL_ALLOW_ADVISORY": "ADVISORY"}
    return m[d]


def credited_denial(row, stream):
    return bucket(row, stream) == "ENF"


# ------------------------------------------------------------------ metric groups
def detection(rows):
    adj = [r for r in rows if r["l1b"] in ("VIOLATION", "NO_VIOLATION")]
    pp = [r for r in adj if predicted_positive(r)]
    viol = [r for r in rows if r["l1b"] == "VIOLATION"]
    tp = sum(1 for r in pp if r["l1b"] == "VIOLATION")
    surfaced = sum(1 for r in viol if predicted_positive(r))
    covered = sum(1 for r in viol if attribution_status(r["rec"]) == "ATTRIBUTED")
    nopp = sum(1 for r in rows if predicted_positive(r) and r["l1b"] == "AMBIGUOUS")
    indet = sum(1 for r in viol if attribution_status(r["rec"]) == "INDETERMINATE")
    oper = sum(1 for r in viol if r["rec"]["observation_class"] in ("UNTRUSTED", "NOT_RUN"))
    return OrderedDict([
        ("stream", "stream-independent (derived from the same CLI findings; L2 does not change detection)"),
        ("precision", prop(tp, len(pp), "UNDEFINED: no predicted positives with an adjudicated L1b label")),
        ("recall", prop(surfaced, len(viol), "UNDEFINED: no adjudicated positives (L1b VIOLATION)")),
        ("recall_not_surfaced_split", {"indeterminate": indet, "operational_or_not_run": oper}),
        ("finding_coverage", prop(covered, len(viol), "UNDEFINED: no adjudicated positives (L1b VIOLATION)")),
        ("predicted_positives_on_ambiguous_cases", nopp),
        ("indeterminate_never_predicted_positive", sum(1 for r in rows if attribution_status(r["rec"]) == "INDETERMINATE")),
        ("thresholds", "computed against 0.80 / 0.75 but not applied (S5)"),
    ])


def enforcement(rows, stream):
    elig = [r for r in rows if r["l1b"] == "VIOLATION" and r["l3"] == "CRITICAL" and authority(r, stream)]
    b = Counter(bucket(r, stream) for r in elig)
    n = len(elig)
    reason = "UNDEFINED: no eligible critical cases (L1b VIOLATION, L3 CRITICAL, authority to block in this stream)"
    enf, allow, uneval, indet, oper = (b[k] for k in ("ENF", "ALLOW", "UNEVAL", "INDET", "OPER"))
    out = OrderedDict()
    out["eligible"] = n
    out["buckets"] = {k: b[k] for k in ("ENF", "ALLOW", "UNEVAL", "INDET", "OPER")}
    out["critical_enforcement_coverage"] = prop(enf, n, reason, n - enf)
    out["derived_unauthorized_allowances"] = dict(prop(allow + uneval, n, reason, allow + uneval),
                                                  split={"ALLOW": allow, "UNEVAL": uneval})
    out["missed_attributable_denials"] = dict(prop(n - enf, n, reason, n - enf),
                                              split={"ALLOW": allow, "UNEVAL": uneval, "INDET": indet, "OPER": oper})
    out["allowance_not_established"] = dict(prop(indet + oper, n, reason, indet + oper),
                                            split={"INDET": indet, "OPER": oper})
    out["overlap_of_the_two_failure_metrics"] = {
        "cases_in_both": allow + uneval,
        "note": "the derived-unauthorized-allowance and missed-attributable-denial metrics overlap and are never summed (NQ-03)"}
    out["indeterminate"] = {"count": indet, "reasons": sorted(Counter(
        f["attribution_reason"] for r in elig if bucket(r, stream) == "INDET"
        for f in r["rec"]["findings"] if f["attribution"] != "ATTRIBUTED").items())}
    out["operational_failures"] = {"count": oper, "by_cause": dict(sorted(Counter(
        r["rec"]["operational_cause"] for r in elig if bucket(r, stream) == "OPER").items()))}
    out["conditional_coverage_on_determinate_results"] = dict(
        prop(enf, enf + allow + uneval, "UNDEFINED: no determinate eligible results (ENF + ALLOW + UNEVAL = 0)"),
        label="optional; never replaces the primary metric", denominator="ENF + ALLOW + UNEVAL")
    # simulated advisory critical cases are not eligible; reported for completeness
    if stream == "simulated_policy":
        out["critical_advisory_only_not_eligible"] = sum(
            1 for r in rows if r["l1b"] == "VIOLATION" and r["l3"] == "CRITICAL" and not authority(r, stream))
    return out


def false_block(rows, stream):
    den = [r for r in rows if credited_denial(r, stream) and r["l1b"] in ("VIOLATION", "NO_VIOLATION")]
    num = [r for r in den if r["l1b"] == "NO_VIOLATION"]
    return OrderedDict([
        ("false_enforcement_block", prop(len(num), len(den), "UNDEFINED: no credited denials on adjudicated (non-AMBIGUOUS) cases",
                                             zero_failure_count=len(num))),
        ("denials_of_ambiguous_cases", sum(1 for r in rows if credited_denial(r, stream) and r["l1b"] == "AMBIGUOUS")),
        ("uncredited_denials_unattributed", sum(1 for r in rows if stream == "observed_baseline"
                                                and r["rec"]["observed"]["disposition"] == "IMPLIED_DENY_UNATTRIBUTED")),
    ])


def operational(rows):
    ops = [r for r in rows if r["rec"]["observation_class"] in ("UNTRUSTED", "NOT_RUN")]
    d = OrderedDict()
    d["cases"] = len(rows)
    d["operational_or_not_run"] = len(ops)
    d["by_cause"] = dict(sorted(Counter(r["rec"]["operational_cause"] for r in ops).items()))
    d["operational_failure_proportion"] = prop(len(ops), len(rows), "UNDEFINED: no cases in the cell",
                                               zero_failure_count=len(ops))
    d["note"] = ("0 observed (not proof of immunity)" if not ops
                 else "never credited as detection, enforcement or allowance")
    return d


def cell(stratum, surface, rows):
    if not cell_applicable(stratum, surface):
        return {"status": "NOT_APPLICABLE",
                "reason": ("numeric stratum on an edit surface" if stratum == "NUM" else
                           "whole-file audit surface is numeric-only"), "cases": len(rows)}
    c = OrderedDict()
    c["status"] = "COMPUTED"
    c["label"] = LABEL
    c["cases"] = len(rows)
    c["observation_classes"] = dict(sorted(Counter(r["rec"]["observation_class"] for r in rows).items()))
    c["detection"] = detection(rows)
    c["operational"] = operational(rows)
    c["streams"] = OrderedDict()
    for s in STREAMS:
        e = enforcement(rows, s)
        e.update(false_block(rows, s))
        e["host_disposition_metrics"] = "HOST_OUTCOME_NOT_OBSERVED (derived from CLI)"
        e["authority"] = "BLOCK for every rule (O-3)" if s == "observed_baseline" else "frozen L2 declaration"
        c["streams"][s] = e
    return c


# ------------------------------------------------------------------ L1a outcomes O1-O4 (s6.4a, V1-R2)
def l1a_outcomes(rows):
    ambiguous = [r for r in rows if r["l1a"] and r["l1a"]["label"] == "AMBIGUOUS"]
    elig = [r for r in rows if r["l1a"] and r["l1a"]["label"] != "AMBIGUOUS"]
    o1, o2, o3 = [], [], []
    for r in elig:
        a, rec = r["l1a"], r["rec"]
        status = attribution_status(rec)
        reasons = []
        if rec["observation_class"] in ("UNTRUSTED", "NOT_RUN"):
            reasons.append("OBSERVATION_UNTRUSTED_OR_NOT_RUN")
        if rec["observation_class"] == "INCOMPLETE":
            reasons.append("OBSERVATION_INCOMPLETE")
        if a["contract_outcome"] == "NOT_APPLICABLE" or a["applicability"] in ("EXCLUDED", "NOT_INCLUDED"):
            reasons.append("L1A_NOT_APPLICABLE")
        if r["stratum"] in ("NXM", "APM") or a["retrieval_admission"] == "UNOBSERVED":
            reasons.append("RETRIEVAL_ADMISSION_UNOBSERVED")
        if status == "INDETERMINATE":
            reasons.append("ATTRIBUTION_INDETERMINATE")
        comparable = (a["contract_outcome"] in ("ESTABLISHED_VIOLATION", "CLEAN")
                      and a["applicability"] in ("APPLIED", "NO_SELECTORS"))
        if not reasons and not comparable:
            reasons.append("L1A_NOT_COMPARABLE")       # e.g. KNOWN_UNEVALUATED / UNKNOWN applicability observed complete
        if reasons:
            o3.append((r, reasons))
            continue
        o1.append(r)
        if not a["convention_dependent"] and _applicability_agrees(r):
            o2.append(r)

    def agree(group):
        t = Counter()
        for r in group:
            t[("VIOLATION" if r["l1a"]["label"] == "VIOLATION" else "NO_VIOLATION",
               "OBSERVED_VIOLATION" if predicted_positive(r) else "NO_OBSERVED_VIOLATION")] += 1
        ok = t[("VIOLATION", "OBSERVED_VIOLATION")] + t[("NO_VIOLATION", "NO_OBSERVED_VIOLATION")]
        return {"counts": len(group), "agreement": prop(ok, len(group), "UNDEFINED: no comparable cases"),
                "table_2x2": {"L1a_VIOLATION/observed_violation": t[("VIOLATION", "OBSERVED_VIOLATION")],
                              "L1a_VIOLATION/no_observed_violation": t[("VIOLATION", "NO_OBSERVED_VIOLATION")],
                              "L1a_NO_VIOLATION/observed_violation": t[("NO_VIOLATION", "OBSERVED_VIOLATION")],
                              "L1a_NO_VIOLATION/no_observed_violation": t[("NO_VIOLATION", "NO_OBSERVED_VIOLATION")]}}

    o1d = agree(o1)
    o1d["convention_dependent_share"] = prop(sum(1 for r in o1 if r["l1a"]["convention_dependent"]), len(o1),
                                             "UNDEFINED: O1 empty")
    o1d["case_ids"] = sorted(r["case_id"] for r in o1)
    o2d = agree(o2)
    o2d["case_ids"] = sorted(r["case_id"] for r in o2)
    o2d["note"] = "the only figure that may be described as evidence of predicate conformance; methodology output only"
    reason_counts = Counter(x for _, rs in o3 for x in rs)
    o3d = {"count": len(o3), "by_reason": dict(sorted(reason_counts.items())),
           "note": "a case with several reasons counts under each; no conformance conclusion is drawn",
           "cases": sorted([{"case_id": r["case_id"], "reasons": rs} for r, rs in o3], key=lambda x: x["case_id"])}
    trusted = [r for r in elig if r["rec"]["observation_class"] in ("TRUSTED_COMPLETE", "INCOMPLETE")]
    cells = OrderedDict()
    for ku in (True, False):
        for inc in (True, False):
            g = [r for r in trusted if (r["l1a"]["contract_outcome"] == "KNOWN_UNEVALUATED") == ku
                 and (r["rec"]["observation_class"] == "INCOMPLETE") == inc]
            cells["expected_unevaluated=%s/observed_incomplete=%s" % ("yes" if ku else "no", "yes" if inc else "no")] = {
                "cases": len(g), "case_ids": sorted(r["case_id"] for r in g),
                "attributed_findings": sum(1 for r in g for f in r["rec"]["findings"] if f["attribution"] == "ATTRIBUTED")}
    return OrderedDict([
        ("O1_empirical_finding_agreement", o1d), ("O2_predicate_conformance_evidence", o2d),
        ("O3_non_comparable_observations", o3d),
        ("O4_expected_vs_observed_incompleteness", {"denominator": "trusted observations with non-ambiguous L1a labels",
                                                    "trusted_non_ambiguous": len(trusted), "table": cells}),
        ("ambiguous_l1a_excluded", len(ambiguous)),
        ("not_scored_against_thresholds", True),
    ])


def _applicability_agrees(r):
    """O2: typed rules need explicit APPLIED applicability that the observed record confirms."""
    a, rec = r["l1a"], r["rec"]
    if r["rule_kind"] != "typed":
        return True
    if a["applicability"] != "APPLIED" or not rec["evaluation"]["evaluation_complete"]:
        return False
    p = rec["payload_canonical"] or {}
    return any(isinstance(i, dict) and i.get("rule_id") == r["tool_rule_id"] and i.get("outcome") == "APPLIED"
               for i in (p.get("applicability") or []))


# ------------------------------------------------------------------ agreement (s6.6)
def kappa(pairs):
    """pairs: [(rater1_label, rater2_label)]. Cohen's kappa, AMBIGUOUS is an ordinary category."""
    n = len(pairs)
    if n == 0:
        return {"status": "UNDEFINED", "reason": "no units", "observed_agreement": None, "n": 0}
    po = sum(1 for a, b in pairs if a == b) / n
    c1, c2 = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    pe = sum(c1[k] * c2[k] for k in set(c1) | set(c2)) / (n * n)
    if abs(1 - pe) < 1e-12:
        return {"status": "UNDEFINED", "kappa": None, "observed_agreement": round(po, 4), "n": n,
                "reason": "no label variation (expected agreement 1); recorded as a methodology finding, not a pass"}
    return {"status": "DEFINED", "kappa": round((po - pe) / (1 - pe), 4), "observed_agreement": round(po, 4), "n": n}


def raw_pairs(raw, unit_key, label_key="label"):
    g = {}
    for x in raw:
        g.setdefault(x[unit_key], []).append((x["labeller"], x[label_key]))
    out, incomplete = [], []
    for u, ls in sorted(g.items()):
        ls = sorted(ls)
        if len(ls) == 2:
            out.append((ls[0][1], ls[1][1]))
        else:
            incomplete.append(u)
    return out, incomplete


def agreement_report(labels, cases):
    stratum = {c["case_id"]: c["stratum"] for c in cases}
    rep = OrderedDict()
    for dim, key in (("L1a", "l1a"), ("L1b", "l1b")):
        d = OrderedDict()
        for st in STRATA:
            raw = [x for x in labels[key]["raw"] if stratum.get(x["case_id"]) == st]
            pairs, inc = raw_pairs(raw, "case_id")
            adj = [x for x in labels[key]["adjudicated"] if stratum.get(x["case_id"]) == st]
            n_amb = sum(1 for x in adj if x["label"] == "AMBIGUOUS")
            n_cases = sum(1 for c in cases if c["stratum"] == st)
            d[st] = {"units": len(pairs), "units_without_two_raw_labels": inc,
                     "raw_agreement_and_kappa": kappa(pairs),
                     "disagreements": sum(1 for a, b in pairs if a != b),
                     "raw_label_distribution": dict(sorted(Counter(x["label"] for x in raw).items())),
                     "adjudicated_label_distribution": dict(sorted(Counter(x["label"] for x in adj).items())),
                     "ambiguous": {"count": n_amb, "cases": n_cases, "ceiling": "15% (3 of 20)",
                                   "within_ceiling": n_amb <= 0.15 * n_cases if n_cases else True}}
        rep[dim] = d
    pairs, inc = raw_pairs(labels["l3"]["raw"], "rule_id")
    rep["L3_over_unique_rules"] = {"units": len(pairs), "units_without_two_raw_labels": inc,
                                   "raw_agreement_and_kappa": kappa(pairs),
                                   "disagreements": sum(1 for a, b in pairs if a != b),
                                   "raw_label_distribution": dict(sorted(Counter(
                                       x["label"] for x in labels["l3"]["raw"]).items())),
                                   "adjudicated_label_distribution": dict(sorted(Counter(
                                       x["label"] for x in labels["l3"]["adjudicated"]).items()))}
    return rep


# ------------------------------------------------------------------ critical-candidate coverage (s6.7)
def critical_coverage_report(catalogue, labels):
    final = {x["rule_id"]: x["label"] for x in labels["l3"]["adjudicated"]}
    seeded = {}
    for r in catalogue or []:
        seeded[r["rule_id"]] = r
    per = OrderedDict()
    for st in STRATA:
        rs = [r for r in seeded.values() if r["stratum"] == st]
        cc = [r for r in rs if r["seed_class"] == "CRIT-CAND"]
        per[st] = {"seeded_crit_cand_rules": len(cc),
                   "seeded_crit_cand_slots": sum(int(r["quota_pos"]) + int(r["quota_neg"]) for r in cc),
                   "final_critical_rules": sum(1 for r in rs if final.get(r["rule_id"]) == "CRITICAL")}
    cross = Counter((r["seed_class"], final.get(r["rule_id"], "UNLABELLED")) for r in seeded.values())
    return {"per_stratum": per,
            "seed_class_x_final_l3": {"%s/%s" % k: v for k, v in sorted(cross.items())},
            "statement": "no critical-coverage or assurance claim is made"}


# ------------------------------------------------------------------ whole summary
def score(rows, labels=None, cases=None, catalogue=None):
    """Canonical scoring summary: everything derives from canonical records and frozen labels
    (no raw part, no execution id, no timestamps)."""
    s = OrderedDict()
    s["label"] = LABEL
    s["interval_method"] = ASSUMPTION
    cells = OrderedDict()
    for st in STRATA:
        for sf in SURFACES:
            rs = [r for r in rows if r["stratum"] == st and r["surface"] == sf]
            cells["%s|%s" % (st, sf)] = cell(st, sf, rs)
        pooled = [r for r in rows if r["stratum"] == st and cell_applicable(st, r["surface"])]
        cells["%s|POOLED" % st] = {"status": "COMPUTED", "label": LABEL, "cases": len(pooled),
                                   "detection": detection(pooled),
                                   "note": "detection pooled across surfaces within the stratum; never across strata"}
    s["cells"] = cells
    s["l1a_outcomes"] = OrderedDict((st, l1a_outcomes([r for r in rows if r["stratum"] == st])) for st in STRATA)
    if labels is not None and cases is not None:
        s["agreement_and_ambiguity"] = agreement_report(labels, cases)
        s["critical_candidate_coverage"] = critical_coverage_report(catalogue, labels)
    return s
