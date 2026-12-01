"""Generate update/delete Terraform plan JSON fixtures from fixture state.

The state files are synthetic fixture state, not cloud state. Terraform itself
generates the plan from the pinned provider and configuration. No refresh,
apply, or AWS API call is performed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

CASES = {
    "update-to-public-ssh": ("update-public-ssh.tfstate", "update-to-public-ssh.tfvars.json"),
    "update-to-private-ssh": ("update-private-ssh.tfstate", "update-to-private-ssh.tfvars.json"),
    "delete-violating": ("delete-violating.tfstate", "delete-violating.tfvars.json"),
    "description-update-public-ssh": ("description-update-public-ssh.tfstate", "description-update-public-ssh.tfvars.json"),
    "replace-to-public-ssh": ("replace-private-ssh.tfstate", "replace-to-public-ssh.tfvars.json"),
}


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
    manifest: dict[str, object] = {
        "terraform_version": None,
        "provider_lock_sha256": hashlib.sha256((module / ".terraform.lock.hcl").read_bytes()).hexdigest(),
        "cases": {},
    }
    for case, (state_name, var_name) in CASES.items():
        state = args.temp_dir / f"{case}.tfstate"
        shutil.copyfile(module / "states" / state_name, state)
        plan_file = args.temp_dir / f"{case}.tfplan"
        run(
            [
                str(args.terraform), "plan", "-input=false", "-refresh=false",
                "-no-color", "-state", str(state),
                "-var-file", f"cases/{var_name}", "-out", str(plan_file),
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
            "state_fixture": state_name,
        }
    print(json.dumps(manifest, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
