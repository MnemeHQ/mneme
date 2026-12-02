from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from adapter.adapter import (
    TRUST_ASSUMPTION,
    execution_claim,
    expected_argv,
    policy_bundle_digest,
    sha256_bytes,
    sha256_file,
    verify_execution,
)
from adapter.primitives import canonical_json

ROOT = Path(__file__).resolve().parents[2]
DECISION = {
    "status": "PASS",
    "violations": [],
    "coverage": [],
    "incomplete": [],
    "input_errors": [],
}


def make_fixture(tmp_path: Path) -> dict:
    opa = tmp_path / "opa"
    opa.write_bytes(b"synthetic-pinned-opa-bytes")
    policy_dir = tmp_path / "policy"
    policy_dir.mkdir()
    (policy_dir / "inf_e1.rego").write_text(
        "package inf_e1\n\nimport rego.v1\n\nadmin_decision := {\"status\": \"PASS\"}\n",
        encoding="utf-8",
        newline="\n",
    )
    wrapper = policy_dir / "admin_ingress.rego"
    wrapper.write_text(
        "package inf_e1.admin_ingress\n\nimport rego.v1\n\ndecision := data.inf_e1.admin_decision\n",
        encoding="utf-8",
        newline="\n",
    )
    exclusions = tmp_path / "EXCLUSIONS.json"
    exclusions.write_text('{"excluded_resource_types": []}\n', encoding="utf-8", newline="\n")
    capabilities = tmp_path / "capabilities.json"
    capabilities.write_text('{"builtins": []}\n', encoding="utf-8", newline="\n")
    plan = tmp_path / "plan.json"
    plan.write_text('{"format_version": "1.2"}\n', encoding="utf-8", newline="\n")
    harness = tmp_path / "run_opa.py"
    harness.write_bytes(b"synthetic-pinned-harness-bytes")
    stdout = tmp_path / "stdout.txt"
    stdout.write_text(
        json.dumps({
            "result": [{"expressions": [{"value": DECISION}]}],
        }),
        encoding="utf-8",
        newline="\n",
    )
    stderr = tmp_path / "stderr.txt"
    stderr.write_bytes(b"")
    entrypoint = "data.inf_e1.admin_ingress.decision"
    execution = {
        "capture": "direct",
        "trust_assumption": TRUST_ASSUMPTION,
        "harness_sha256": sha256_file(harness),
        "argv": expected_argv(
            opa=opa,
            policy_dir=policy_dir,
            exclusions=exclusions,
            capabilities=capabilities,
            plan=plan,
            entrypoint=entrypoint,
        ),
        "cwd": str(tmp_path),
        "input_path": str(plan),
        "input_sha256_before": sha256_file(plan),
        "policy_bundle_path": str(policy_dir),
        "policy_bundle_sha256_before": policy_bundle_digest(policy_dir),
        "policy_entrypoint_sha256": sha256_file(wrapper),
        "capabilities_sha256": sha256_file(capabilities),
        "exclusions_sha256": sha256_file(exclusions),
        "opa_path": str(opa),
        "opa_sha256": sha256_file(opa),
        "entrypoint": entrypoint,
        "started_at": "2026-12-01T00:00:00.000000Z",
        "finished_at": "2026-12-01T00:00:01.000000Z",
        "exit_code": 0,
        "signal": None,
        "stdout_sha256": sha256_file(stdout),
        "stdout_bytes": stdout.stat().st_size,
        "stderr_sha256": sha256_file(stderr),
        "stderr_bytes": stderr.stat().st_size,
        "decision_sha256": sha256_bytes(canonical_json(DECISION).encode("utf-8")),
        "decision_error": None,
        "network_isolation": "native_unverified",
        "isolation_verified": False,
        "isolation_probe": {},
    }
    return {
        "opa": opa,
        "policy_dir": policy_dir,
        "exclusions": exclusions,
        "capabilities": capabilities,
        "plan": plan,
        "harness": harness,
        "stdout": stdout,
        "stderr": stderr,
        "wrapper": wrapper,
        "entrypoint": entrypoint,
        "execution": execution,
    }


def verify(parts: dict, execution: dict, *, require_isolation: bool = False, decision_schema_valid: bool = True, decision_status: str = "PASS"):
    return verify_execution(
        execution,
        input_path=parts["plan"],
        policy_dir=parts["policy_dir"],
        exclusions_path=parts["exclusions"],
        capabilities_path=parts["capabilities"],
        opa_path=parts["opa"],
        harness_path=parts["harness"],
        entrypoint=parts["entrypoint"],
        entrypoint_source=parts["wrapper"],
        decision=DECISION,
        decision_schema_valid=decision_schema_valid,
        decision_status=decision_status,
        stdout_path=parts["stdout"],
        stderr_path=parts["stderr"],
        require_isolation=require_isolation,
        expected_isolation_mode="docker_network_none" if require_isolation else None,
    )


