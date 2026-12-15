"""Mode-aware OpenTofu inventory and independent coverage input.

Phase 0's ``build_inventory`` assumes Terraform's managed-only envelope. This
module reuses the Phase 0 dataclasses and coverage/applicability functions but
builds an OpenTofu inventory that never drops data, ephemeral, disabled or
removed resources.
"""
from __future__ import annotations

from typing import Any

from adapter_ot.phase0_reuse import phase0_adapter

DECISIONS = ("INF-001", "INF-002", "INF-003")
INGRESS_DECISIONS = ("INF-001", "INF-002")
EGRESS_DECISIONS = ("INF-003",)
SUPPORTED_INGRESS = "aws_vpc_security_group_ingress_rule"
SUPPORTED_EGRESS = "aws_vpc_security_group_egress_rule"
SUPPORTED_TYPES = (SUPPORTED_INGRESS, SUPPORTED_EGRESS)
VALID_MODES = frozenset({"managed", "data", "ephemeral"})
CONFIGURED_REASON = "configured resource has no plan change record"
REMOVED_REASON = "resource exists in prior state without a plan change record"
NON_MANAGED_REASON = "data or ephemeral mode is not evaluated by this experiment"
INVALID_MODE_REASON = "resource mode is missing, unknown or not a string"


def _decisions_for(type_name: Any) -> tuple[str, ...]:
    if type_name == SUPPORTED_INGRESS:
        return INGRESS_DECISIONS
    if type_name == SUPPORTED_EGRESS:
        return EGRESS_DECISIONS
    return DECISIONS


def _base_address(address: Any) -> str:
    if not isinstance(address, str):
        return ""
    return address.split("[", 1)[0]


def _explicitly_disabled(block: dict[str, Any]) -> bool:
    expressions = block.get("expressions")
    if isinstance(expressions, dict):
        enabled = expressions.get("enabled")
        if isinstance(enabled, dict) and enabled.get("constant_value") is False:
            return True
    count = block.get("count_expression")
    if isinstance(count, dict) and count.get("constant_value") == 0:
        return True
    each = block.get("for_each_expression")
    return isinstance(each, dict) and each.get("constant_value") in ({}, [])


def _entry(
    *,
    address: str,
    type_name: str,
    action: str,
    classification: str,
    decisions: tuple[str, ...],
    expected_outcome: str | None,
    reason: str,
    reason_code: str | None = None,
):
    return phase0_adapter.InventoryEntry(
        address=address,
        resource_type=type_name,
        action=action,
        classification=classification,
        decisions=decisions,
        expected_outcome=expected_outcome,
        reason=reason,
        reason_code=reason_code,
    )


