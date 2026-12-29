from __future__ import annotations

import json
import sys

from harness import supervise


def test_run_step_captures_zero_exit(tmp_path):
    step = supervise.run_step("plan", [sys.executable, "-c", "print('ok')"], cwd=tmp_path)
    assert step.exit_code == 0
    assert step.signal is None
    assert step.stdout_sha256


def test_run_step_captures_nonzero_exit(tmp_path):
    step = supervise.run_step("opa", [sys.executable, "-c", "raise SystemExit(1)"], cwd=tmp_path)
    assert step.exit_code == 1
    assert step.signal is None


def test_run_step_captures_timeout(tmp_path):
    step = supervise.run_step(
        "opa",
        [sys.executable, "-c", "import time; time.sleep(5)"],
        cwd=tmp_path,
        timeout_seconds=0.2,
    )
    assert step.exit_code is None
    assert step.signal == "timeout"
    assert step.timeout_seconds == 0.2


def test_run_record_keeps_opa_and_harness_exit_distinct(tmp_path):
    opa = supervise.run_step("opa", [sys.executable, "-c", "raise SystemExit(1)"], cwd=tmp_path, timeout_seconds=120)
    verify = supervise.run_step("verify", [sys.executable, "-c", "raise SystemExit(0)"], cwd=tmp_path)
    record = supervise.build_run_record(
        steps={"opa": opa, "verify": verify},
        implementation_revision="a" * 40,
        supervisor_sha256="b" * 64,
    )
    assert record["steps"]["opa"]["exit_code"] == 1
    assert record["steps"]["verify"]["exit_code"] == 0
    assert record["steps"]["opa"]["timeout_seconds"] == 120
    from adapter_ot import schemas

    for name in ("opa", "verify"):
        assert schemas.validate_step(record["steps"][name], name).valid is True


def test_binding_view_is_bound_to_execution(tmp_path):
    execution = {"entrypoint": "data.inf_e1.admin_ingress.decision", "exit_code": 0}
    path = tmp_path / "execution.json"
    path.write_text(json.dumps(execution), encoding="utf-8")
    view = supervise.write_binding_view(
        execution_path=path,
        output_path=tmp_path / "binding-view.json",
        canonical_binding_entrypoint="inf_e1/admin_ingress/decision",
        executable_opa_query="data.inf_e1.admin_ingress.decision",
    )
    assert view["canonical_binding_entrypoint"] == "inf_e1/admin_ingress/decision"
    assert view["executable_opa_query"] == "data.inf_e1.admin_ingress.decision"
    assert view["source_execution_entrypoint"] == "data.inf_e1.admin_ingress.decision"