def test_valid_direct_record_passes_the_real_verifier(tmp_path):
    parts = make_fixture(tmp_path)
    result = verify(parts, parts["execution"])
    assert result.verified, result.problems


def test_placeholder_and_inconsistent_hashes_are_rejected(tmp_path):
    parts = make_fixture(tmp_path)
    cases = {
        "placeholder_decision_hash": ("decision_sha256", "0" * 64),
        "wrong_input_hash": ("input_sha256_before", sha256_bytes(b"other-input")),
        "wrong_policy_hash": ("policy_bundle_sha256_before", sha256_bytes(b"other-policy")),
        "wrong_binary_hash": ("opa_sha256", sha256_bytes(b"other-binary")),
        "wrong_exclusions_hash": ("exclusions_sha256", sha256_bytes(b"other-exclusions")),
        "wrong_stdout_hash": ("stdout_sha256", sha256_bytes(b"other-stdout")),
    }
    for name, (field, value) in cases.items():
        execution = dict(parts["execution"])
        execution[field] = value
        result = verify(parts, execution)
        assert not result.verified, name


def test_missing_direct_capture_fields_are_rejected(tmp_path):
    parts = make_fixture(tmp_path)
    for field in ("argv", "cwd", "started_at", "finished_at", "harness_sha256"):
        execution = dict(parts["execution"])
        execution.pop(field)
        result = verify(parts, execution)
        assert not result.verified, field
    execution = dict(parts["execution"])
    execution["capture"] = "hash_only"
    assert not verify(parts, execution).verified
    execution = dict(parts["execution"])
    execution["trust_assumption"] = "trust-me"
    assert not verify(parts, execution).verified


def test_wrong_invocation_identity_is_rejected(tmp_path):
    parts = make_fixture(tmp_path)
    execution = dict(parts["execution"])
    execution["entrypoint"] = "data.inf_e1.database_ingress.decision"
    assert not verify(parts, execution).verified
    execution = dict(parts["execution"])
    execution["input_path"] = str(parts["opa"])
    assert not verify(parts, execution).verified
    execution = dict(parts["execution"])
    execution["argv"] = execution["argv"] + ["--explain"]
    assert not verify(parts, execution).verified


def test_nonzero_exit_timeout_and_unordered_timestamps_are_rejected(tmp_path):
    parts = make_fixture(tmp_path)
    execution = dict(parts["execution"])
    execution["exit_code"] = 1
    assert not verify(parts, execution).verified
    execution = dict(parts["execution"])
    execution["signal"] = "timeout"
    assert not verify(parts, execution).verified
    execution = dict(parts["execution"])
    execution["finished_at"] = "2026-11-30T00:00:00.000000Z"
    assert not verify(parts, execution).verified


def test_missing_decision_or_stdout_mismatch_is_rejected(tmp_path):
    parts = make_fixture(tmp_path)
    execution = dict(parts["execution"])
    execution["decision_sha256"] = None
    assert not verify(parts, execution).verified
    parts["stdout"].write_text(
        json.dumps({"result": [{"expressions": [{"value": {"status": "BLOCK"}}]}]}),
        encoding="utf-8",
        newline="\n",
    )
    execution = dict(parts["execution"])
    execution["stdout_sha256"] = sha256_file(parts["stdout"])
    execution["stdout_bytes"] = parts["stdout"].stat().st_size
    assert not verify(parts, execution).verified


def test_isolation_is_required_and_measured(tmp_path):
    parts = make_fixture(tmp_path)
    assert not verify(parts, parts["execution"], require_isolation=True).verified
    execution = dict(parts["execution"])
    execution["network_isolation"] = "docker_network_none"
    execution["isolation_verified"] = True
    execution["isolation_probe"] = {"dns": "blocked:gaierror", "tcp": "blocked:OSError"}
    assert verify(parts, execution, require_isolation=True).verified
    execution = dict(execution)
    execution["isolation_probe"] = {"dns": "resolved", "tcp": "connected"}
    assert not verify(parts, execution, require_isolation=True).verified


def test_invalid_decision_schema_or_status_prevents_execution_observed(tmp_path):
    parts = make_fixture(tmp_path)
    result = verify(
        parts,
        parts["execution"],
        decision_schema_valid=False,
        decision_status="MAYBE",
    )
    assert not result.verified
    assert result.checks["decision_schema"] == "mismatch"
    assert result.checks["decision_status"] == "mismatch"
    assert execution_claim(parts["execution"], result) == "no_observation"
