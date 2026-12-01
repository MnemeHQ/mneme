"""Run a pinned OPA evaluation and capture a direct execution record.

This is the Phase 0 harness. It does not execute Terraform. It captures the OPA
invocation directly; a separate adapter validates coverage and evidence.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

TRUST_ASSUMPTION = "harness_local_not_independently_authenticated"


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def policy_digest(policy_dir: Path) -> str:
    """SHA-256 over sorted relative paths and exact .rego source bytes."""
    digest = hashlib.sha256()
    paths = sorted(p for p in policy_dir.rglob("*") if p.is_file() and p.suffix == ".rego")
    for path in paths:
        rel = path.relative_to(policy_dir).as_posix()
        digest.update(rel.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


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
    drop = {"PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "PYTHONUSERBASE", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN", "AWS_PROFILE"}
    return {k: v for k, v in os.environ.items() if k.upper() not in drop}


def run(
    *,
    opa: Path,
    policy_dir: Path,
    exclusions: Path,
    plan: Path,
    entrypoint: str,
    output_dir: Path,
    timeout_s: float = 120.0,
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=False)
    input_hash = sha256_file(plan)
    policy_hash = sha256_file(policy_dir / "inf_e1.rego")
    policy_bundle_hash = policy_digest(policy_dir)
    opa_hash = sha256_file(opa)
    argv = [
        str(opa), "eval", "--format=json", "--data", str(policy_dir),
        "--data", str(exclusions), "--input", str(plan), entrypoint,
    ]
    started = utc_now()
    try:
        proc = subprocess.run(
            argv,
            cwd=str(output_dir),
            env=clean_env(),
            capture_output=True,
            timeout=timeout_s,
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
        "harness_sha256": sha256_file(Path(__file__).resolve()),
        "argv": argv,
        "cwd": str(output_dir),
        "input_path": str(plan),
        "input_sha256_before": input_hash,
        "policy_bundle_path": str(policy_dir),
        "policy_bundle_sha256_before": policy_bundle_hash,
        "policy_entrypoint_sha256": policy_hash,
        "opa_path": str(opa),
        "opa_sha256": opa_hash,
        "entrypoint": entrypoint,
        "started_at": started,
        "finished_at": finished,
        "exit_code": exit_code,
        "signal": signal,
        "stdout_sha256": sha256_bytes(stdout),
        "stdout_bytes": len(stdout),
        "stderr_sha256": sha256_bytes(stderr),
        "stderr_bytes": len(stderr),
        "decision_sha256": sha256_bytes(canonical_json(decision).encode("utf-8")) if decision is not None else None,
        "decision_error": decision_error,
        "network_isolation": "not_enforced_by_harness",
    }
    (output_dir / "stdout.txt").write_bytes(stdout)
    (output_dir / "stderr.txt").write_bytes(stderr)
    (output_dir / "execution.json").write_text(json.dumps(execution, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    if decision is not None:
        (output_dir / "decision.json").write_text(json.dumps(decision, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return execution


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--opa", type=Path, required=True)
    ap.add_argument("--policy", type=Path, required=True)
    ap.add_argument("--exclusions", type=Path, required=True)
    ap.add_argument("--input", type=Path, required=True)
    ap.add_argument("--entrypoint", required=True)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--timeout", type=float, default=120.0)
    args = ap.parse_args(argv)
    execution = run(
        opa=args.opa,
        policy_dir=args.policy,
        exclusions=args.exclusions,
        plan=args.input,
        entrypoint=args.entrypoint,
        output_dir=args.output,
        timeout_s=args.timeout,
    )
    print(json.dumps({"capture": execution["capture"], "exit_code": execution["exit_code"], "decision_sha256": execution["decision_sha256"]}))
    return 0 if execution["exit_code"] == 0 and execution["decision_sha256"] else 1


if __name__ == "__main__":
    sys.exit(main())
