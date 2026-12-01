"""Run a pinned OPA evaluation and capture a direct execution record.

This is the Phase 0 harness. It does not execute Terraform. It captures the OPA
invocation directly; a separate adapter validates coverage and evidence.

The harness refuses to start OPA when the binary hash, policy digest or
capabilities hash does not match the approved lock. A missing, undefined or
malformed decision is recorded as a capture failure, never promoted to PASS.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from adapter.integrity import opa_expected_sha256
from adapter.primitives import (
    canonical_json,
    is_digest,
    load_json,
    policy_bundle_digest,
    sha256_bytes,
    sha256_file,
)

TRUST_ASSUMPTION = "harness_local_not_independently_authenticated"


class HarnessViolation(RuntimeError):
    """Raised when an approved input does not match before execution."""


def utc_now() -> str:
    now = dt.datetime.now(dt.UTC).timestamp()
    return (
        dt.datetime.fromtimestamp(now, dt.UTC)
        .isoformat(timespec="microseconds")
        .replace("+00:00", "Z")
    )


def extract_decision(stdout: bytes) -> Any:
    payload = json.loads(stdout.decode("utf-8"))
    result = payload.get("result")
    if not isinstance(result, list) or len(result) != 1:
        raise ValueError("OPA output must contain exactly one result")
    expressions = result[0].get("expressions")
    if not isinstance(expressions, list) or len(expressions) != 1:
        raise ValueError("OPA output must contain exactly one expression")
    return expressions[0].get("value")


def clean_env() -> dict[str, str]:
    drop = {
        "PYTHONPATH",
        "PYTHONHOME",
        "PYTHONSTARTUP",
        "PYTHONUSERBASE",
        "AWS_ACCESS_KEY_ID",
        "AWS_SECRET_ACCESS_KEY",
        "AWS_SESSION_TOKEN",
        "AWS_PROFILE",
    }
    return {k: v for k, v in os.environ.items() if k.upper() not in drop}


def policy_sources(policy_dir: Path) -> list[Path]:
    return sorted(
        p for p in Path(policy_dir).rglob("*") if p.is_file() and p.suffix == ".rego"
    )


def invocation_argv(
    *,
    opa: Path,
    policy_dir: Path,
    exclusions: Path,
    capabilities: Path,
    plan: Path,
    entrypoint: str,
) -> list[str]:
    argv = [
        str(opa),
        "eval",
        "--format=json",
        "--capabilities",
        str(capabilities),
    ]
    for source in policy_sources(policy_dir):
        argv.extend(["--data", str(source)])
    argv.extend(["--data", str(exclusions), "--input", str(plan), entrypoint])
    return argv


def run(
    *,
    opa: Path,
    policy_dir: Path,
    exclusions: Path,
    capabilities: Path,
    plan: Path,
    entrypoint: str,
    entrypoint_source: Path,
    output_dir: Path,
    expected_opa_sha256: str,
    expected_policy_digest: str,
    expected_capabilities_sha256: str,
    expected_exclusions_sha256: str,
    isolation: dict[str, Any],
    timeout_s: float = 120.0,
    harness_path: Path | None = None,
) -> dict[str, Any]:
    opa = Path(opa).resolve()
    policy_dir = Path(policy_dir).resolve()
    exclusions = Path(exclusions).resolve()
    capabilities = Path(capabilities).resolve()
    plan = Path(plan).resolve()
    entrypoint_source = Path(entrypoint_source).resolve()
    output_dir = Path(output_dir).resolve()
    harness_path = (
        Path(harness_path).resolve()
        if harness_path is not None
        else Path(__file__).resolve()
    )

    if not is_digest(expected_opa_sha256):
        raise HarnessViolation("approved OPA hash is missing or malformed")
    if not is_digest(expected_policy_digest):
        raise HarnessViolation("approved policy digest is missing or malformed")
    if not is_digest(expected_capabilities_sha256):
        raise HarnessViolation("approved capabilities hash is missing or malformed")
    if not is_digest(expected_exclusions_sha256):
        raise HarnessViolation("approved exclusions hash is missing or malformed")
    actual_opa = sha256_file(opa)
    if actual_opa != expected_opa_sha256:
        raise HarnessViolation("OPA binary hash does not match the approved toolchain lock")
    actual_policy = policy_bundle_digest(policy_dir)
    if actual_policy != expected_policy_digest:
        raise HarnessViolation("policy bundle digest does not match the approved digest")
    actual_capabilities = sha256_file(capabilities)
    if actual_capabilities != expected_capabilities_sha256:
        raise HarnessViolation("capabilities hash does not match the approved config lock")
    actual_exclusions = sha256_file(exclusions)
    if actual_exclusions != expected_exclusions_sha256:
        raise HarnessViolation("exclusions hash does not match the approved config lock")

    output_dir.mkdir(parents=True, exist_ok=False)
    input_hash = sha256_file(plan)
    entrypoint_hash = sha256_file(entrypoint_source)
    argv = invocation_argv(
        opa=opa,
        policy_dir=policy_dir,
        exclusions=exclusions,
        capabilities=capabilities,
        plan=plan,
        entrypoint=entrypoint,
    )
    started = utc_now()
    try:
        proc = subprocess.run(
            argv,
            cwd=str(output_dir),
            env=clean_env(),
            capture_output=True,
            timeout=timeout_s,
            check=False,
        )
        exit_code = proc.returncode
        stdout = proc.stdout
        stderr = proc.stderr
        signal = None
    except subprocess.TimeoutExpired as exc:
        exit_code = None
        stdout = exc.stdout or b""
        stderr = exc.stderr or b""
        signal = "timeout"
    finished = utc_now()
    decision = None
    decision_error = None
    if exit_code == 0:
        try:
            decision = extract_decision(stdout)
        except (ValueError, json.JSONDecodeError) as exc:
            decision_error = str(exc)
    execution = {
        "capture": "direct",
        "trust_assumption": TRUST_ASSUMPTION,
        "harness_sha256": sha256_file(harness_path),
        "argv": argv,
        "cwd": str(output_dir),
        "input_path": str(plan),
        "input_sha256_before": input_hash,
        "policy_bundle_path": str(policy_dir),
        "policy_bundle_sha256_before": actual_policy,
        "policy_entrypoint_sha256": entrypoint_hash,
        "capabilities_sha256": actual_capabilities,
        "exclusions_sha256": actual_exclusions,
        "opa_path": str(opa),
        "opa_sha256": actual_opa,
        "entrypoint": entrypoint,
        "started_at": started,
        "finished_at": finished,
        "exit_code": exit_code,
        "signal": signal,
        "stdout_sha256": sha256_bytes(stdout),
        "stdout_bytes": len(stdout),
        "stderr_sha256": sha256_bytes(stderr),
        "stderr_bytes": len(stderr),
        "decision_sha256": (
            sha256_bytes(canonical_json(decision).encode("utf-8"))
            if decision is not None
            else None
        ),
        "decision_error": decision_error,
        "network_isolation": isolation.get("mode", "unverified"),
        "isolation_verified": isolation.get("verified") is True,
        "isolation_probe": isolation.get("probe", {}),
        "container_image": isolation.get("container_image"),
    }
    (output_dir / "stdout.txt").write_bytes(stdout)
    (output_dir / "stderr.txt").write_bytes(stderr)
    (output_dir / "execution.json").write_text(
        json.dumps(execution, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    if decision is not None:
        (output_dir / "decision.json").write_text(
            json.dumps(decision, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
            newline="\n",
        )
    return execution


def platform_key() -> str:
    if sys.platform.startswith("win"):
        return "windows_amd64"
    if sys.platform.startswith("linux"):
        return "linux_amd64"
    return "unknown"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--opa", type=Path, required=True)
    ap.add_argument("--policy", type=Path, required=True)
    ap.add_argument("--exclusions", type=Path, required=True)
    ap.add_argument("--capabilities", type=Path, required=True)
    ap.add_argument("--entrypoint-source", type=Path, required=True)
    ap.add_argument("--input", type=Path, required=True)
    ap.add_argument("--entrypoint", required=True)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--toolchain-lock", type=Path, required=True)
    ap.add_argument("--config-lock", type=Path, required=True)
    ap.add_argument("--isolation-record", type=Path)
    ap.add_argument("--timeout", type=float, default=120.0)
    args = ap.parse_args(argv)

    toolchain_lock = load_json(args.toolchain_lock)
    config_lock = load_json(args.config_lock)
    expected_opa = opa_expected_sha256(toolchain_lock, platform_key())
    if expected_opa is None:
        raise SystemExit(f"no approved OPA hash for platform {platform_key()!r}")
    isolation = (
        load_json(args.isolation_record)
        if args.isolation_record is not None
        else {
            "mode": "native_unverified",
            "verified": False,
            "probe": {},
            "container_image": None,
        }
    )
    execution = run(
        opa=args.opa,
        policy_dir=args.policy,
        exclusions=args.exclusions,
        capabilities=args.capabilities,
        plan=args.input,
        entrypoint=args.entrypoint,
        entrypoint_source=args.entrypoint_source,
        output_dir=args.output,
        expected_opa_sha256=expected_opa,
        expected_policy_digest=config_lock["policy_bundle_sha256"],
        expected_capabilities_sha256=config_lock["capabilities_sha256"],
        expected_exclusions_sha256=config_lock["exclusions_sha256"],
        isolation=isolation,
        timeout_s=args.timeout,
    )
    print(json.dumps({
        "capture": execution["capture"],
        "exit_code": execution["exit_code"],
        "decision_sha256": execution["decision_sha256"],
    }))
    return 0 if execution["exit_code"] == 0 and execution["decision_sha256"] else 1


if __name__ == "__main__":
    sys.exit(main())
