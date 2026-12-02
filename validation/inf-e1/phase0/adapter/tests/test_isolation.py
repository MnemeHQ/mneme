from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from adapter.isolation import load_isolation_record
from adapter.primitives import load_json, write_json

ROOT = Path(__file__).resolve().parents[2]
CONFIG = load_json(ROOT / "experiment.lock.json")
IMAGE = CONFIG["isolation"]["container_image"]
OPA = CONFIG["isolation"]["opa_linux_amd64_sha256"]


def record(**overrides):
    document = {
        "mode": "docker_network_none",
        "network_mode": "none",
        "verified": True,
        "container_image": IMAGE,
        "opa_linux_amd64_sha256": OPA,
        "probe": {"dns": "blocked:gaierror", "tcp": "blocked:OSError", "blocked": True},
    }
    document.update(overrides)
    return document


def load(tmp_path, document, require=True):
    path = tmp_path / "isolation.json"
    write_json(path, document)
    return load_isolation_record(
        path,
        expected_image=IMAGE,
        expected_opa_sha256=OPA,
        require=require,
    )


def test_valid_container_none_record_is_accepted(tmp_path):
    result = load(tmp_path, record())
    assert result.verified, result.problems


def test_missing_record_blocks_a_final_run(tmp_path):
    result = load_isolation_record(
        None,
        expected_image=IMAGE,
        expected_opa_sha256=OPA,
        require=True,
    )
    assert not result.verified
    assert any("no isolation record" in problem for problem in result.problems)


def test_bridge_network_and_live_probe_are_rejected(tmp_path):
    assert not load(tmp_path, record(network_mode="bridge")).verified
    assert not load(
        tmp_path,
        record(probe={"dns": "resolved", "tcp": "connected", "blocked": False}),
    ).verified


def test_image_and_linux_opa_substitution_are_rejected(tmp_path):
    assert not load(tmp_path, record(container_image="python:3.12-slim")).verified
    assert not load(tmp_path, record(opa_linux_amd64_sha256="0" * 64)).verified


def test_unverified_record_is_rejected(tmp_path):
    assert not load(tmp_path, record(verified=False)).verified
