from __future__ import annotations

from pathlib import Path

import pytest
from fixtures.h2a_p1_smoke import assert_disjoint_mounts


def test_disjoint_mounts_are_accepted(tmp_path):
    output = tmp_path / "output"
    frozen = tmp_path / "frozen"
    cli = tmp_path / "cli"
    output.mkdir()
    frozen.mkdir()
    cli.mkdir()
    assert_disjoint_mounts([output], [frozen, cli])


def test_writable_output_inside_frozen_input_is_rejected(tmp_path):
    frozen = tmp_path / "frozen"
    output = frozen / "output"
    output.mkdir(parents=True)
    with pytest.raises(ValueError, match="overlaps"):
        assert_disjoint_mounts([output], [frozen])


def test_writable_output_containing_frozen_inputs_is_rejected(tmp_path):
    output = tmp_path / "output"
    frozen = output / "frozen"
    frozen.mkdir(parents=True)
    with pytest.raises(ValueError, match="overlaps"):
        assert_disjoint_mounts([output], [frozen])


def test_writable_output_equal_to_readonly_mount_is_rejected(tmp_path):
    path = tmp_path / "same"
    path.mkdir()
    with pytest.raises(ValueError, match="overlaps"):
        assert_disjoint_mounts([Path(path)], [Path(path)])
