"""Experiment-local supervising runner.

The supervisor is the outer process that directly captures every child step,
including the verifier. It never asks the verifier to attest its own exit code.
"""
from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from adapter_ot.phase0_reuse import phase0_primitives


def utc_now() -> str:
    return (
        dt.datetime.now(dt.UTC)
        .isoformat(timespec="microseconds")
        .replace("+00:00", "Z")
    )


@dataclass(frozen=True)
class Step:
    name: str
    argv: list[str]
    cwd: str
    started_at: str
    finished_at: str
    exit_code: int | None
    signal: str | None
    stdout_sha256: str
    stderr_sha256: str
    timeout_seconds: float | None = None
    stdout_bytes: int = 0
    stderr_bytes: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "argv": list(self.argv),
            "cwd": self.cwd,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "exit_code": self.exit_code,
            "signal": self.signal,
            "stdout_sha256": self.stdout_sha256,
            "stderr_sha256": self.stderr_sha256,
            "timeout_seconds": self.timeout_seconds,
        }


def _signal_of(returncode: int) -> str | None:
    if returncode < 0:
        return f"signal:{-returncode}"
    return None


def run_step(
    name: str,
    argv: list[str],
    *,
    cwd: Path,
    timeout_seconds: float | None = None,
    stdout_path: Path | None = None,
    stderr_path: Path | None = None,
    env: dict[str, str] | None = None,
) -> Step:
    """Run one child and capture exact process facts."""
    started = utc_now()
    exit_code: int | None
    signal: str | None
    try:
        proc = subprocess.run(
            argv,
            cwd=str(cwd),
            capture_output=True,
            timeout=timeout_seconds,
            check=False,
            env=env,
        )
        exit_code = proc.returncode
        signal = _signal_of(proc.returncode)
        stdout = proc.stdout
        stderr = proc.stderr
    except subprocess.TimeoutExpired as exc:
        exit_code = None
        signal = "timeout"
        stdout = exc.stdout or b""
        stderr = exc.stderr or b""
    finished = utc_now()
    if stdout_path is not None:
        Path(stdout_path).write_bytes(stdout)
    if stderr_path is not None:
        Path(stderr_path).write_bytes(stderr)
    return Step(
        name=name,
        argv=list(argv),
        cwd=str(Path(cwd).resolve()),
        started_at=started,
        finished_at=finished,
        exit_code=exit_code,
        signal=signal,
        stdout_sha256=phase0_primitives.sha256_bytes(stdout),
        stderr_sha256=phase0_primitives.sha256_bytes(stderr),
        timeout_seconds=timeout_seconds,
        stdout_bytes=len(stdout),
        stderr_bytes=len(stderr),
    )


def build_run_record(
    *,
    steps: dict[str, Step],
    implementation_revision: str,
    supervisor_sha256: str,
    artifacts: dict[str, str] | None = None,
) -> dict[str, Any]:
    return {
        "schema": "mneme.inf-e1.opentofu.run-record/v0",
        "implementation_revision": implementation_revision,
        "supervisor_sha256": supervisor_sha256,
        "steps": {name: step.as_dict() for name, step in steps.items()},
        "artifacts": dict(artifacts or {}),
    }


def write_binding_view(
    *,
    execution_path: Path,
    output_path: Path,
    canonical_binding_entrypoint: str,
    executable_opa_query: str,
) -> dict[str, Any]:
    execution = phase0_primitives.load_json(Path(execution_path))
    view = {
        "execution_sha256": phase0_primitives.sha256_json(execution),
        "canonical_binding_entrypoint": canonical_binding_entrypoint,
        "executable_opa_query": executable_opa_query,
        "source_execution_entrypoint": execution.get("entrypoint"),
    }
    phase0_primitives.write_json(Path(output_path), view)
    return view


def main(argv: list[str] | None = None) -> int:
    """Minimal CLI used by OT2.2 orchestration; not run in OT2.1 tests."""
    import argparse

    parser = argparse.ArgumentParser(description="Run one supervised step and print its record.")
    parser.add_argument("--name", required=True)
    parser.add_argument("--cwd", type=Path, required=True)
    parser.add_argument("--timeout", type=float)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    command = args.command
    if command and command[0] == "--":
        command = command[1:]
    if not command:
        parser.error("a command is required")
    step = run_step(args.name, command, cwd=args.cwd, timeout_seconds=args.timeout)
    print(json.dumps(step.as_dict(), indent=2, sort_keys=True))
    return 0 if step.exit_code == 0 and step.signal is None else 1


if __name__ == "__main__":
    sys.exit(main())
