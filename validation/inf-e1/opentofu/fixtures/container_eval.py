"""Read-only container evaluation and initialization wiring.

The frozen workspace is mounted read-only for evaluation; only the output
directory is writable. No chmod fallback is used and no permission error is
suppressed.
"""
from __future__ import annotations

from pathlib import Path

from harness import supervise


def build_argv(
    *,
    docker: str,
    image: str,
    command: list[str],
    workspace: Path,
    output: Path,
    workspace_mode: str = "ro",
    extra_mounts: list[tuple[Path, str, str]] | None = None,
    env: dict[str, str] | None = None,
    network: str = "none",
    read_only_rootfs: bool = True,
    workdir: str | None = None,
) -> list[str]:
    argv = [docker, "run", "--rm"]
    if read_only_rootfs:
        argv.append("--read-only")
    argv.extend(["--network", network])
    argv.extend(["-v", f"{Path(workspace).resolve()}:/work:{workspace_mode}"])
    argv.extend(["-v", f"{Path(output).resolve()}:/out:rw"])
    for host, container, mode in extra_mounts or []:
        argv.extend(["-v", f"{Path(host).resolve()}:{container}:{mode}"])
    for key, value in (env or {}).items():
        argv.extend(["-e", f"{key}={value}"])
    if workdir is not None:
        argv.extend(["-w", workdir])
    argv.append(image)
    argv.extend(command)
    return argv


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
    extra_mounts: list[tuple[Path, str, str]] | None = None,
    env: dict[str, str] | None = None,
) -> tuple[bytes, dict[str, object]]:
    plan_args = [
        tofu,
        "-chdir=/work",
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
            command=plan_args,
            workspace=workspace,
            output=output,
            workspace_mode="ro",
            extra_mounts=extra_mounts,
            env=env,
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
            command=[tofu, "-chdir=/work", "show", "-json", f"/out/{plan_name}"],
            workspace=workspace,
            output=output,
            workspace_mode="ro",
            extra_mounts=extra_mounts,
            env=env,
        ),
        cwd=output,
        timeout_seconds=300,
        stdout_path=output / json_name,
        stderr_path=output / f"{json_name}.stderr.txt",
    )
    if show_step.exit_code != 0 or show_step.signal is not None:
        raise RuntimeError(f"read-only show failed: {show_step.exit_code} {show_step.signal}")
    return (output / json_name).read_bytes(), {"plan": plan_step.as_dict(), "show": show_step.as_dict()}
