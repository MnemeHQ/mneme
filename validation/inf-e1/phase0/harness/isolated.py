"""Run the Phase 0 matrix inside a measured ``docker --network none`` container.

Native Windows execution cannot enforce OS-level network isolation. This wrapper
independently verifies the clean repository revision, creates a read-only
snapshot from that exact revision, starts the matrix inside a no-network
container from the snapshot, and measures that DNS and TCP are blocked.

The owner approval is mounted separately from the implementation snapshot so
that approving a revision does not require embedding the approval inside the
same commit. Final mode fails closed on a missing/mismatched revision, a dirty
source tree, a snapshot mismatch, a missing owner approval or a failed network
probe.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parents[2]
TOOLCHAIN_LOCK = ROOT / "toolchain.lock.json"
CONFIG_LOCK = ROOT / "experiment.lock.json"

if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from adapter.revision import create_snapshot, verify_repository_revision


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def utc_now() -> str:
    return (
        dt.datetime.now(dt.UTC)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )


def docker(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], capture_output=True, text=True, check=check)


def block(reason: str, **extra) -> int:
    print(json.dumps({"blocked": True, "reason": reason, **extra}, indent=2))
    return 2


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--development", action="store_true")
    mode.add_argument("--final", action="store_true")
    ap.add_argument("--opa-linux", type=Path, required=True)
    ap.add_argument("--terraform", type=Path)
    ap.add_argument("--provider-zip", type=Path)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--expected-revision")
    ap.add_argument("--owner-approval", type=Path)
    ap.add_argument("--control-probe", action="store_true")
    args = ap.parse_args(argv)

    toolchain = load_json(TOOLCHAIN_LOCK)
    config = load_json(CONFIG_LOCK)
    expected_opa = toolchain.get("opa", {}).get("linux_amd64", {}).get("sha256")
    expected_image = config.get("isolation", {}).get("container_image")
    if not expected_opa or not expected_image:
        return block("isolation tools are not pinned")
    if not args.opa_linux.is_file():
        return block("Linux OPA binary is missing", path=str(args.opa_linux))
    actual_opa = hashlib.sha256(args.opa_linux.read_bytes()).hexdigest()
    if actual_opa != expected_opa:
        return block(
            "Linux OPA binary hash does not match the approved toolchain lock",
            expected=expected_opa,
            actual=actual_opa,
        )

    if args.terraform is not None:
        expected_terraform = toolchain.get("terraform", {}).get("binary_sha256")
        actual_terraform = hashlib.sha256(args.terraform.read_bytes()).hexdigest()
        if actual_terraform != expected_terraform:
            return block(
                "Terraform binary hash does not match the approved toolchain lock",
                expected=expected_terraform,
                actual=actual_terraform,
            )
    if args.provider_zip is not None:
        expected_provider = toolchain.get("aws_provider", {}).get("sha256")
        actual_provider = hashlib.sha256(args.provider_zip.read_bytes()).hexdigest()
        if actual_provider != expected_provider:
            return block(
                "AWS provider archive hash does not match the approved toolchain lock",
                expected=expected_provider,
                actual=actual_provider,
            )

    if args.final:
        if not args.expected_revision:
            return block("a final run requires --expected-revision")
        if args.owner_approval is None:
            return block("a final run requires --owner-approval")

    repository = None
    snapshot_record = None
    snapshot_dir = None
    exec_root = ROOT
    if args.expected_revision:
        repository = verify_repository_revision(REPO_ROOT, args.expected_revision)
        if not repository.valid:
            if args.final:
                return block(
                    "clean repository revision verification failed",
                    repository=repository.as_dict(),
                )
        else:
            snapshot_dir = Path(tempfile.mkdtemp(prefix="inf-e1-snapshot-"))
            exec_root = snapshot_dir / "validation" / "inf-e1" / "phase0"
            try:
                snapshot_record = create_snapshot(
                    repo_root=REPO_ROOT,
                    revision=args.expected_revision,
                    destination=snapshot_dir,
                    snapshot_path=exec_root,
                )
            except (OSError, RuntimeError, ValueError) as exc:
                if snapshot_dir is not None:
                    shutil.rmtree(snapshot_dir, ignore_errors=True)
                return block("read-only execution snapshot could not be created", detail=str(exc))
    elif args.final:
        return block("a final run requires --expected-revision")

    approval_mount: list[str] = []
    approval_arg = ""
    if args.owner_approval is not None:
        approval_path = args.owner_approval.resolve()
        try:
            inside = approval_path.is_relative_to(ROOT.resolve()) or (
                snapshot_dir is not None
                and approval_path.is_relative_to(snapshot_dir.resolve())
            )
        except OSError:
            inside = False
        if inside:
            if snapshot_dir is not None:
                shutil.rmtree(snapshot_dir, ignore_errors=True)
            return block(
                "owner approval evidence must be outside the implementation snapshot"
            )
        approval_mount = ["-v", f"{approval_path}:/approval/owner-approval.json:ro"]
        approval_arg = "--owner-approval /approval/owner-approval.json "

    try:
        docker("info", "--format", "{{.OSType}}")
    except (OSError, subprocess.CalledProcessError) as exc:
        if snapshot_dir is not None:
            shutil.rmtree(snapshot_dir, ignore_errors=True)
        return block(
            "docker is unavailable; OS-level network isolation cannot be enforced",
            detail=str(exc),
        )

    args.output.mkdir(parents=True, exist_ok=True)
    revision_arg = ""
    if snapshot_record is not None:
        revision_path = args.output / "revision.json"
        revision_path.write_text(
            json.dumps(snapshot_record, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        revision_arg = (
            "--revision-record /out/revision.json "
            f"--expected-revision {snapshot_record['revision']} "
        )

    probe_cmd = [
        "run",
        "--rm",
        "--network",
        "none",
        "-v",
        f"{exec_root}:/experiment:ro",
        expected_image,
        "python",
        "/experiment/harness/netprobe.py",
    ]
    probe = subprocess.run(["docker", *probe_cmd], capture_output=True, text=True, check=False)
    if probe.returncode != 0:
        if snapshot_dir is not None:
            shutil.rmtree(snapshot_dir, ignore_errors=True)
        return block(
            "the isolated container did not prove DNS/TCP blocking",
            stdout=probe.stdout,
            stderr=probe.stderr,
        )
    try:
        probe_result = json.loads(probe.stdout)
    except ValueError:
        if snapshot_dir is not None:
            shutil.rmtree(snapshot_dir, ignore_errors=True)
        return block("the isolation probe returned non-JSON output", stdout=probe.stdout)
    if not probe_result.get("blocked"):
        if snapshot_dir is not None:
            shutil.rmtree(snapshot_dir, ignore_errors=True)
        return block(
            "the isolated container had network reachability",
            probe=probe_result,
        )

    control = None
    if args.control_probe:
        control_run = subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "--network",
                "bridge",
                "-v",
                f"{exec_root}:/experiment:ro",
                expected_image,
                "python",
                "/experiment/harness/netprobe.py",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        try:
            control = json.loads(control_run.stdout)
        except ValueError:
            control = {"stdout": control_run.stdout, "stderr": control_run.stderr}

    isolation = {
        "mode": "docker_network_none",
        "network_mode": "none",
        "verified": True,
        "container_image": expected_image,
        "opa_linux_amd64_sha256": actual_opa,
        "probe": probe_result,
        "control_probe": control,
        "measured_at": utc_now(),
        "runtime": "docker",
        "execution_snapshot": str(exec_root),
        "execution_snapshot_sha256": (
            snapshot_record["snapshot_sha256"] if snapshot_record else None
        ),
        "implementation_revision": (
            snapshot_record["revision"] if snapshot_record else None
        ),
    }
    isolation_path = args.output / "isolation.json"
    isolation_path.write_text(
        json.dumps(isolation, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    extra_mounts: list[str] = []
    extra_matrix_args = ""
    if args.terraform is not None:
        extra_mounts.extend(["-v", f"{args.terraform}:/opt/terraform.exe:ro"])
        extra_matrix_args += "--terraform /opt/terraform.exe "
    if args.provider_zip is not None:
        extra_mounts.extend(["-v", f"{args.provider_zip}:/opt/provider.zip:ro"])
        extra_matrix_args += "--provider-zip /opt/provider.zip "

    matrix_args = [
        "run",
        "--rm",
        "--network",
        "none",
        "-v",
        f"{exec_root}:/experiment:ro",
        "-v",
        f"{args.output}:/out",
        "-v",
        f"{args.opa_linux}:/opt/opa-src:ro",
        *extra_mounts,
        *approval_mount,
        "-e",
        "PYTHONDONTWRITEBYTECODE=1",
        expected_image,
        "sh",
        "-c",
        "cp /opt/opa-src /tmp/opa && chmod 0755 /tmp/opa && "
        "python /experiment/run_matrix.py "
        f"--{'final' if args.final else 'development'} "
        "--opa /tmp/opa --output /out --isolation-record /out/isolation.json "
        "--require-isolation "
        + revision_arg
        + approval_arg
        + extra_matrix_args,
    ]
    try:
        result = subprocess.run(["docker", *matrix_args], text=True, check=False)
    finally:
        if snapshot_dir is not None:
            shutil.rmtree(snapshot_dir, ignore_errors=True)
    if result.returncode != 0:
        return block(
            "matrix container exited non-zero",
            exit_code=result.returncode,
            isolation=isolation,
        ) if result.returncode == 2 else result.returncode
    summary_path = args.output / "summary.json"
    if not summary_path.is_file():
        return block("matrix did not write summary.json")
    summary = load_json(summary_path)
    print(json.dumps({
        "phase0_pass": summary.get("phase0_pass"),
        "passed": summary.get("passed"),
        "final_eligible": summary.get("final_eligible"),
        "isolation": isolation,
        "summary": str(summary_path),
    }, indent=2, sort_keys=True))
    return 0 if summary.get("passed") else 1


if __name__ == "__main__":
    sys.exit(main())
