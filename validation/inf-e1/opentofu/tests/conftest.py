from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

OT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = OT_ROOT.parents[2]
PHASE0_ROOT = REPO_ROOT / "validation" / "inf-e1" / "phase0"
if str(OT_ROOT) not in sys.path:
    sys.path.insert(0, str(OT_ROOT))


@pytest.fixture()
def ot_root() -> Path:
    return OT_ROOT


@pytest.fixture()
def lock() -> dict:
    return json.loads((OT_ROOT / "toolchain.lock.json").read_text(encoding="utf-8"))


def profile(lock: dict) -> dict:
    return {
        "schema": "mneme.inf-e1.opentofu.producer-profile/v0",
        "profile": "opentofu",
        "profile_version": "1",
        "producer_version": lock["tofu"]["version"],
        "platform": "linux_amd64",
        "tofu_binary_sha256": lock["tofu"]["linux_amd64"]["binary_sha256"],
        "version_command": {
            "terraform_version": lock["tofu"]["version"],
            "platform": "linux_amd64",
        },
        "plan_format_version": lock["plan_format_version"],
        "provider": {
            "source": lock["aws_provider"]["source"],
            "version": lock["aws_provider"]["version"],
        },
    }


def ingress_plan(**overrides) -> dict:
    change = {
        "address": "aws_vpc_security_group_ingress_rule.ssh",
        "mode": "managed",
        "type": "aws_vpc_security_group_ingress_rule",
        "name": "ssh",
        "provider_name": "registry.terraform.io/hashicorp/aws",
        "change": {
            "actions": ["create"],
            "before": None,
            "after": {"cidr_ipv4": "0.0.0.0/0", "from_port": 22, "to_port": 22, "ip_protocol": "tcp"},
            "after_unknown": {},
        },
    }
    plan = {
        "format_version": "1.2",
        "terraform_version": "1.13.11",
        "errored": False,
        "resource_changes": [change],
        "planned_values": {"root_module": {"resources": [change]}},
        "configuration": {
            "provider_config": {
                "aws": {
                    "name": "aws",
                    "full_name": "registry.terraform.io/hashicorp/aws",
                    "version_constraint": "6.74.0",
                }
            },
            "root_module": {"resources": []},
        },
        "timestamp": "2026-12-02T18:00:30Z",
    }
    plan.update(overrides)
    return plan


def coverage_record(decision_id="INF-001", address="aws_vpc_security_group_ingress_rule.ssh", action="create", outcome="APPLIED") -> dict:
    return {
        "decision_id": decision_id,
        "resource_address": address,
        "change_action": action,
        "outcome": outcome,
        "reason_code": "supported_resource_evaluated",
        "reason": "supported change is in decision scope",
    }


def decision(status="PASS", violations=None, coverage=None, incomplete=None, input_errors=None) -> dict:
    return {
        "status": status,
        "violations": violations or [],
        "coverage": coverage or [coverage_record()],
        "incomplete": incomplete or [],
        "input_errors": input_errors or [],
    }


def generation(plan_json_sha256="a1" * 32) -> dict:
    return {
        "schema": "mneme.inf-e1.opentofu.generation/v0",
        "a7": {
            "initialization_writable": True,
            "evaluation_inputs_read_only": True,
            "init_executed_during_evaluation": False,
            "pre_post_lock_equality_is_filesystem_immutability": False,
        },
        "evaluation": {
            "plan_argv": ["tofu", "plan"],
            "plan_file_sha256": "b1" * 32,
            "show_argv": ["tofu", "show", "-json"],
            "show_stdout_sha256": plan_json_sha256,
            "plan_json_sha256": plan_json_sha256,
            "plan_json_source": "show_stdout",
            "conversion_no_rerun": True,
            "opa_argv": ["opa", "eval"],
            "opa_execution_sha256": "c1" * 32,
            "output_dir": "/out",
            "evaluation_window": {"started_at": "2026-12-02T18:00:00Z", "finished_at": "2026-12-02T18:01:00Z"},
            "writes_outside_output_dir": {
                "instrumentation": "none",
                "observed": None,
                "bound": "not_instrumented",
                "owner_acceptance_ref": "MnemeHQ/mneme-enterprise#32",
            },
        },
        "initialization": {},
        "freeze": {},
    }


def step(name: str, exit_code: int = 0, signal=None, timeout=None) -> dict:
    return {
        "name": name,
        "argv": ["cmd"],
        "cwd": "/tmp",
        "started_at": "2026-12-02T18:00:00Z",
        "finished_at": "2026-12-02T18:00:01Z",
        "exit_code": exit_code,
        "signal": signal,
        "stdout_sha256": "d" * 64,
        "stderr_sha256": "e" * 64,
        "timeout_seconds": timeout,
    }
