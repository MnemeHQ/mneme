from __future__ import annotations

from fixtures import container_eval


def test_read_only_container_argv_uses_read_only_workspace_and_network_none(tmp_path):
    workspace = tmp_path / "workspace"
    output = tmp_path / "output"
    argv = container_eval.build_argv(
        docker="docker",
        image="python@sha256:test",
        tofu="/opt/tofu/tofu",
        workspace=workspace,
        output=output,
        args=["plan", "-out", "/out/plan.tfplan"],
    )
    assert "--read-only" in argv
    assert "--network" in argv and argv[argv.index("--network") + 1] == "none"
    mounts = [value for value in argv if ":/workspace:ro" in value or ":/out:rw" in value]
    assert any(value.endswith(":/workspace:ro") for value in mounts)
    assert any(value.endswith(":/out:rw") for value in mounts)
    assert "chmod" not in argv
