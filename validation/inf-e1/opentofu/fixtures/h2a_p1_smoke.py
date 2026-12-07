"""H2-A generation-only P1 smoke test (execute only after owner authorization).

Smallest genuine OpenTofu generation path: one compliant P1 base plan, one JSON
conversion, disposable Linux initialization, approved lock preservation, frozen
inputs, measured write/network isolation and a read-only evaluation container.

The writable output mount is a dedicated sibling directory. It contains no
frozen inputs, initialization workspace, toolchain or CLI configuration.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from adapter_ot.phase0_reuse import phase0_primitives
from harness import supervise

from fixtures import container_eval

TOFU_SHA256 = "932936976b1de05f122dd3ead932364280a1078d0cc960345646d3656c9251a6"
PROVIDER_LINUX_SHA256 = "2ede1946c7da024987f949000b07c274f81b387f994ab694f788721f338dd345"
PROVIDER_BINARY_SHA256 = "61f7c36911b0deb184384413a86dbc80ad610689bb2a98ebb0771bf6a65c42dd"
APPROVED_LOCK_SHA256 = "41e79c82cd0223c124ebaeb8b6a5b905b1fcd0bcb2e707db174c2231d8226303"
OVERRIDE_SHA256 = "ae8feae9c1201ff3ac1d96657dfbdb8a709dffee8afcf00b8024b9451223cb32"
SOURCE_MODULE_HASHES = {
    "main.tf": "30bde7cd59aa6ede5008bf3a271ed87026013f8b8961ec77fa83ab6e7c1ae6e0",
    "variables.tf": "346fff0dae818d9b32b563851963777c35cca7df415bbabcde4e6e7954580125",
    "provider.tf": "8949632695b4c90d2c7d90d05e47d2f7217f9590d781a868f3ca29ffd80c2a29",
    "versions.tf": "da168dab1339ca8774f4e6cded93c3182ab5bd5985c82e5d85851f88ace3f693",
    "cases/compliant.tfvars.json": "e0a34bc62ff79ac22b776601363afd5fa984001ededafc6802f50946d4726b4b",
}
CONTAINER_IMAGE = "python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016"
PHASE0_ROOT = Path(__file__).resolve().parents[2] / "phase0"
EXPECTED_ADDRESSES = {
    'aws_vpc_security_group_egress_rule.egress["https_private"]',
    'aws_vpc_security_group_ingress_rule.ingress["postgres_private"]',
    'aws_vpc_security_group_ingress_rule.ingress["ssh_private"]',
}


def _hash(path: Path) -> str:
    return phase0_primitives.sha256_file(path)


def assert_disjoint_mounts(writable: list[Path], readonly: list[Path]) -> None:
    """Fail if any writable host path overlaps any read-only host path."""
    writable_resolved = [Path(path).resolve() for path in writable]
    readonly_resolved = [Path(path).resolve() for path in readonly]
    for write_path in writable_resolved:
        for read_path in readonly_resolved:
            if write_path == read_path or write_path.is_relative_to(read_path) or read_path.is_relative_to(write_path):
                raise ValueError(f"writable mount overlaps read-only mount: {write_path} <-> {read_path}")


def _copy_module(source: Path, target: Path, override: Path, approved_lock: Path) -> None:
    target.mkdir(parents=True)
    for name in ("main.tf", "variables.tf", "provider.tf", "versions.tf"):
        shutil.copy2(source / name, target / name)
    (target / "cases").mkdir()
    shutil.copy2(source / "cases" / "compliant.tfvars.json", target / "cases" / "compliant.tfvars.json")
    shutil.copy2(override, target / "versions_ot_override.tf")
    shutil.copy2(approved_lock, target / ".terraform.lock.hcl")


def _cli_config(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "disable_checkpoint = true\n\n"
        "provider_installation {\n"
        "  filesystem_mirror {\n"
        '    path    = "/mirror"\n'
        '    include = ["registry.terraform.io/hashicorp/aws"]\n'
        "  }\n"
        "}\n",
        encoding="utf-8",
        newline="\n",
    )


def _env() -> dict[str, str]:
    return {
        "TF_CLI_CONFIG_FILE": "/cli/tofu.tfrc",
        "TF_IN_AUTOMATION": "1",
        "CHECKPOINT_DISABLE": "1",
        "TF_INPUT": "0",
        "TMPDIR": "/out/tmp",
    }


def _mounts(tofu_dir: Path, mirror: Path, cli_dir: Path, probe_dir: Path):
    return [
        (tofu_dir, "/opt/tofu", "ro"),
        (mirror, "/mirror", "ro"),
        (cli_dir, "/cli", "ro"),
        (probe_dir, "/probe", "ro"),
    ]


def _write(path: Path, value: Any) -> None:
    phase0_primitives.write_json(path, value)


def _git(repo: Path, *args: str) -> str:
    proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout.strip()


def _verify_repository(repo: Path, expected_revision: str) -> dict[str, str]:
    head = _git(repo, "rev-parse", "HEAD")
    if head != expected_revision:
        raise SystemExit(f"repository HEAD {head} does not match the authorization revision")
    status = _git(repo, "status", "--porcelain", "--untracked-files=all")
    if status:
        raise SystemExit("repository worktree is not clean")
    return {"head": head, "status": status, "clean": "true"}


def _frozen_hashes(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): _hash(path)
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _provider_binary(frozen: Path) -> Path:
    matches = sorted(frozen.rglob("terraform-provider-aws_v6.74.0_x5"))
    if len(matches) != 1:
        raise SystemExit(f"expected one installed provider binary, found {len(matches)}")
    return matches[0]


def _expected_p1(plan: Any) -> dict[str, Any]:
    if not isinstance(plan, dict):
        raise SystemExit("plan JSON is not an object")
    changes = plan.get("resource_changes")
    if not isinstance(changes, list) or len(changes) != 3:
        raise SystemExit("P1 expected exactly three resource changes")
    addresses = set()
    for change in changes:
        if not isinstance(change, dict):
            raise SystemExit("P1 resource change is not an object")
        if change.get("change", {}).get("actions") != ["create"]:
            raise SystemExit("P1 resource change is not a create")
        if change.get("mode") != "managed":
            raise SystemExit("P1 resource change is not managed")
        addresses.add(change.get("address"))
    if addresses != EXPECTED_ADDRESSES:
        raise SystemExit(f"P1 inventory mismatch: {sorted(addresses)}")
    if plan.get("format_version") != "1.2":
        raise SystemExit("P1 format_version is not 1.2")
    if plan.get("terraform_version") != "1.13.11":
        raise SystemExit("P1 producer version is not 1.13.11")
    if plan.get("errored") is not False:
        raise SystemExit("P1 errored is not false")
    if plan.get("resource_drift"):
        raise SystemExit("P1 resource_drift is not empty")
    return {
        "format_version": plan.get("format_version"),
        "terraform_version": plan.get("terraform_version"),
        "errored": plan.get("errored"),
        "resource_changes": len(changes),
        "addresses": sorted(addresses),
        "all_create": True,
        "all_managed": True,
    }


def _write_probe() -> str:
    return (
        "import json,pathlib\n"
        "r={}\n"
        "for p in ['/work/.h2a-write-probe','/cli/.h2a-write-probe','/mirror/.h2a-write-probe']:\n"
        "    try:\n"
        "        pathlib.Path(p).write_text('x')\n"
        "        r[p]='written'\n"
        "    except Exception as exc:\n"
        "        r[p]=type(exc).__name__\n"
        "try:\n"
        "    pathlib.Path('/out/.h2a-write-probe').write_text('x')\n"
        "    r['/out']='written'\n"
        "except Exception as exc:\n"
        "    r['/out']=type(exc).__name__\n"
        "print(json.dumps(r,sort_keys=True))\n"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--docker", default="docker")
    parser.add_argument("--tofu-linux", type=Path, required=True)
    parser.add_argument("--mirror", type=Path, required=True)
    parser.add_argument("--approved-lock", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--implementation-revision", required=True)
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[4])
    parser.add_argument("--module", type=Path, default=PHASE0_ROOT / "terraform")
    parser.add_argument("--override", type=Path, default=Path(__file__).parent / "overrides" / "versions_ot_override.tf")
    parser.add_argument("--netprobe", type=Path, default=PHASE0_ROOT / "harness" / "netprobe.py")
    parser.add_argument("--owner-acceptance-ref", default="MnemeHQ/mneme-enterprise#32")
    args = parser.parse_args(argv)

    if args.out.exists():
        raise SystemExit("output directory must not exist")
    if len(args.implementation_revision) != 40:
        raise SystemExit("implementation revision must be a 40-hex revision")
    repository = _verify_repository(args.repo_root, args.implementation_revision)
    if _hash(args.tofu_linux) != TOFU_SHA256:
        raise SystemExit("Linux OpenTofu binary hash does not match the pin")
    if _hash(args.approved_lock) != APPROVED_LOCK_SHA256:
        raise SystemExit("approved dependency lock hash does not match the pin")
    if _hash(args.override) != OVERRIDE_SHA256:
        raise SystemExit("OpenTofu override hash does not match the pin")
    for relative, expected in SOURCE_MODULE_HASHES.items():
        if _hash(args.module / relative) != expected:
            raise SystemExit(f"source module hash does not match the pin: {relative}")
    provider_zip = args.mirror / "registry.terraform.io" / "hashicorp" / "aws" / "terraform-provider-aws_6.74.0_linux_amd64.zip"
    if _hash(provider_zip) != PROVIDER_LINUX_SHA256:
        raise SystemExit("Linux provider archive hash does not match the pin")

    args.out.mkdir(parents=True)
    workspace = args.out / "workspace"
    frozen = args.out / "frozen"
    output_dir = args.out / "output"
    evidence = args.out / "evidence"
    cli_dir = args.out / "cli"
    (output_dir / "tmp").mkdir(parents=True)
    evidence.mkdir()
    _cli_config(cli_dir / "tofu.tfrc")
    _copy_module(args.module, workspace, args.override, args.approved_lock)
    tofu_dir = args.tofu_linux.parent
    probe_dir = args.netprobe.parent
    env = _env()
    mounts = _mounts(tofu_dir, args.mirror, cli_dir, probe_dir)
    commands: list[list[str]] = []

    def run(name: str, command: list[str], *, workspace_path: Path, mode: str, network: str, read_only: bool, stdout: Path, stderr: Path):
        container = container_eval.build_argv(
            docker=args.docker,
            image=CONTAINER_IMAGE,
            command=command,
            workspace=workspace_path,
            output=output_dir,
            workspace_mode=mode,
            extra_mounts=mounts,
            env=env,
            network=network,
            read_only_rootfs=read_only,
        )
        commands.append(container)
        step = supervise.run_step(name, container, cwd=args.out, timeout_seconds=300, stdout_path=stdout, stderr_path=stderr)
        _write(evidence / f"{name}.step.json", step.as_dict())
        return step

    assert_disjoint_mounts([output_dir], [frozen, cli_dir, args.mirror, tofu_dir, probe_dir])
    assert_disjoint_mounts([workspace], [args.mirror, tofu_dir, cli_dir, probe_dir])

    run(
        "positive-control",
        ["python3", "/probe/netprobe.py"],
        workspace_path=workspace,
        mode="ro",
        network="bridge",
        read_only=True,
        stdout=evidence / "positive-control.json",
        stderr=evidence / "positive-control.stderr.txt",
    )
    positive_result = json.loads((evidence / "positive-control.json").read_text(encoding="utf-8"))
    if positive_result.get("dns") != "resolved" or positive_result.get("tcp") != "connected":
        raise SystemExit("positive control did not observe reachability")

    lock = workspace / ".terraform.lock.hcl"
    pre_lock = _hash(lock)
    init = run(
        "init",
        ["/opt/tofu/tofu", "-chdir=/work", "init", "-input=false", "-no-color"],
        workspace_path=workspace,
        mode="rw",
        network="none",
        read_only=True,
        stdout=evidence / "init.stdout.txt",
        stderr=evidence / "init.stderr.txt",
    )
    if init.exit_code != 0:
        raise SystemExit("initialization failed")
    post_lock = _hash(lock)
    if pre_lock != post_lock or post_lock != APPROVED_LOCK_SHA256:
        raise SystemExit("initialization did not preserve the approved dependency lock")

    shutil.copytree(workspace, frozen)
    files = [
        {"path": path.relative_to(frozen).as_posix(), "bytes": path.stat().st_size, "sha256": _hash(path)}
        for path in sorted(frozen.rglob("*"))
        if path.is_file()
    ]
    freeze = {
        "schema": "mneme.inf-e1.opentofu.h2a-frozen-inputs/v0",
        "case_id": "P1",
        "workspace": "frozen",
        "lock_before_sha256": pre_lock,
        "lock_after_sha256": post_lock,
        "approved_lock_sha256": APPROVED_LOCK_SHA256,
        "files": files,
        "read_only_mount": True,
        "init_executed_during_evaluation": False,
    }
    _write(evidence / "freeze-manifest.json", freeze)
    before_hashes = _frozen_hashes(frozen)
    provider_before = _hash(_provider_binary(frozen))
    if provider_before != PROVIDER_BINARY_SHA256:
        raise SystemExit("installed provider binary hash does not match the pin")

    run(
        "negative-control",
        ["python3", "/probe/netprobe.py"],
        workspace_path=frozen,
        mode="ro",
        network="none",
        read_only=True,
        stdout=evidence / "negative-control.json",
        stderr=evidence / "negative-control.stderr.txt",
    )
    negative_result = json.loads((evidence / "negative-control.json").read_text(encoding="utf-8"))
    if negative_result.get("blocked") is not True:
        raise SystemExit("negative isolation probe did not show blocked DNS/TCP")

    run(
        "write-probe",
        ["python3", "-c", _write_probe()],
        workspace_path=frozen,
        mode="ro",
        network="none",
        read_only=True,
        stdout=evidence / "write-probe.json",
        stderr=evidence / "write-probe.stderr.txt",
    )
    write_result = json.loads((evidence / "write-probe.json").read_text(encoding="utf-8"))
    for path in ("/work/.h2a-write-probe", "/cli/.h2a-write-probe", "/mirror/.h2a-write-probe"):
        if write_result.get(path) == "written":
            raise SystemExit(f"read-only mount accepted a write: {path}")
    if write_result.get("/out") != "written":
        raise SystemExit("designated output directory did not accept a write")
    (output_dir / ".h2a-write-probe").unlink(missing_ok=True)

    plan_json, steps = container_eval.run_plan_show(
        docker=args.docker,
        image=CONTAINER_IMAGE,
        tofu="/opt/tofu/tofu",
        workspace=frozen,
        output=output_dir,
        plan_name="plan.tfplan",
        json_name="plan.json",
        var_file="/work/cases/compliant.tfvars.json",
        extra_mounts=mounts,
        env=env,
    )
    plan_file = output_dir / "plan.tfplan"
    plan_json_path = output_dir / "plan.json"
    after_hashes = _frozen_hashes(frozen)
    if before_hashes != after_hashes:
        raise SystemExit("frozen inputs changed during evaluation")
    provider_after = _hash(_provider_binary(frozen))
    if provider_after != PROVIDER_BINARY_SHA256:
        raise SystemExit("installed provider binary changed during evaluation")
    parsed = json.loads(plan_json)
    expected_p1 = _expected_p1(parsed)

    evidence_doc = {
        "schema": "mneme.inf-e1.opentofu.h2a-generation-smoke/v0",
        "status": "generated_not_evaluated",
        "case_id": "P1",
        "implementation_revision": args.implementation_revision,
        "owner_acceptance_ref": args.owner_acceptance_ref,
        "container_image": CONTAINER_IMAGE,
        "network_mode": "none",
        "read_only_rootfs": True,
        "mounts": {
            "writable": [str(output_dir)],
            "read_only": [str(frozen), str(cli_dir), str(args.mirror), str(tofu_dir), str(probe_dir)],
            "disjoint": True,
        },
        "repository": repository,
        "commands": commands,
        "initialization": {
            "exit_code": init.exit_code,
            "signal": init.signal,
            "lock_before_sha256": pre_lock,
            "lock_after_sha256": post_lock,
            "lock_equal": pre_lock == post_lock,
            "approved_lock_sha256": APPROVED_LOCK_SHA256,
        },
        "isolation": {
            "positive_control": positive_result,
            "negative_control": negative_result,
        },
        "writes": {
            "probe": write_result,
            "frozen_inputs_rejected": all(write_result.get(path) != "written" for path in ("/work/.h2a-write-probe", "/cli/.h2a-write-probe", "/mirror/.h2a-write-probe")),
            "output_write_succeeded": write_result.get("/out") == "written",
        },
        "frozen_inputs": {
            "manifest_sha256": _hash(evidence / "freeze-manifest.json"),
            "files": len(files),
            "before_sha256": before_hashes,
            "after_sha256": after_hashes,
            "unchanged": before_hashes == after_hashes,
            "provider_binary_sha256_before": provider_before,
            "provider_binary_sha256_after": provider_after,
        },
        "evaluation": {
            "init_executed": False,
            "plan_argv": steps["plan"]["argv"],
            "plan_file_sha256": _hash(plan_file),
            "show_argv": steps["show"]["argv"],
            "show_stdout_sha256": _hash(plan_json_path),
            "plan_json_sha256": _hash(plan_json_path),
            "plan_json_source": "show_stdout",
            "conversion_no_rerun": True,
        },
        "expected_p1": expected_p1,
        "toolchain": {
            "tofu_sha256": TOFU_SHA256,
            "provider_linux_sha256": PROVIDER_LINUX_SHA256,
            "provider_binary_sha256": PROVIDER_BINARY_SHA256,
            "approved_lock_sha256": APPROVED_LOCK_SHA256,
            "override_sha256": OVERRIDE_SHA256,
            "source_module_sha256": SOURCE_MODULE_HASHES,
            "container_image": CONTAINER_IMAGE,
        },
        "non_claims": [
            "no OPA evaluation",
            "no matrix execution",
            "no regression execution",
            "no PASS classification",
            "no relevant_enforcement_observed",
        ],
    }
    _write(evidence / "h2a-p1-smoke.json", evidence_doc)
    print(json.dumps(evidence_doc, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
