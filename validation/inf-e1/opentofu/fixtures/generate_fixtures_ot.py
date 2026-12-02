"""Generate genuine OpenTofu plan-JSON fixtures (OT2.2 only; not run in OT2.1).

This follows the approved OT1 initialization/evaluation split:

1. disposable, writable initialization with the approved dependency lock;
2. exact pre/post lock equality, not filesystem immutability;
3. freeze initialized inputs;
4. evaluation workspaces are read-only and never run init.

The script is deliberately not invoked by the OT2.1 test suite. Genuine
generation requires H2 experimental execution authorization.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any

from adapter_ot import integrity_ot
from adapter_ot.phase0_reuse import phase0_primitives
from harness import supervise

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
APPROVED_LOCK_SHA256 = "41e79c82cd0223c124ebaeb8b6a5b905b1fcd0bcb2e707db174c2231d8226303"


def _run(argv: list[str], cwd: Path, env: dict[str, str]) -> bytes:
    proc = subprocess.run(argv, cwd=str(cwd), env=env, capture_output=True, check=False)
    if proc.returncode != 0:
        sys.stderr.write(proc.stdout.decode(errors="replace"))
        sys.stderr.write(proc.stderr.decode(errors="replace"))
        raise SystemExit(f"command failed ({proc.returncode}): {' '.join(argv)}")
    return proc.stdout


def _plan_show(
    *,
    tofu: Path,
    workspace: Path,
    env: dict[str, str],
    plan_file: Path,
    plan_json: Path,
    var_file: str | None = None,
) -> tuple[bytes, dict[str, Any]]:
    plan_argv = [
        str(tofu),
        "plan",
        "-input=false",
        "-refresh=false",
        "-lock=false",
        "-no-color",
    ]
    if var_file:
        plan_argv.extend(["-var-file", var_file])
    plan_argv.extend(["-out", str(plan_file)])
    plan_stdout = plan_file.with_suffix(".plan.stdout.txt")
    plan_step = supervise.run_step(
        "plan",
        plan_argv,
        cwd=workspace,
        env=env,
        stdout_path=plan_stdout,
        stderr_path=plan_file.with_suffix(".plan.stderr.txt"),
    )
    if plan_step.exit_code != 0 or plan_step.signal is not None:
        raise SystemExit(f"plan failed for {plan_file.name}")
    show_step = supervise.run_step(
        "show",
        [str(tofu), "show", "-json", str(plan_file)],
        cwd=workspace,
        env=env,
        stdout_path=plan_json,
        stderr_path=plan_json.with_suffix(".show.stderr.txt"),
    )
    if show_step.exit_code != 0 or show_step.signal is not None:
        raise SystemExit(f"show failed for {plan_json.name}")
    return plan_json.read_bytes(), {
        "plan": plan_step.as_dict(),
        "show": show_step.as_dict(),
    }


def _copy_module(
    source: Path,
    target: Path,
    override: Path,
    approved_lock: Path,
    *,
    inline: bool = False,
) -> None:
    shutil.copytree(source, target)
    shutil.rmtree(target / ".terraform", ignore_errors=True)
    override_name = "inline_versions_ot_override.tf" if inline else "versions_ot_override.tf"
    shutil.copy2(override, target / override_name)
    shutil.copy2(approved_lock, target / ".terraform.lock.hcl")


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


def initialize_disposable(
    *,
    tofu: Path,
    workspace: Path,
    env: dict[str, str],
    approved_lock_sha256: str = APPROVED_LOCK_SHA256,
) -> dict[str, Any]:
    """Writable init with the approved lock; fail on any lock change."""
    lock = workspace / ".terraform.lock.hcl"
    if not lock.is_file():
        raise SystemExit("approved dependency lock was not copied into the workspace")
    before = phase0_primitives.sha256_file(lock)
    _run([str(tofu), "init", "-input=false", "-no-color"], workspace, env)
    after = phase0_primitives.sha256_file(lock)
    result = integrity_ot.verify_lock_equality(before, after, approved_lock_sha256)
    if not result.valid:
        raise SystemExit(f"initialization changed the approved lock: {result.problems}")
    return {
        "lock_before_sha256": before,
        "lock_after_sha256": after,
        "lock_equal": before == after,
        "approved_lock_sha256": approved_lock_sha256,
        "immutability_claimed": False,
        "init_executed": True,
    }


def _readonly(path: Path) -> None:
    for root, dirs, files in os.walk(path):
        for name in files:
            target = Path(root) / name
            try:
                target.chmod(target.stat().st_mode & ~stat.S_IWRITE)
            except OSError:
                pass
        for name in dirs:
            target = Path(root) / name
            try:
                target.chmod(target.stat().st_mode & ~stat.S_IWRITE)
            except OSError:
                pass


def freeze_initialized_inputs(
    *,
    workspace: Path,
    out_path: Path,
    initialization: dict[str, Any],
    metadata: dict[str, Any],
) -> dict[str, Any]:
    """Freeze initialized inputs before evaluation."""
    files = []
    for path in sorted(workspace.rglob("*")):
        if not path.is_file():
            continue
        if ".terraform/providers" in path.as_posix() or path.name == ".terraform.lock.hcl" or path.suffix in {".tf", ".json"}:
            files.append(
                {
                    "path": path.relative_to(workspace).as_posix(),
                    "bytes": path.stat().st_size,
                    "sha256": phase0_primitives.sha256_file(path),
                }
            )
    manifest = {
        "schema": "mneme.inf-e1.opentofu.initialized-input-freeze/v0",
        "workspace": workspace.name,
        "initialization": initialization,
        "metadata": metadata,
        "files": files,
        "read_only_mount_plan": ["workspace"],
    }
    phase0_primitives.write_json(out_path, manifest)
    return manifest


def write_generation_evidence(
    *,
    out_path: Path,
    case_id: str,
    plan_file: Path,
    plan_json: Path,
    steps: dict[str, Any],
    initialization: dict[str, Any],
    freeze_manifest_sha256: str,
    output_dir: Path,
    owner_acceptance_ref: str,
) -> dict[str, Any]:
    """Write A7 generation evidence for one matrix row."""
    evaluation_window = {
        "started_at": steps["plan"]["started_at"],
        "finished_at": steps["show"]["finished_at"],
    }
    evidence = {
        "schema": "mneme.inf-e1.opentofu.generation/v0",
        "case_id": case_id,
        "initialization": initialization,
        "freeze": {"manifest_sha256": freeze_manifest_sha256},
        "evaluation": {
            "init_executed": False,
            "plan_argv": steps["plan"]["argv"],
            "plan_file_sha256": phase0_primitives.sha256_file(plan_file),
            "show_argv": steps["show"]["argv"],
            "show_stdout_sha256": phase0_primitives.sha256_file(plan_json),
            "plan_json_sha256": phase0_primitives.sha256_file(plan_json),
            "plan_json_source": "show_stdout",
            "conversion_no_rerun": True,
            "opa_argv": [],
            "opa_execution_sha256": None,
            "output_dir": str(output_dir),
            "writes_outside_output_dir": {
                "instrumentation": "none",
                "observed": None,
                "bound": "not_instrumented",
                "owner_acceptance_ref": owner_acceptance_ref,
            },
            "evaluation_window": evaluation_window,
        },
        "a7": {
            "initialization_writable": True,
            "evaluation_inputs_read_only": True,
            "init_executed_during_evaluation": False,
            "pre_post_lock_equality_is_filesystem_immutability": False,
        },
        "steps": steps,
    }
    phase0_primitives.write_json(out_path, evidence)
    return evidence


def _evaluation_workspace(
    frozen_workspace: Path,
    target: Path,
    approved_lock: Path,
) -> None:
    shutil.copytree(frozen_workspace, target)
    shutil.copy2(approved_lock, target / ".terraform.lock.hcl")
    _readonly(target)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tofu", type=Path, required=True)
    parser.add_argument("--phase0-root", type=Path, required=True)
    parser.add_argument("--mirror", type=Path, required=True)
    parser.add_argument("--approved-lock", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--temp-dir", type=Path, required=True)
    parser.add_argument("--freeze-manifest", type=Path, required=True)
    parser.add_argument("--owner-acceptance-ref", default="MnemeHQ/mneme-enterprise#32")
    args = parser.parse_args(argv)

    module_source = args.phase0_root / "terraform"
    inline_source = module_source / "inline"
    override_dir = Path(__file__).parent / "overrides"
    args.temp_dir.mkdir(parents=True, exist_ok=True)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    generation_dir = args.out_dir / "generation"
    generation_dir.mkdir(parents=True, exist_ok=True)

    init_workspace = args.temp_dir / "init-main"
    inline_init_workspace = args.temp_dir / "init-inline"
    _copy_module(module_source, init_workspace, override_dir / "versions_ot_override.tf", args.approved_lock)
    _copy_module(
        inline_source,
        inline_init_workspace,
        override_dir / "inline_versions_ot_override.tf",
        args.approved_lock,
        inline=True,
    )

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

    main_init = initialize_disposable(tofu=args.tofu, workspace=init_workspace, env=env)
    inline_init = initialize_disposable(tofu=args.tofu, workspace=inline_init_workspace, env=env)
    version_payload = json.loads(_run([str(args.tofu), "version", "-json"], init_workspace, env))
    freeze = freeze_initialized_inputs(
        workspace=init_workspace,
        out_path=args.freeze_manifest,
        initialization=main_init,
        metadata={
            "producer": "opentofu",
            "tofu_version": version_payload.get("terraform_version"),
            "provider_lock_sha256": phase0_primitives.sha256_file(args.approved_lock),
            "override": "fixtures/overrides/versions_ot_override.tf",
            "no_init_during_evaluation": True,
            "inline_initialization": inline_init,
        },
    )

    eval_workspace = args.temp_dir / "eval-main"
    _evaluation_workspace(init_workspace, eval_workspace, args.approved_lock)
    manifest: dict[str, object] = {
        "producer": "opentofu",
        "tofu_version": None,
        "provider_lock_sha256": phase0_primitives.sha256_file(args.approved_lock),
        "initialization": main_init,
        "freeze_manifest_sha256": phase0_primitives.sha256_json(freeze),
        "init_executed_during_evaluation": False,
        "cases": {},
    }
    for case in CREATE_CASES:
        plan_file = args.out_dir / f"{case}.tfplan"
        plan_json = args.out_dir / f"{case}.plan.json"
        data, steps = _plan_show(
            tofu=args.tofu,
            workspace=eval_workspace,
            env=env,
            plan_file=plan_file,
            plan_json=plan_json,
            var_file=f"cases/{case}.tfvars.json",
        )
        parsed = json.loads(data)
        manifest["tofu_version"] = parsed.get("terraform_version")
        manifest["cases"][case] = {
            "fixture": f"{case}.plan.json",
            "sha256": hashlib.sha256(data).hexdigest(),
            "format_version": parsed.get("format_version"),
            "steps": steps,
        }
        write_generation_evidence(
            out_path=generation_dir / f"{case}.json",
            case_id=case,
            plan_file=plan_file,
            plan_json=plan_json,
            steps=steps,
            initialization=main_init,
            freeze_manifest_sha256=phase0_primitives.sha256_json(freeze),
            output_dir=args.out_dir,
            owner_acceptance_ref=args.owner_acceptance_ref,
        )

    inline_eval = args.temp_dir / "eval-inline"
    _evaluation_workspace(inline_init_workspace, inline_eval, args.approved_lock)
    inline_plan = args.out_dir / "unsupported-inline-sg.tfplan"
    inline_json = args.out_dir / "unsupported-inline-sg.plan.json"
    data, steps = _plan_show(
        tofu=args.tofu,
        workspace=inline_eval,
        env=env,
        plan_file=inline_plan,
        plan_json=inline_json,
    )
    manifest["cases"]["unsupported-inline-sg"] = {
        "fixture": "unsupported-inline-sg.plan.json",
        "sha256": hashlib.sha256(data).hexdigest(),
        "format_version": json.loads(data).get("format_version"),
        "steps": steps,
    }
    write_generation_evidence(
        out_path=generation_dir / "unsupported-inline-sg.json",
        case_id="unsupported-inline-sg",
        plan_file=inline_plan,
        plan_json=inline_json,
        steps=steps,
        initialization=inline_init,
        freeze_manifest_sha256=phase0_primitives.sha256_json(freeze),
        output_dir=args.out_dir,
        owner_acceptance_ref=args.owner_acceptance_ref,
    )

    for case in STATE_CASES:
        workspace = args.temp_dir / f"eval-state-{case}"
        _evaluation_workspace(init_workspace, workspace, args.approved_lock)
        shutil.copy2(module_source / "states" / STATE_FILES[case], workspace / "terraform.tfstate")
        _readonly(workspace)
        plan_file = args.out_dir / f"{case}.tfplan"
        plan_json = args.out_dir / f"{case}.plan.json"
        data, steps = _plan_show(
            tofu=args.tofu,
            workspace=workspace,
            env=env,
            plan_file=plan_file,
            plan_json=plan_json,
            var_file=f"cases/{case}.tfvars.json",
        )
        manifest["cases"][case] = {
            "fixture": f"{case}.plan.json",
            "sha256": hashlib.sha256(data).hexdigest(),
            "format_version": json.loads(data).get("format_version"),
            "state_fixture": f"terraform/states/{STATE_FILES[case]}",
            "steps": steps,
        }
        write_generation_evidence(
            out_path=generation_dir / f"{case}.json",
            case_id=case,
            plan_file=plan_file,
            plan_json=plan_json,
            steps=steps,
            initialization=main_init,
            freeze_manifest_sha256=phase0_primitives.sha256_json(freeze),
            output_dir=args.out_dir,
            owner_acceptance_ref=args.owner_acceptance_ref,
        )

    (args.out_dir / "generation-manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