def build_inventory(plan: Any, exclusions: tuple[frozenset[str], frozenset[str]]):
    """Return a Phase 0 ``Inventory`` with OpenTofu mode semantics."""
    excluded_types, unsupported_types = exclusions
    entries = []
    errors: list[dict[str, Any]] = []
    if not isinstance(plan, dict):
        return phase0_adapter.Inventory(
            (), ({"reason": "plan is not a JSON object"},), excluded_types, unsupported_types
        )

    changes = plan.get("resource_changes")
    if not isinstance(changes, list):
        errors.append({"reason": "resource_changes is missing or not a list"})
        changes = []

    change_base_addresses: set[str] = set()
    for index, change in enumerate(changes):
        if not isinstance(change, dict):
            errors.append({"reason": f"resource_changes[{index}] is not an object"})
            continue
        address = change.get("address")
        type_name = change.get("type")
        if not isinstance(address, str) or not isinstance(type_name, str):
            errors.append({"reason": f"resource_changes[{index}] lacks a valid address/type"})
            continue
        change_base_addresses.add(_base_address(address))
        raw_change = change.get("change") if isinstance(change.get("change"), dict) else {}
        raw_actions = raw_change.get("actions")
        mode = change.get("mode")
        action, action_reason = phase0_adapter.normalize_action(raw_actions)

        if not isinstance(mode, str) or mode not in VALID_MODES:
            entry = _entry(
                address=address,
                type_name=type_name,
                action="invalid",
                classification="invalid_mode",
                decisions=_decisions_for(type_name),
                expected_outcome="UNEVALUATED",
                reason=INVALID_MODE_REASON,
                reason_code="invalid_mode",
            )
            entries.append(entry)
            errors.append(entry.as_dict())
            continue

        if action == "invalid":
            entry = _entry(
                address=address,
                type_name=type_name,
                action="invalid",
                classification="invalid_action",
                decisions=_decisions_for(type_name),
                expected_outcome="UNEVALUATED",
                reason=action_reason,
                reason_code="invalid_action",
            )
            entries.append(entry)
            errors.append(entry.as_dict())
            continue

        if action is None:
            if mode == "managed":
                continue
            action = "read" if raw_actions == ["read"] else "no-op"
            entries.append(
                _entry(
                    address=address,
                    type_name=type_name,
                    action=action,
                    classification="non_managed_mode",
                    decisions=_decisions_for(type_name),
                    expected_outcome="UNEVALUATED",
                    reason=NON_MANAGED_REASON,
                    reason_code="non_managed_mode",
                )
            )
            continue

        if mode in {"data", "ephemeral"}:
            if type_name in excluded_types:
                entries.append(
                    _entry(
                        address=address,
                        type_name=type_name,
                        action=action,
                        classification="explicitly_excluded",
                        decisions=(),
                        expected_outcome=None,
                        reason="resource type is on the reviewed exclusion list",
                    )
                )
            else:
                entries.append(
                    _entry(
                        address=address,
                        type_name=type_name,
                        action=action,
                        classification="non_managed_mode",
                        decisions=_decisions_for(type_name),
                        expected_outcome="UNEVALUATED",
                        reason=NON_MANAGED_REASON,
                        reason_code="non_managed_mode",
                    )
                )
            continue

        if type_name == SUPPORTED_INGRESS:
            classification = "supported_ingress"
            decisions = INGRESS_DECISIONS
        elif type_name == SUPPORTED_EGRESS:
            classification = "supported_egress"
            decisions = EGRESS_DECISIONS
        elif type_name in excluded_types:
            entries.append(
                _entry(
                    address=address,
                    type_name=type_name,
                    action=action,
                    classification="explicitly_excluded",
                    decisions=(),
                    expected_outcome=None,
                    reason="resource type is on the reviewed exclusion list",
                )
            )
            continue
        else:
            classification = "unknown_or_unsupported"
            decisions = DECISIONS

        if classification == "unknown_or_unsupported":
            entries.append(
                _entry(
                    address=address,
                    type_name=type_name,
                    action=action,
                    classification=classification,
                    decisions=decisions,
                    expected_outcome="UNEVALUATED",
                    reason="resource type is not supported and not explicitly excluded",
                    reason_code="unknown_or_unsupported_resource_type",
                )
            )
        elif action == "delete":
            entries.append(
                _entry(
                    address=address,
                    type_name=type_name,
                    action=action,
                    classification=classification,
                    decisions=decisions,
                    expected_outcome="EXCLUDED",
                    reason="supported deletion has no post-change resource",
                    reason_code="supported_delete_no_post_state",
                )
            )
        else:
            entries.append(
                _entry(
                    address=address,
                    type_name=type_name,
                    action=action,
                    classification=classification,
                    decisions=decisions,
                    expected_outcome="APPLIED",
                    reason="supported change is in decision scope",
                    reason_code="supported_resource_evaluated",
                )
            )

    # Configured but not planned: only explicit disabled markers are treated as
    # inventory under R3.7-A. A generic for_each/count expression is not enough,
    # because the frozen module intentionally carries zero-instance anchors.
    configuration = plan.get("configuration")
    root_module = configuration.get("root_module") if isinstance(configuration, dict) else None
    configured = root_module.get("resources") if isinstance(root_module, dict) else None
    if isinstance(configured, list):
        for block in configured:
            if not isinstance(block, dict):
                continue
            address = block.get("address")
            type_name = block.get("type")
            mode = block.get("mode")
            if not isinstance(address, str) or not isinstance(type_name, str):
                continue
            if _base_address(address) in change_base_addresses:
                continue
            if not _explicitly_disabled(block):
                continue
            if mode not in VALID_MODES:
                continue
            decisions = () if type_name in excluded_types else _decisions_for(type_name)
            entries.append(
                _entry(
                    address=address,
                    type_name=type_name,
                    action="no-op",
                    classification="configured_without_change_record",
                    decisions=decisions,
                    expected_outcome="UNEVALUATED",
                    reason=CONFIGURED_REASON,
                    reason_code="configured_without_change_record",
                )
            )

    # Prior state without a change record: R3.7-B. A real delete change is
    # handled above as a supported deletion and is not duplicated here.
    prior_state = plan.get("prior_state")
    prior_values = prior_state.get("values") if isinstance(prior_state, dict) else None
    prior_root = prior_values.get("root_module") if isinstance(prior_values, dict) else None
    prior_resources = prior_root.get("resources") if isinstance(prior_root, dict) else None
    if isinstance(prior_resources, list):
        for block in prior_resources:
            if not isinstance(block, dict):
                continue
            address = block.get("address")
            type_name = block.get("type")
            if not isinstance(address, str) or not isinstance(type_name, str):
                continue
            if _base_address(address) in change_base_addresses:
                continue
            decisions = () if type_name in excluded_types else _decisions_for(type_name)
            entries.append(
                _entry(
                    address=address,
                    type_name=type_name,
                    action="delete",
                    classification="removed_without_change_record",
                    decisions=decisions,
                    expected_outcome="UNEVALUATED",
                    reason=REMOVED_REASON,
                    reason_code="removed_without_change_record",
                )
            )

    return phase0_adapter.Inventory(
        tuple(entries), tuple(errors), excluded_types, unsupported_types
    )


def inventory_as_dict(inventory) -> dict[str, Any]:
    """Full inventory view, including non-managed and non-standard classes."""
    return {
        "entries": [entry.as_dict() for entry in inventory.entries],
        "input_errors": list(inventory.input_errors),
        "excluded_types": sorted(inventory.excluded_types),
        "unsupported_types": sorted(inventory.unsupported_types),
    }
