from __future__ import annotations

import json
from pathlib import Path

from adapter_ot import approval_ot, integrity_ot
from adapter_ot.phase0_reuse import (
    phase0_adapter,
    phase0_binding,
    phase0_primitives,
    phase0_revision,
)
from conftest import OT_ROOT, PHASE0_ROOT, generation, ingress_plan, profile, step
from harness import supervise
from orchestration import AUTHORIZATION_SCHEMA, execute_case
from run_matrix_ot import evaluate_context, load_expectations

POLICY = "6e4f7616186bc7506fe66c0df1ac03d73e96867bd48dbe3a1359b118541016ce"
REVISION = "a" * 40
CONFIG = "b" * 64


def _decision(decision_id: str, status: str = "PASS", address: str = "aws_vpc_security_group_ingress_rule.ssh"):
    coverage = []
    if decision_id in {"INF-001", "INF-002"}:
        coverage.append(
            {
                "decision_id": decision_id,
                "resource_address": address,
                "change_action": "create",
                "outcome": "APPLIED",
                "reason_code": "supported_resource_evaluated",
                "reason": "x",
            }
        )
    violations = []
    if status == "BLOCK":
        violations.append(
            {
                "decision_id": decision_id,
                "resource_address": address,
                "change_action": "create",
                "reason": "public ingress",
            }
        )
    return {
        "status": status,
        "violations": violations,
        "coverage": coverage,
        "incomplete": [],
        "input_errors": [],
    }


def _write_json(path: Path, value) -> Path:
    phase0_primitives.write_json(path, value)
    return path


