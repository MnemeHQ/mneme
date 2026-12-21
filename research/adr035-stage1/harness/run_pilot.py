"""Pilot mode (step 6): two fresh executions over the sealed, released inputs. Refuses any
substitute-kind input. Not exercised before the harness freeze (no pilot input exists here)."""
import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common  # noqa: E402
import observe  # noqa: E402
import pipeline  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser()
    for k in ("bundle", "mneme", "validator-python", "out", "archive", "mapping", "l2", "labels",
              "memories-root", "allocation"):
        ap.add_argument("--" + k, required=True)
    ap.add_argument("--catalogue", default=None)
    ap.add_argument("--timeout", type=float, default=observe.DEFAULT_TIMEOUT_S)
    a = ap.parse_args(argv)
    out = Path(a.out).resolve()
    work = out / "_work"
    work.mkdir(parents=True, exist_ok=True)
    v = pipeline.make_validator(a.bundle, a.validator_python, work)
    try:
        paths = {"archive": a.archive, "mapping": a.mapping, "l2": a.l2, "labels": a.labels,
                 "memories_parent": a.memories_root, "allocation": a.allocation, "catalogue": a.catalogue}
        if not a.catalogue:
            raise SystemExit("the rule catalogue is mandatory in pilot mode")
        inputs = pipeline.load_inputs(paths, "pilot", v)            # raises InputRefused on any refusal; before any invocation
        recs = {}
        for e in ("E1", "E2"):
            recs[e] = pipeline.run_execution(inputs, v, a.mneme, e, out, work, a.timeout)
            bad = pipeline.validate_records(v, recs[e])
            if bad:
                raise SystemExit("observation records violate the schema: %s" % bad[:3])
        cmp_ = pipeline.finalize_pair(out, inputs, recs["E1"], recs["E2"])   # observations, case compare, then summaries
        print("P8:", cmp_["p8"])
        return 0 if cmp_["p8"] == "PASS" else 1
    finally:
        v.close()
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
