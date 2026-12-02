"""Read-only container evaluation for fixture generation.

The frozen workspace is mounted read-only; only the output directory is
writable. No chmod fallback is used and no permission error is suppressed.
"""
from __future__ import annotations

from pathlib import Path

from harness import supervise


def build_argv(
    *,
    docker: str,
    image: str,
    tofu: str,
    workspace: Path,
    output: Path,
    args: list[str],
) -> list[str]:
    return [
        docker,
        "run",
        "--rm",
        "--network",
        "none",
        "--read-only",
        "-v",
        f"{Path(workspace).resolve()}:/workspace:ro",
        "-v",
        f"{Path(output).resolve()}:/out:rw",
        image,
        tofu,
        "-chdir=/workspace",
        *args,
    ]


def run_plan_show(
    *,
    docker: str,
    image: str,
    tofu: str,
    workspace: Path,
    output: Path,
    plan_name: str,
    json_name: str,
    var_file: str | None = None,
) -> tuple[bytes, dict[str, object]]:
    plan_args = [
        "plan",
        "-input=false",
        "-refresh=false",
        "-lock=false",
        "-no-color",
    ]
    if var_file:
        plan_args.extend(["-var-file", var_file])
    plan_args.extend(["-out", f"/out/{plan_name}"])
    plan_step = supervise.run_step(
        "plan",
        build_argv(
            docker=docker,
            image=image,
            tofu=tofu,
            workspace=workspace,
            output=output,
            args=plan_args,
        ),
        cwd=output,
        timeout_seconds=300,
        stdout_path=output / f"{plan_name}.stdout.txt",
        stderr_path=output / f"{plan_name}.stderr.txt",
    )
    if plan_step.exit_code != 0 or plan_step.signal is not None:
        raise RuntimeError(f"read-only plan failed: {plan_step.exit_code} {plan_step.signal}")
    show_step = supervise.run_step(
        "show",
        build_argv(
            docker=docker,
            image=image,
            tofu=tofu,
            workspace=workspace,
            output=output,
            args=["show", "-json", f"/out/{plan_name}"],
        ),
        cwd=output,
        timeout_seconds=300,
        stdout_path=output / json_name,
        stderr_path=output / f"{json_name}.stderr.txt",
    )
    if show_step.exit_code != 0 or show_step.signal is not None:
        raise RuntimeError(f"read-only show failed: {show_step.exit_code} {show_step.signal}")
    return (output / json_name).read_bytes(), {
        "plan": plan_step.as_dict(),
        "show": show_step.as_dict(),
    }
