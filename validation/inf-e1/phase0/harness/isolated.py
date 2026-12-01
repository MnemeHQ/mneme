"""Run the Phase 0 matrix inside a measured ``docker --network none`` container.

Native Windows execution cannot enforce OS-level network isolation. This wrapper
starts the pinned linux/amd64 OPA and the matrix runner in a container with no
network interface, measures that DNS and TCP are both blocked, and writes the
isolation record consumed by the matrix. Final mode refuses to start unless the
container probe and the approved toolchain hashes are verified.

The container image and Linux OPA binary are pinned in the toolchain/config
locks. The experiment still does not execute Terraform, apply changes, call a
cloud API or merge anything.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLCHAIN_LOCK = ROOT / "toolchain.lock.json"
CONFIG_LOCK = ROOT / "experiment.lock.json"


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


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--development", action="store_true")
    mode.add_argument("--final", action="store_true")
    ap.add_argument("--opa-linux", type=Path, required=True)
    ap.add_argument("--terraform", type=Path)
    ap.add_argument("--provider-zip", type=Path)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--expected-head")
    ap.add_argument("--control-probe", action="store_true")
    args = ap.parse_args(argv)

    toolchain = load_json(TOOLCHAIN_LOCK)
    config = load_json(CONFIG_LOCK)
    expected_opa = toolchain.get("opa", {}).get("linux_amd64", {}).get("sha256")
    expected_image = config.get("isolation", {}).get("container_image")
    if not expected_opa or not expected_image:
        print(json.dumps({"blocked": True, "reason": "isolation tools are not pinned"}))
        return 2
    if not args.opa_linux.is_file():
        print(json.dumps({
            "blocked": True,
            "reason": "Linux OPA binary is missing",
            "path": str(args.opa_linux),
        }))
        return 2
    actual_opa = hashlib.sha256(args.opa_linux.read_bytes()).hexdigest()
    if actual_opa != expected_opa:
        print(json.dumps({
            "blocked": True,
            "reason": "Linux OPA binary hash does not match the approved toolchain lock",
            "expected": expected_opa,
            "actual": actual_opa,
        }))
        return 2

    if args.terraform is not None:
        expected_terraform = toolchain.get("terraform", {}).get("binary_sha256")
        actual_terraform = hashlib.sha256(args.terraform.read_bytes()).hexdigest()
        if actual_terraform != expected_terraform:
            print(json.dumps({
                "blocked": True,
                "reason": "Terraform binary hash does not match the approved toolchain lock",
                "expected": expected_terraform,
                "actual": actual_terraform,
            }))
            return 2
    if args.provider_zip is not None:
        expected_provider = toolchain.get("aws_provider", {}).get("sha256")
        actual_provider = hashlib.sha256(args.provider_zip.read_bytes()).hexdigest()
        if actual_provider != expected_provider:
            print(json.dumps({
                "blocked": True,
                "reason": "AWS provider archive hash does not match the approved toolchain lock",
                "expected": expected_provider,
                "actual": actual_provider,
            }))
            return 2

    try:
        docker("info", "--format", "{{.OSType}}")
    except (OSError, subprocess.CalledProcessError) as exc:
        print(json.dumps({
            "blocked": True,
            "reason": "docker is unavailable; OS-level network isolation cannot be enforced",
            "detail": str(exc),
        }))
        return 2

    args.output.mkdir(parents=True, exist_ok=True)
    probe_cmd = [
        "run",
        "--rm",
        "--network",
        "none",
        "-v",
        f"{ROOT}:/experiment:ro",
        expected_image,
        "python",
        "/experiment/harness/netprobe.py",
    ]
    probe = subprocess.run(["docker", *probe_cmd], capture_output=True, text=True, check=False)
    if probe.returncode != 0:
        print(json.dumps({
            "blocked": True,
            "reason": "the isolated container did not prove DNS/TCP blocking",
            "stdout": probe.stdout,
            "stderr": probe.stderr,
        }))
        return 2
    try:
        probe_result = json.loads(probe.stdout)
    except ValueError:
        print(json.dumps({
            "blocked": True,
            "reason": "the isolation probe returned non-JSON output",
            "stdout": probe.stdout,
        }))
        return 2
    if not probe_result.get("blocked"):
        print(json.dumps({
            "blocked": True,
            "reason": "the isolated container had network reachability",
            "probe": probe_result,
        }))
        return 2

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
                f"{ROOT}:/experiment:ro",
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
        f"{ROOT}:/experiment:ro",
        "-v",
        f"{args.output}:/out",
        "-v",
        f"{args.opa_linux}:/opt/opa-src:ro",
        *extra_mounts,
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
        + extra_matrix_args
        + (f"--expected-head {args.expected_head} " if args.expected_head else ""),
    ]
    result = subprocess.run(["docker", *matrix_args], text=True, check=False)
    if result.returncode != 0:
        print(json.dumps({
            "blocked": result.returncode == 2,
            "reason": "matrix container exited non-zero",
            "exit_code": result.returncode,
            "isolation": isolation,
        }, indent=2))
        return result.returncode
    summary_path = args.output / "summary.json"
    if not summary_path.is_file():
        print(json.dumps({"blocked": True, "reason": "matrix did not write summary.json"}))
        return 2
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
