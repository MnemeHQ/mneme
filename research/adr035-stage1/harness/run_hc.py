"""Entry point: python harness/run_hc.py --bundle DIR --mneme EXE --validator-python PY --out DIR
Runs the complete harness-contract test set against the synthetic substitutes and writes
<out>/HC-RESULTS.json. Exit status 0 only if every test passes."""
import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundle", required=True)
    ap.add_argument("--mneme", required=True)
    ap.add_argument("--validator-python", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", nargs="*", default=None)
    a = ap.parse_args(argv)
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    import hc_tests
    E = None
    try:
        E = hc_tests.Env(a.bundle, a.mneme, a.validator_python, out)
        results = hc_tests.run_all(E, a.only)
    except Exception as exc:                              # environment failure: report, never pass silently
        results = [{"id": "HC-ENV", "status": "FAIL", "detail": "%s: %s" % (exc.__class__.__name__, exc)}]
    finally:
        try:
            E.validator.close() if E else None
        except Exception:
            pass
        shutil.rmtree(out / "_work", ignore_errors=True)
    passed = sum(1 for r in results if r["status"] == "PASS")
    doc = {"total": len(results), "passed": passed, "failed": len(results) - passed, "tests": results}
    common.write_json(out / "HC-RESULTS.json", doc)
    for r in results:
        if r["status"] != "PASS":
            print("FAIL", r["id"], r.get("detail", ""))
    print("%d/%d passed" % (passed, len(results)))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
