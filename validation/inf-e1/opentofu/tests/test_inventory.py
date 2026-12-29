from __future__ import annotations

from adapter_ot import inventory
from conftest import ingress_plan

EXCLUSIONS = (frozenset({"aws_flow_log"}), frozenset({"aws_security_group"}))


def _change(address="r", type_name="aws_vpc_security_group_ingress_rule", mode="managed", actions=("create",), after=None):
    return {
        "address": address,
        "mode": mode,
        "type": type_name,
        "name": address.split(".")[-1],
        "change": {"actions": list(actions), "before": None, "after": after if after is not None else {"cidr_ipv4": "0.0.0.0/0"}},
    }


def _plan(changes, configuration=None, prior=None):
    plan = ingress_plan()
    plan["resource_changes"] = changes
    plan["planned_values"] = {"root_module": {"resources": changes}}
    plan["configuration"]["root_module"]["resources"] = configuration or []
    if prior is not None:
        plan["prior_state"] = {"values": {"root_module": {"resources": prior}}}
    return plan


def test_supported_ingress_is_applied():
    inv = inventory.build_inventory(_plan([_change()]), EXCLUSIONS)
    assert [e.classification for e in inv.entries] == ["supported_ingress"]
    assert inv.entries[0].expected_outcome == "APPLIED"
    assert inv.entries[0].decisions == ("INF-001", "INF-002")


def test_supported_delete_is_excluded():
    inv = inventory.build_inventory(_plan([_change(actions=("delete",))]), EXCLUSIONS)
    assert inv.entries[0].expected_outcome == "EXCLUDED"
    assert inv.entries[0].reason_code == "supported_delete_no_post_state"


def test_unknown_type_is_unevaluated():
    inv = inventory.build_inventory(_plan([_change(type_name="aws_network_acl")]), EXCLUSIONS)
    assert inv.entries[0].classification == "unknown_or_unsupported"
    assert inv.entries[0].expected_outcome == "UNEVALUATED"


def test_excluded_type_has_no_decision_key():
    inv = inventory.build_inventory(_plan([_change(type_name="aws_flow_log")]), EXCLUSIONS)
    assert inv.entries[0].classification == "explicitly_excluded"
    assert inv.entries[0].decisions == ()
    assert inv.expected_keys() == set()


def test_data_mode_not_excluded_is_unevaluated():
    inv = inventory.build_inventory(_plan([_change(mode="data", type_name="aws_ami")]), EXCLUSIONS)
    entry = inv.entries[0]
    assert entry.classification == "non_managed_mode"
    assert entry.expected_outcome == "UNEVALUATED"
    assert entry.reason_code == "non_managed_mode"


def test_data_mode_on_exclusion_list_is_excluded():
    inv = inventory.build_inventory(_plan([_change(mode="data", type_name="aws_flow_log")]), EXCLUSIONS)
    assert inv.entries[0].classification == "explicitly_excluded"
    assert inv.expected_keys() == set()


def test_ephemeral_mode_with_null_after_is_unevaluated():
    change = _change(mode="ephemeral", type_name="aws_ephemeral")
    change["change"]["after"] = None
    inv = inventory.build_inventory(_plan([change]), EXCLUSIONS)
    assert inv.entries[0].classification == "non_managed_mode"
    assert inv.entries[0].expected_outcome == "UNEVALUATED"


def test_unknown_mode_is_invalid_mode():
    inv = inventory.build_inventory(_plan([_change(mode="mystery")]), EXCLUSIONS)
    assert inv.entries[0].classification == "invalid_mode"
    assert inv.input_errors


def test_absent_mode_is_invalid_mode():
    change = _change()
    change.pop("mode")
    inv = inventory.build_inventory(_plan([change]), EXCLUSIONS)
    assert inv.entries[0].classification == "invalid_mode"


def test_non_string_mode_is_invalid_mode():
    inv = inventory.build_inventory(_plan([_change(mode=7)]), EXCLUSIONS)
    assert inv.entries[0].classification == "invalid_mode"


def test_forget_action_is_invalid_action():
    inv = inventory.build_inventory(_plan([_change(actions=("forget",))]), EXCLUSIONS)
    assert inv.entries[0].classification == "invalid_action"
    assert inv.entries[0].expected_outcome == "UNEVALUATED"


def test_forget_create_is_invalid_action():
    inv = inventory.build_inventory(_plan([_change(actions=("forget", "create"))]), EXCLUSIONS)
    assert inv.entries[0].classification == "invalid_action"


def test_configured_explicitly_disabled_resource_is_inventoried():
    configuration = [
        {
            "address": "aws_vpc_security_group_ingress_rule.disabled",
            "mode": "managed",
            "type": "aws_vpc_security_group_ingress_rule",
            "name": "disabled",
            "count_expression": {"constant_value": 0},
        }
    ]
    inv = inventory.build_inventory(_plan([_change()], configuration=configuration), EXCLUSIONS)
    classes = {e.classification for e in inv.entries}
    assert "configured_without_change_record" in classes
    entry = next(e for e in inv.entries if e.classification == "configured_without_change_record")
    assert entry.expected_outcome == "UNEVALUATED"


def test_configured_reference_count_is_not_treated_as_disabled():
    configuration = [
        {
            "address": "aws_vpc_security_group_ingress_rule.anchor",
            "mode": "managed",
            "type": "aws_vpc_security_group_ingress_rule",
            "name": "anchor",
            "count_expression": {"references": ["var.unknown_port"]},
        }
    ]
    inv = inventory.build_inventory(_plan([_change()], configuration=configuration), EXCLUSIONS)
    assert all(e.classification != "configured_without_change_record" for e in inv.entries)


def test_removed_prior_state_resource_is_inventoried():
    prior = [
        {
            "address": "aws_vpc_security_group_ingress_rule.gone",
            "mode": "managed",
            "type": "aws_vpc_security_group_ingress_rule",
            "name": "gone",
        }
    ]
    inv = inventory.build_inventory(_plan([_change()], prior=prior), EXCLUSIONS)
    entry = next(e for e in inv.entries if e.classification == "removed_without_change_record")
    assert entry.expected_outcome == "UNEVALUATED"
    assert entry.action == "delete"


def test_managed_noop_has_no_coverage_key():
    inv = inventory.build_inventory(_plan([_change(actions=("no-op",))]), EXCLUSIONS)
    assert inv.entries == ()
