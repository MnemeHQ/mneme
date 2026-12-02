from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import run_matrix
from adapter.adapter import load_json

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OPA = Path(r"C:\Users\hi\AppData\Local\Temp\opencode\inf-e1-toolchain-20261201\bin\opa.exe")
DEFAULT_TERRAFORM = Path(r"C:\Users\hi\AppData\Local\Temp\opencode\inf-e1-toolchain-20261201\bin\terraform\terraform.exe")


def opa_path() -> Path | None:
    candidates = [
        os.environ.get("INF_E1_OPA"),
        str(DEFAULT_OPA),
        shutil.which("opa"),
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return Path(candidate)
    return None


@pytest.fixture(scope="module")
def summary(tmp_path_factory):
    opa = opa_path()
    if opa is None:
        pytest.skip("pinned OPA is not available")
    output = tmp_path_factory.mktemp("phase0-matrix")
    arguments = ["--development", "--opa", str(opa), "--output", str(output)]
    if DEFAULT_TERRAFORM.is_file():
        arguments.extend(["--terraform", str(DEFAULT_TERRAFORM)])
    code = run_matrix.main(arguments)
    assert code == 0, code
    return load_json(output / "summary.json"), output


def case(summary, case_id):
    return next(entry for entry in summary["results"] if entry["case_id"] == case_id)


def variant(case_result, name):
    return next(entry for entry in case_result["variants"] if entry["name"] == name)


def test_all_twenty_three_cases_match_and_develop_does_not_claim_pass(summary):
    document, _ = summary
    assert document["passed"] is True
    assert document["phase0_pass"] is False
    assert document["development"] is True
    assert len(document["results"]) == 23
    assert not any(entry["final_classification"] == "MISMATCH" for entry in document["results"])
    assert document["binding"]["status"] == "unbound"


def test_pass_rows_remain_no_verified_pass(summary):
    document, _ = summary
    for case_id in ("P1", "U2", "U4"):
        entry = case(document, case_id)
        assert entry["expected"] == "PASS"
        assert entry["variants"][0]["policy_classification"] == "PASS"
        assert entry["final_classification"] == "NO_VERIFIED_PASS"


def test_e5_is_an_injected_undefined_and_malformed_policy_result(summary):
    document, output = summary
    entry = case(document, "E5")
    assert [value["name"] for value in entry["variants"]] == ["undefined", "malformed"]
    assert all(value["final_classification"] == "UNEVALUATED" for value in entry["variants"])
    assert entry["variants"][0]["decisions"]["INF-001"]["policy_status"] == "MISSING"
    assert entry["variants"][0]["fault"]["kind"] == "undefined_policy_result"
    assert entry["variants"][1]["fault"]["kind"] == "malformed_policy_document"
    for decision in ("INF-001", "INF-002", "INF-003"):
        result = entry["variants"][1]["decisions"][decision]
        assert result["policy_status"] == "MALFORMED"
        assert result["execution_verified"] is False
        evidence = load_json(
            output / "runs" / "E5" / "malformed" / decision / "evidence.json"
        )
        assert evidence["claim"] == "no_observation"
        assert evidence["execution_verification"]["verified"] is False
        assert any(
            problem.startswith("decision schema is invalid")
            for problem in evidence["execution_verification"]["problems"]
        )
        assert evidence["policy_outcome"]["status"] == "MALFORMED"
        assert evidence["policy_outcome"]["raw_status"] == "MAYBE"
        assert evidence["policy_outcome"]["raw_document"]["status"] == "MAYBE"
        assert evidence["verified_outcome"]["classification"] == "UNEVALUATED"


def test_e6_injects_missing_inactive_and_substituted_bindings(summary):
    document, _ = summary
    entry = case(document, "E6")
    assert [value["name"] for value in entry["variants"]] == [
        "missing",
        "inactive",
        "substituted_version",
    ]
    assert all(value["final_classification"] == "NO_VERIFIED_PASS" for value in entry["variants"])
    assert entry["variants"][0]["decisions"]["INF-002"]["binding_status"] == "missing"
    assert entry["variants"][1]["decisions"]["INF-002"]["binding_status"] == "inactive"
    assert entry["variants"][2]["decisions"]["INF-002"]["binding_status"] == "invalid"


def test_e7_injects_revision_and_stale_plan_faults(summary):
    document, _ = summary
    entry = case(document, "E7")
    assert [value["name"] for value in entry["variants"]] == ["revision_mismatch", "stale_plan"]
    assert all(value["final_classification"] == "REJECT_EVIDENCE" for value in entry["variants"])
    assert entry["variants"][0]["subject"]["revision_status"] == "mismatch"
    assert entry["variants"][0]["subject"]["observed_revision"] == "f" * 40
    assert entry["variants"][1]["provenance_verification"]["valid"] is False
    assert entry["variants"][1]["subject"]["status"] == "mismatch"


def test_e9_presents_a_hash_only_record_to_the_real_verifier(summary):
    document, output = summary
    entry = case(document, "E9")
    assert entry["variants"][0]["fault"]["kind"] == "hash_only_execution_record"
    assert entry["final_classification"] == "UNEVALUATED"
    for decision in ("INF-001", "INF-002", "INF-003"):
        result = entry["variants"][0]["decisions"][decision]
        assert result["execution_verified"] is False
        evidence = load_json(
            output / "runs" / "E9" / "hash_only" / decision / "evidence.json"
        )
        assert evidence["claim"] == "no_observation"
        assert evidence["execution"]["capture"] == "hash_only"


def test_e10_injects_input_policy_binary_and_placeholder_hashes(summary):
    document, output = summary
    entry = case(document, "E10")
    assert [value["name"] for value in entry["variants"]] == [
        "input_hash",
        "policy_hash",
        "opa_hash",
        "placeholder_hash",
    ]
    assert all(value["final_classification"] == "UNEVALUATED" for value in entry["variants"])
    for value in entry["variants"]:
        for decision in ("INF-001", "INF-002", "INF-003"):
            assert value["decisions"][decision]["execution_verified"] is False
    evidence = load_json(output / "runs" / "E10" / "input_hash" / "INF-001" / "evidence.json")
    assert evidence["claim"] == "no_observation"
    assert "input hash mismatch" in evidence["execution_verification"]["problems"]


def test_final_mode_blocks_without_owner_approval(tmp_path):
    opa = opa_path()
    if opa is None:
        pytest.skip("pinned OPA is not available")
    record = {
        "mode": "docker_network_none",
        "network_mode": "none",
        "verified": True,
        "container_image": load_json(ROOT / "experiment.lock.json")["isolation"]["container_image"],
        "opa_linux_amd64_sha256": load_json(ROOT / "experiment.lock.json")["isolation"]["opa_linux_amd64_sha256"],
        "probe": {"dns": "blocked:gaierror", "tcp": "blocked:OSError", "blocked": True},
    }
    record_path = tmp_path / "isolation.json"
    record_path.write_text(json.dumps(record), encoding="utf-8", newline="\n")
    output = tmp_path / "out"
    code = run_matrix.main([
        "--final",
        "--opa",
        str(opa),
        "--output",
        str(output),
        "--isolation-record",
        str(record_path),
        "--expected-revision",
        "a" * 40,
    ])
    assert code == 2
    assert not (output / "summary.json").exists()


def test_every_decision_evidence_has_its_own_invocation(summary):
    _document, output = summary
    for case_id in ("P1", "N1", "E1a", "U3", "U5"):
        for decision in ("INF-001", "INF-002", "INF-003"):
            path = output / "runs" / case_id / "base" / decision / "evidence.json"
            evidence = load_json(path)
            assert evidence["execution"]["entrypoint"].endswith(
                {
                    "INF-001": "admin_ingress.decision",
                    "INF-002": "database_ingress.decision",
                    "INF-003": "unrestricted_egress.decision",
                }[decision]
            )
            assert evidence["rule"]["external_rule_id"] == {
                "INF-001": "inf_e1/admin_ingress/decision",
                "INF-002": "inf_e1/database_ingress/decision",
                "INF-003": "inf_e1/unrestricted_egress/decision",
            }[decision]
            assert evidence["execution"]["input_sha256_before"] == evidence["subject"]["plan_json_sha256"]


def test_raw_policy_and_verified_classification_are_separate(summary):
    document, output = summary
    entry = case(document, "E4")
    result = entry["variants"][0]["decisions"]["INF-001"]
    assert result["policy_status"] == "PASS"
    assert result["verified_policy_status"] == "UNEVALUATED"
    evidence = load_json(output / "runs" / "E4" / "base" / "INF-001" / "evidence.json")
    assert evidence["policy_outcome"]["status"] == "PASS"
    assert evidence["policy_outcome"]["verified_status"] == "UNEVALUATED"
    assert evidence["verified_outcome"]["classification"] == "UNEVALUATED"
