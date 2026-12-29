from __future__ import annotations

from fixtures import container_eval


def test_read_only_container_argv_uses_read_only_workspace_and_network_none(tmp_path):
    workspace = tmp_path / "workspace"
    output = tmp_path / "output"
    mirror = tmp_path / "mirror"
    argv = container_eval.build_argv(
        docker="docker",
        image="python@sha256:test",
        command=["/opt/tofu/tofu", "-chdir=/work", "plan", "-out", "/out/plan.tfplan"],
        workspace=workspace,
        output=output,
        workspace_mode="ro",
        extra_mounts=[(mirror, "/mirror", "ro")],
        env={"TF_CLI_CONFIG_FILE": "/cli/tofu.tfrc"},
        network="none",
        read_only_rootfs=True,
    )
    assert "--read-only" in argv
    assert "--network" in argv and argv[argv.index("--network") + 1] == "none"
    assert any(value.endswith(":/work:ro") for value in argv)
    assert any(value.endswith(":/out:rw") for value in argv)
    assert any(value.endswith(":/mirror:ro") for value in argv)
    assert "TF_CLI_CONFIG_FILE=/cli/tofu.tfrc" in argv
    assert "chmod" not in argv


def test_init_container_uses_writable_disposable_workspace(tmp_path):
    argv = container_eval.build_argv(
        docker="docker",
        image="python@sha256:test",
        command=["/opt/tofu/tofu", "-chdir=/work", "init"],
        workspace=tmp_path / "workspace",
        output=tmp_path / "output",
        workspace_mode="rw",
        network="none",
        read_only_rootfs=True,
    )
    assert any(value.endswith(":/work:rw") for value in argv)