def _environment(tmp_path: Path):
    root = tmp_path / "env"
    root.mkdir(parents=True)
    plan_json = root / "plan.json"
    plan_json.write_text(json.dumps(ingress_plan()), encoding="utf-8")
    plan_binary = root / "plan.tfplan"
    plan_binary.write_bytes(b"binary-plan")
    plan_hash = phase0_primitives.sha256_file(plan_json)
    opa = root / "opa"
    opa.write_bytes(b"fake-opa-binary")

    toolchain = json.loads((OT_ROOT / "toolchain.lock.json").read_text(encoding="utf-8"))
    toolchain["opa"]["linux_amd64"]["sha256"] = phase0_primitives.sha256_file(opa)
    _write_json(root / "toolchain.lock.json", toolchain)
    profile_path = _write_json(root / "profile.json", profile(toolchain))

    steps = {"plan": step("plan"), "show": step("show")}
    generation_path = root / "generation.json"
    gen = generation(plan_json_sha256=plan_hash)
    gen["steps"] = steps
    _write_json(generation_path, gen)

    provenance = {
        "schema": "mneme.inf-e1.opentofu.plan-provenance/v0",
        "fixtures": [
            {
                "case_id": "P1",
                "fixture": "fixtures/compliant.plan.json",
                "class": "toolchain_generated_opentofu",
                "genuine_opentofu_output": True,
                "fixture_sha256": plan_hash,
                "generated_plan_sha256": plan_hash,
                "base_plan_sha256": None,
                "mutation": None,
                "generation": {
                    "producer": "opentofu",
                    "tofu_version": toolchain["tofu"]["version"],
                    "aws_provider_version": toolchain["aws_provider"]["version"],
                    "provider_lock_sha256": toolchain["aws_provider"]["lock_file_sha256"],
                    "plan_format_version": toolchain["plan_format_version"],
                    "generator": "fixtures/generate_fixtures_ot.py",
                },
            }
        ],
    }
    provenance_path = _write_json(root / "provenance.json", provenance)

    binding_set = PHASE0_ROOT / "policy" / "bindings" / "candidate.json"
    candidate = phase0_primitives.load_json(binding_set)
    approval = {
        "schema": approval_ot.APPROVAL_SCHEMA,
        "phase": "opentofu",
        "experiment_id": "OT2",
        "status": "approved",
        "implementation_revision": REVISION,
        "config_lock_sha256": CONFIG,
        "policy_digest": POLICY,
        "bindings": [],
        "approval": {
            "approved_by": "Theo Valmis",
            "approved_at": "2026-12-03T00:00:00Z",
            "approval_reference": "https://github.com/MnemeHQ/mneme-enterprise/issues/32",
        },
    }
    for binding in candidate["bindings"]:
        entrypoint = binding["external_policy_entrypoint"]
        approval["bindings"].append(
            {
                "decision_id": binding["decision_id"],
                "decision_version_id": binding["decision_version_id"],
                "canonical_binding_entrypoint": entrypoint,
                "executable_opa_query": "data." + entrypoint.replace("/", "."),
                "binding_id": phase0_binding.binding_id_of(
                    binding["decision_id"], binding["decision_version_id"], entrypoint, POLICY
                ),
            }
        )
    approval_path = _write_json(root / "owner-approval.json", approval)

    snapshot_root = root / "snapshot"
    snapshot_root.mkdir()
    (snapshot_root / "file.txt").write_text("x", encoding="utf-8")
    revision = {
        "revision": REVISION,
        "clean": True,
        "snapshot_sha256": phase0_revision.snapshot_digest(snapshot_root),
        "commit_timestamp": "2026-12-02T19:00:00Z",
        "read_only": True,
        "file_count": 1,
    }
    revision_path = _write_json(root / "revision.json", revision)

    negative = {
        "mode": "docker_network_none",
        "verified": True,
        "probe": {"blocked": True, "dns": "blocked:gaierror", "tcp": "blocked:OSError"},
        "container_image": "img",
    }
    positive = {"pass": True, "network": "bridge", "observed": {"dns": "resolved", "tcp": "connected", "blocked": False}}
    isolation_path = _write_json(root / "isolation.json", negative)
    positive_path = _write_json(root / "positive.json", positive)

    authorization = {
        "schema": AUTHORIZATION_SCHEMA,
        "phase": "OT2",
        "status": "authorized",
        "implementation_revision": REVISION,
        "config_lock_sha256": CONFIG,
        "policy_digest": POLICY,
        "authorized_by": "TheoV823",
        "authorized_at": "2026-12-03T00:00:00Z",
    }
    authorization_path = _write_json(root / "authorization.json", authorization)

    config_lock = {
        "schema": integrity_ot.CONFIG_SCHEMA,
        "phase": "opentofu",
        "producer": "opentofu",
        "status": "final",
        "policy_bundle_sha256": phase0_primitives.policy_bundle_digest(PHASE0_ROOT / "policy"),
        "policy_manifest_sha256": phase0_primitives.sha256_file(PHASE0_ROOT / "policy" / "policy-manifest.json"),
        "capabilities_sha256": phase0_primitives.sha256_file(PHASE0_ROOT / "policy" / "capabilities.json"),
        "exclusions_sha256": phase0_primitives.sha256_file(PHASE0_ROOT / "fixtures" / "EXCLUSIONS.json"),
        "decision_memory_sha256": phase0_primitives.sha256_file(PHASE0_ROOT / "fixture-memory" / "project_memory.json"),
        "toolchain_lock_sha256": phase0_primitives.sha256_file(root / "toolchain.lock.json"),
        "expectations_sha256": phase0_primitives.sha256_file(OT_ROOT / "EXPECTATIONS-OT.json"),
        "regressions_sha256": phase0_primitives.sha256_file(OT_ROOT / "REGRESSIONS-OT.json"),
        "provenance_sha256": phase0_primitives.sha256_file(provenance_path),
        "fixture_set_sha256": integrity_ot.fixture_set_digest(provenance)[0],
        "policy_frozen_at": "2026-12-01T19:03:46Z",
        "subject": {"repository": "MnemeHQ/mneme", "base_sha": "504e8a0921a5e0d7e9101dbbe4c5d842fe5ab7f1"},
        "isolation": {"container_image": "img", "network_mode": "none"},
        "phase0_reuse": json.loads((OT_ROOT / "experiment.lock.json").read_text(encoding="utf-8"))["phase0_reuse"],
    }
    # Authorization and approval bind the actual final config-lock digest.
    config_path = _write_json(root / "experiment.lock.json", config_lock)
    config_hash = phase0_primitives.sha256_file(config_path)
    approval["config_lock_sha256"] = config_hash
    _write_json(approval_path, approval)
    authorization["config_lock_sha256"] = config_hash
    _write_json(authorization_path, authorization)

    return {
        "root": root,
        "plan": plan_json,
        "plan_binary": plan_binary,
        "opa": opa,
        "profile": profile_path,
        "generation": generation_path,
        "provenance": provenance_path,
        "binding_set": binding_set,
        "approval": approval_path,
        "revision": revision_path,
        "snapshot_root": snapshot_root,
        "isolation": isolation_path,
        "positive": positive_path,
        "authorization": authorization_path,
        "config": config_path,
        "toolchain": root / "toolchain.lock.json",
    }


