from __future__ import annotations

import json
from pathlib import Path

from adapter_ot import verify
from adapter_ot.phase0_reuse import phase0_adapter, phase0_primitives
from conftest import decision, generation, step

QUERY = "data.inf_e1.admin_ingress.decision"
ENTRY = "inf_e1/admin_ingress/decision"


def _bundle(tmp_path: Path):
    policy = tmp_path / "policy"
    policy.mkdir()
    (policy / "inf_e1.rego").write_text("package inf_e1\n", encoding="utf-8")
    entrypoint_source = policy / "admin_ingress.rego"
    entrypoint_source.write_text("package inf_e1.admin_ingress\n", encoding="utf-8")
    exclusions = tmp_path / "exclusions.json"
    exclusions.write_text("{}", encoding="utf-8")
    capabilities = tmp_path / "capabilities.json"
    capabilities.write_text("{}", encoding="utf-8")
    opa = tmp_path / "opa"
    opa.write_bytes(b"opa")
    harness = tmp_path / "run_opa.py"
    harness.write_bytes(b"harness")
    plan = tmp_path / "plan.json"
    doc = decision()
    plan.write_text(json.dumps(doc), encoding="utf-8")
    stdout = tmp_path / "stdout.txt"
    stdout.write_bytes(
        json.dumps({"result": [{"expressions": [{"value": doc}]}]}).encode("utf-8")
    )
    stderr = tmp_path / "stderr.txt"
    stderr.write_bytes(b"")
    policy_digest = phase0_primitives.policy_bundle_digest(policy)
    argv = phase0_adapter.expected_argv(
        opa=opa,
        policy_dir=policy,
        exclusions=exclusions,
        capabilities=capabilities,
        plan=plan,
        entrypoint=QUERY,
    )
    execution = {
        "capture": "direct",
        "trust_assumption": verify.TRUST_ASSUMPTION,
        "harness_sha256": phase0_primitives.sha256_file(harness),
        "argv": argv,
        "cwd": str(tmp_path),
        "input_path": str(plan),
        "input_sha256_before": phase0_primitives.sha256_file(plan),
        "policy_bundle_path": str(policy),
        "policy_bundle_sha256_before": policy_digest,
        "policy_entrypoint_sha256": phase0_primitives.sha256_file(entrypoint_source),
        "capabilities_sha256": phase0_primitives.sha256_file(capabilities),
        "exclusions_sha256": phase0_primitives.sha256_file(exclusions),
        "opa_path": str(opa),
        "opa_sha256": phase0_primitives.sha256_file(opa),
        "entrypoint": QUERY,
        "started_at": "2026-12-02T18:00:00Z",
        "finished_at": "2026-12-02T18:00:01Z",
        "exit_code": 0,
        "signal": None,
        "stdout_sha256": phase0_primitives.sha256_file(stdout),
        "stdout_bytes": stdout.stat().st_size,
        "stderr_sha256": phase0_primitives.sha256_file(stderr),
        "stderr_bytes": 0,
        "decision_sha256": phase0_primitives.sha256_bytes(
            phase0_primitives.canonical_json(doc).encode("utf-8")
        ),
        "decision_error": None,
        "network_isolation": "docker_network_none",
        "isolation_verified": True,
        "isolation_probe": {"blocked": True, "dns": "blocked:gaierror", "tcp": "blocked:OSError"},
        "container_image": "img",
    }
    binding_view = {
        "execution_sha256": phase0_primitives.sha256_json(execution),
        "canonical_binding_entrypoint": ENTRY,
        "executable_opa_query": QUERY,
        "source_execution_entrypoint": QUERY,
    }
    run_record = {
        "schema": "mneme.inf-e1.opentofu.run-record/v0",
        "steps": {
            "plan": step("plan"),
            "show": step("show"),
            "opa": step("opa", exit_code=0, timeout=120),
            "verify": step("verify"),
        },
    }
    gen = generation(plan_json_sha256=phase0_primitives.sha256_file(plan))
    return {
        "execution": execution,
        "decision": doc,
        "stdout": stdout,
        "stderr": stderr,
        "policy": policy,
        "entrypoint_source": entrypoint_source,
        "exclusions": exclusions,
        "capabilities": capabilities,
        "opa": opa,
        "harness": harness,
        "plan": plan,
        "binding_view": binding_view,
        "run_record": run_record,
        "generation": gen,
        "policy_digest": policy_digest,
    }


def _verify(bundle, **overrides):
    values = dict(  # noqa: C408 - keyword form is clearer for overrides
        input_path=bundle["plan"],
        policy_dir=bundle["policy"],
        exclusions_path=bundle["exclusions"],
        capabilities_path=bundle["capabilities"],
        opa_path=bundle["opa"],
        harness_path=bundle["harness"],
        entrypoint_source=bundle["entrypoint_source"],
        executable_opa_query=QUERY,
        expected_policy_digest=bundle["policy_digest"],
        decision=bundle["decision"],
        decision_schema_valid=True,
        decision_status="PASS",
        stdout_path=bundle["stdout"],
        stderr_path=bundle["stderr"],
        timeout_seconds=120,
        binding_view=bundle["binding_view"],
        expected_binding_entrypoint=ENTRY,
        run_record=bundle["run_record"],
        generation=bundle["generation"],
        expected_container_image="img",
    )
    values.update(overrides)
    return verify.verify_execution_ot(bundle["execution"], **values)


def test_valid_execution_passes_hardened_verifier(tmp_path):
    result = _verify(_bundle(tmp_path))
    assert result.verified is True, result.problems


def test_non_null_decision_error_is_rejected(tmp_path):
    bundle = _bundle(tmp_path)
    bundle["execution"]["decision_error"] = "undefined result"
    result = _verify(bundle)
    assert result.verified is False


def test_stdout_decision_must_match_capture(tmp_path):
    bundle = _bundle(tmp_path)
    bundle["stdout"].write_bytes(json.dumps({"result": [{"expressions": [{"value": {"status": "BLOCK"}}]}]}).encode())
    bundle["execution"]["stdout_sha256"] = phase0_primitives.sha256_file(bundle["stdout"])
    bundle["execution"]["stdout_bytes"] = bundle["stdout"].stat().st_size
    result = _verify(bundle)
    assert result.verified is False


def test_probe_blocked_must_be_explicit(tmp_path):
    bundle = _bundle(tmp_path)
    bundle["execution"]["isolation_probe"]["blocked"] = False
    result = _verify(bundle)
    assert result.verified is False


def test_binding_view_is_required(tmp_path):
    bundle = _bundle(tmp_path)
    result = _verify(bundle, binding_view=None)
    assert result.verified is False


def test_timeout_must_be_recorded(tmp_path):
    bundle = _bundle(tmp_path)
    result = _verify(bundle, timeout_seconds=None)
    assert result.verified is False


def test_opentofu_and_harness_exit_are_distinguished(tmp_path):
    bundle = _bundle(tmp_path)
    bundle["run_record"]["steps"]["opa"]["exit_code"] = 1
    result = _verify(bundle)
    assert result.verified is False


def test_policy_digest_is_recomputed(tmp_path):
    bundle = _bundle(tmp_path)
    result = _verify(bundle, expected_policy_digest="f" * 64)
    assert result.verified is False


def test_generation_plan_json_must_match_input(tmp_path):
    bundle = _bundle(tmp_path)
    bundle["generation"]["evaluation"]["plan_json_sha256"] = "0" * 64
    bundle["generation"]["evaluation"]["show_stdout_sha256"] = "0" * 64
    result = _verify(bundle)
    assert result.verified is False
