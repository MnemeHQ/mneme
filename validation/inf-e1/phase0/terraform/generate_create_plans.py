"""Generate create-case Terraform plan JSON fixtures with the pinned toolchain.

This script executes the local pinned Terraform binary. It does not apply,
refresh, or contact AWS. The provider block uses skip flags and dummy static
credentials. Update/delete cases require fixture state and are generated
separately.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

CASES = (
    "compliant",
    "public-ssh",
    "public-rdp-ipv6",
    "public-postgres",
    "public-mysql",
    "unrestricted-egress-v4",
    "unrestricted-egress-v6",
    "split-ingress-public",
    "split-egress-public",
    "unknown-port",
)


def run(cmd: list[str], cwd: Path) -> bytes:
    env = dict(os.environ)
    env.setdefault("TF_IN_AUTOMATION", "1")
    proc = subprocess.run(cmd, cwd=str(cwd), env=env, capture_output=True)
    if proc.returncode != 0:
        sys.stderr.write(proc.stdout.decode(errors="replace"))
        sys.stderr.write(proc.stderr.decode(errors="replace"))
        raise SystemExit(f"command failed: {' '.join(cmd)}")
    return proc.stdout


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--terraform", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--temp-dir", type=Path, required=True)
    args = ap.parse_args(argv)
    module = Path(__file__).resolve().parent
    args.temp_dir.mkdir(parents=True, exist_ok=True)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    run([str(args.terraform), "init", "-input=false", "-no-color"], module)
    inline = module / "inline"
    run([str(args.terraform), "init", "-input=false", "-no-color"], inline)
    manifest: dict[str, object] = {
        "terraform_version": None,
        "provider_lock_sha256": hashlib.sha256((module / ".terraform.lock.hcl").read_bytes()).hexdigest(),
        "cases": {},
    }
    for case in CASES:
        plan_file = args.temp_dir / f"{case}.tfplan"
        run(
            [
                str(args.terraform), "plan", "-input=false", "-refresh=false",
                "-no-color", "-var-file", f"cases/{case}.tfvars.json",
                "-out", str(plan_file),
            ],
            module,
        )
        plan_json = run([str(args.terraform), "show", "-json", str(plan_file)], module)
        target = args.out_dir / f"{case}.plan.json"
        target.write_bytes(plan_json)
        data = json.loads(plan_json)
        manifest["terraform_version"] = data.get("terraform_version")
        manifest["cases"][case] = {
            "fixture": target.name,
            "sha256": hashlib.sha256(plan_json).hexdigest(),
            "format_version": data.get("format_version"),
        }
    inline_plan = args.temp_dir / "unsupported-inline-sg.tfplan"
    run(
        [str(args.terraform), "plan", "-input=false", "-refresh=false", "-no-color", "-out", str(inline_plan)],
        inline,
    )
    inline_json = run([str(args.terraform), "show", "-json", str(inline_plan)], inline)
    inline_target = args.out_dir / "unsupported-inline-sg.plan.json"
    inline_target.write_bytes(inline_json)
    inline_data = json.loads(inline_json)
    manifest["cases"]["unsupported-inline-sg"] = {
        "fixture": inline_target.name,
        "sha256": hashlib.sha256(inline_json).hexdigest(),
        "format_version": inline_data.get("format_version"),
    }
    print(json.dumps(manifest, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