def _fake_run_step(decisions, original, execution_mutator=None):
    def fake(name, argv, *, cwd, timeout_seconds=None, stdout_path=None, stderr_path=None, env=None):
        if name != "opa":
            return original(
                name,
                argv,
                cwd=cwd,
                timeout_seconds=timeout_seconds,
                stdout_path=stdout_path,
                stderr_path=stderr_path,
                env=env,
            )
        output = Path(argv[argv.index("--output") + 1])
        query = argv[argv.index("--entrypoint") + 1]
        decision = decisions[query]
        output.mkdir(parents=True)
        stdout = json.dumps({"result": [{"expressions": [{"value": decision}]}]}).encode()
        (output / "stdout.txt").write_bytes(stdout)
        (output / "stderr.txt").write_bytes(b"")
        (output / "decision.json").write_text(json.dumps(decision, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        policy = Path(argv[argv.index("--policy") + 1])
        opa = Path(argv[argv.index("--opa") + 1])
        entrypoint_source = Path(argv[argv.index("--entrypoint-source") + 1])
        caps = Path(argv[argv.index("--capabilities") + 1])
        excl = Path(argv[argv.index("--exclusions") + 1])
        plan = Path(argv[argv.index("--input") + 1])
        execution = {
            "capture": "direct",
            "trust_assumption": "harness_local_not_independently_authenticated",
            "harness_sha256": phase0_primitives.sha256_file(PHASE0_ROOT / "harness" / "run_opa.py"),
            "argv": phase0_adapter.expected_argv(
                opa=opa,
                policy_dir=policy,
                exclusions=excl,
                capabilities=caps,
                plan=plan,
                entrypoint=query,
            ),
            "cwd": str(output),
            "input_path": str(plan),
            "input_sha256_before": phase0_primitives.sha256_file(plan),
            "policy_bundle_path": str(policy),
            "policy_bundle_sha256_before": phase0_primitives.policy_bundle_digest(policy),
            "policy_entrypoint_sha256": phase0_primitives.sha256_file(entrypoint_source),
            "capabilities_sha256": phase0_primitives.sha256_file(caps),
            "exclusions_sha256": phase0_primitives.sha256_file(excl),
            "opa_path": str(opa),
            "opa_sha256": phase0_primitives.sha256_file(opa),
            "entrypoint": query,
            "started_at": "2026-12-02T18:00:00Z",
            "finished_at": "2026-12-02T18:00:01Z",
            "exit_code": 0,
            "signal": None,
            "stdout_sha256": phase0_primitives.sha256_bytes(stdout),
            "stdout_bytes": len(stdout),
            "stderr_sha256": phase0_primitives.sha256_bytes(b""),
            "stderr_bytes": 0,
            "decision_sha256": phase0_primitives.sha256_json(decision),
            "decision_error": None,
            "network_isolation": "docker_network_none",
            "isolation_verified": True,
            "isolation_probe": {"blocked": True, "dns": "blocked:x", "tcp": "blocked:y"},
            "container_image": "img",
        }
        if execution_mutator is not None:
            execution = execution_mutator(execution)
        (output / "execution.json").write_text(json.dumps(execution, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return supervise.Step(
            name="opa",
            argv=argv,
            cwd=str(output),
            started_at="2026-12-02T18:00:00Z",
            finished_at="2026-12-02T18:00:01Z",
            exit_code=0,
            signal=None,
            stdout_sha256=phase0_primitives.sha256_bytes(stdout),
            stderr_sha256=phase0_primitives.sha256_bytes(b""),
            timeout_seconds=timeout_seconds,
        )

    return fake


def _run_case(tmp_path, monkeypatch, decisions, case_id="P1", execution_mutator=None):
    env = _environment(tmp_path)
    case = next(case for case in load_expectations()["cases"] if case["id"] == case_id)
    queries = {
        "INF-001": "data.inf_e1.admin_ingress.decision",
        "INF-002": "data.inf_e1.database_ingress.decision",
        "INF-003": "data.inf_e1.unrestricted_egress.decision",
    }
    entrypoints = {
        "INF-001": "inf_e1/admin_ingress/decision",
        "INF-002": "inf_e1/database_ingress/decision",
        "INF-003": "inf_e1/unrestricted_egress/decision",
    }
    sources = {
        "INF-001": PHASE0_ROOT / "policy" / "admin_ingress.rego",
        "INF-002": PHASE0_ROOT / "policy" / "database_ingress.rego",
        "INF-003": PHASE0_ROOT / "policy" / "unrestricted_egress.rego",
    }
    original = supervise.run_step
    monkeypatch.setattr(supervise, "run_step", _fake_run_step(decisions, original, execution_mutator))
    context = execute_case(
        case_id=case["id"],
        output=env["root"] / "output",
        plan_path=env["plan"],
        plan_binary_path=env["plan_binary"],
        profile_path=env["profile"],
        generation_path=env["generation"],
        policy_dir=PHASE0_ROOT / "policy",
        manifest_path=PHASE0_ROOT / "policy" / "policy-manifest.json",
        capabilities_path=PHASE0_ROOT / "policy" / "capabilities.json",
        exclusions_path=PHASE0_ROOT / "fixtures" / "EXCLUSIONS.json",
        memory_path=PHASE0_ROOT / "fixture-memory" / "project_memory.json",
        expectations_path=OT_ROOT / "EXPECTATIONS-OT.json",
        regressions_path=OT_ROOT / "REGRESSIONS-OT.json",
        toolchain_lock_path=env["toolchain"],
        config_lock_path=env["config"],
        provenance_path=env["provenance"],
        binding_set_path=env["binding_set"],
        revision_path=env["revision"],
        expected_revision=REVISION,
        opa_path=env["opa"],
        harness_path=PHASE0_ROOT / "harness" / "run_opa.py",
        queries=queries,
        entrypoints=entrypoints,
        entrypoint_sources=sources,
        timeout_seconds=120,
        authorization_path=env["authorization"],
        isolation_record_path=env["isolation"],
        positive_control_path=env["positive"],
        owner_approval_path=env["approval"],
        snapshot_root=env["snapshot_root"],
        container_image="img",
    )
    context["directory"] = str(env["root"] / "output")
    return evaluate_context(context, case), env


def test_synthetic_end_to_end_compliant_violating_and_invalid(tmp_path, monkeypatch):
    compliant = {
        "data.inf_e1.admin_ingress.decision": _decision("INF-001"),
        "data.inf_e1.database_ingress.decision": _decision("INF-002"),
        "data.inf_e1.unrestricted_egress.decision": _decision("INF-003"),
    }
    result, _ = _run_case(tmp_path / "compliant", monkeypatch, compliant)
    assert result.observed == "PASS"

    violating = dict(compliant)
    violating["data.inf_e1.admin_ingress.decision"] = _decision("INF-001", "BLOCK")
    result, _ = _run_case(tmp_path / "violating", monkeypatch, violating)
    assert result.observed == "BLOCK"

    invalid = dict(compliant)
    def mutate(execution):
        execution["decision_error"] = "undefined OPA result"
        return execution
    result, _ = _run_case(tmp_path / "invalid", monkeypatch, invalid, execution_mutator=mutate)
    assert result.observed == "UNEVALUATED"
