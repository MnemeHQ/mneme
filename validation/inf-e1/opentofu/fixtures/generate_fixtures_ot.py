"""Generate genuine OpenTofu plan-JSON fixtures (OT2.2 only; not run in OT2.1).

This script is deliberately not invoked by the OT2.1 test suite. It copies the
frozen Phase 0 modules into a disposable workspace, adds only the approved
``required_version`` override, uses a filesystem mirror only, and never applies,
refreshes or contacts a cloud API.

Genuine generation requires OT2.2 experimental execution authorization.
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

CREATE_CASES = (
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
STATE_CASES = (
    "update-to-public-ssh",
    "update-to-private-ssh",
    "description-update-public-ssh",
    "delete-violating",
    "replace-to-public-ssh",
)
STATE_FILES = {
    "update-to-public-ssh": "update-public-ssh.tfstate",
    "update-to-private-ssh": "update-private-ssh.tfstate",
    "description-update-public-ssh": "description-update-public-ssh.tfstate",
    "delete-violating": "delete-violating.tfstate",
    "replace-to-public-ssh": "replace-private-ssh.tfstate",
}


def _run(argv: list[str], cwd: Path, env: dict[str, str]) -> bytes:
    proc = subprocess.run(argv, cwd=str(cwd), env=env, capture_output=True, check=False)
    if proc.returncode != 0:
        sys.stderr.write(proc.stdout.decode(errors="replace"))
        sys.stderr.write(proc.stderr.decode(errors="replace"))
        raise SystemExit(f"command failed ({proc.returncode}): {' '.join(argv)}")
    return proc.stdout


def _copy_module(source: Path, target: Path, override: Path, *, inline: bool = False) -> None:
    shutil.copytree(source, target)
    for cache in (".terraform",):
        shutil.rmtree(target / cache, ignore_errors=True)
    override_name = "inline_versions_ot_override.tf" if inline else "versions_ot_override.tf"
    shutil.copy2(override, target / override_name)
    for lock in target.glob(".terraform.lock.hcl"):
        lock.unlink()


def _cli_config(mirror: Path) -> str:
    return (
        "disable_checkpoint = true\n\n"
        "provider_installation {\n"
        "  filesystem_mirror {\n"
        f'    path    = "{mirror.as_posix()}"\n'
        '    include = ["registry.terraform.io/hashicorp/aws"]\n'
        "  }\n"
        "}\n"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tofu", type=Path, required=True)
    parser.add_argument("--phase0-root", type=Path, required=True)
    parser.add_argument("--mirror", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--temp-dir", type=Path, required=True)
    args = parser.parse_args(argv)

    module_source = args.phase0_root / "terraform"
    inline_source = module_source / "inline"
    args.temp_dir.mkdir(parents=True, exist_ok=True)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    main_workspace = args.temp_dir / "main"
    inline_workspace = args.temp_dir / "inline"
    _copy_module(module_source, main_workspace, Path(__file__).parent / "overrides" / "versions_ot_override.tf")
    _copy_module(inline_source, inline_workspace, Path(__file__).parent / "overrides" / "inline_versions_ot_override.tf", inline=True)

    config = args.temp_dir / "tofu-ot.tfrc"
    config.write_text(_cli_config(args.mirror), encoding="utf-8", newline="\n")
    env = dict(os.environ)
    env.update(
        {
            "TF_CLI_CONFIG_FILE": str(config),
            "TF_IN_AUTOMATION": "1",
            "CHECKPOINT_DISABLE": "1",
            "TF_INPUT": "0",
        }
    )
    for workspace in (main_workspace, inline_workspace):
        _run([str(args.tofu), "init", "-input=false", "-no-color"], workspace, env)
        lock = workspace / ".terraform.lock.hcl"
        if not lock.is_file():
            raise SystemExit("init did not produce a dependency lock")
        lock_sha = hashlib.sha256(lock.read_bytes()).hexdigest()
        approved = "41e79c82cd0223c124ebaeb8b6a5b905b1fcd0bcb2e707db174c2231d8226303"
        if lock_sha != approved:
            raise SystemExit(f"lock digest changed: {lock_sha}")

    manifest: dict[str, object] = {
        "producer": "opentofu",
        "tofu_version": None,
        "provider_lock_sha256": hashlib.sha256((main_workspace / ".terraform.lock.hcl").read_bytes()).hexdigest(),
        "cases": {},
    }
    for case in CREATE_CASES:
        plan_file = args.temp_dir / f"{case}.tfplan"
        _run(
            [
                str(args.tofu),
                "plan",
                "-input=false",
                "-refresh=false",
                "-lock=false",
                "-no-color",
                "-var-file",
                f"cases/{case}.tfvars.json",
                "-out",
                str(plan_file),
            ],
            main_workspace,
            env,
        )
        data = _run([str(args.tofu), "show", "-json", str(plan_file)], main_workspace, env)
        (args.out_dir / f"{case}.plan.json").write_bytes(data)
        parsed = json.loads(data)
        manifest["tofu_version"] = parsed.get("terraform_version")
        manifest["cases"][case] = {
            "fixture": f"{case}.plan.json",
            "sha256": hashlib.sha256(data).hexdigest(),
            "format_version": parsed.get("format_version"),
        }

    inline_plan = args.temp_dir / "unsupported-inline-sg.tfplan"
    _run(
        [str(args.tofu), "plan", "-input=false", "-refresh=false", "-lock=false", "-no-color", "-out", str(inline_plan)],
        inline_workspace,
        env,
    )
    data = _run([str(args.tofu), "show", "-json", str(inline_plan)], inline_workspace, env)
    (args.out_dir / "unsupported-inline-sg.plan.json").write_bytes(data)
    manifest["cases"]["unsupported-inline-sg"] = {
        "fixture": "unsupported-inline-sg.plan.json",
        "sha256": hashlib.sha256(data).hexdigest(),
        "format_version": json.loads(data).get("format_version"),
    }

    for case in STATE_CASES:
        workspace = args.temp_dir / f"state-{case}"
        _copy_module(module_source, workspace, Path(__file__).parent / "overrides" / "versions_ot_override.tf")
        shutil.copy2(module_source / "states" / STATE_FILES[case], workspace / "terraform.tfstate")
        _run([str(args.tofu), "init", "-input=false", "-no-color", "-lockfile=readonly"], workspace, env)
        plan_file = args.temp_dir / f"{case}.tfplan"
        _run(
            [
                str(args.tofu),
                "plan",
                "-input=false",
                "-refresh=false",
                "-lock=false",
                "-no-color",
                "-var-file",
                f"cases/{case}.tfvars.json",
                "-out",
                str(plan_file),
            ],
            workspace,
            env,
        )
        data = _run([str(args.tofu), "show", "-json", str(plan_file)], workspace, env)
        (args.out_dir / f"{case}.plan.json").write_bytes(data)
        manifest["cases"][case] = {
            "fixture": f"{case}.plan.json",
            "sha256": hashlib.sha256(data).hexdigest(),
            "format_version": json.loads(data).get("format_version"),
            "state_fixture": f"terraform/states/{STATE_FILES[case]}",
        }

    (args.temp_dir / "generation-manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
