package inf_e1

import rego.v1

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

ingress_decisions := {"INF-001", "INF-002"}
egress_decisions := {"INF-003"}
all_decisions := {"INF-001", "INF-002", "INF-003"}

private_v4 := {
	"10.0.0.0/8",
	"172.16.0.0/12",
	"192.168.0.0/16",
	"127.0.0.0/8",
	"169.254.0.0/16",
}

private_v6 := {
	"::1/128",
	"fe80::/10",
	"fc00::/7",
	"2001:db8::/32",
}

resource_changes := object.get(input, "resource_changes", [])

# ---------------------------------------------------------------------------
# Type and action classification
# ---------------------------------------------------------------------------

is_supported(t) if t == "aws_vpc_security_group_ingress_rule"
is_supported(t) if t == "aws_vpc_security_group_egress_rule"

is_excluded(t) if {
	some excluded in data.excluded_resource_types
	excluded == t
}

type_class(t) := "supported_ingress" if t == "aws_vpc_security_group_ingress_rule"
type_class(t) := "supported_egress" if t == "aws_vpc_security_group_egress_rule"

type_class(t) := "excluded" if {
	not is_supported(t)
	is_excluded(t)
}

type_class(t) := "unknown" if {
	not is_supported(t)
	not is_excluded(t)
}

decisions_for_class("supported_ingress") := ingress_decisions
decisions_for_class("supported_egress") := egress_decisions
decisions_for_class("unknown") := all_decisions

change_of(change) := object.get(change, "change", {})
after_of(change) := object.get(change_of(change), "after", {})
after_unknown_of(change) := object.get(change_of(change), "after_unknown", {})
change_type(change) := object.get(change, "type", null)
change_address(change) := object.get(change, "address", "")

normalize_action(actions) := "create" if actions == ["create"]
normalize_action(actions) := "update" if actions == ["update"]
normalize_action(actions) := "delete" if actions == ["delete"]
normalize_action(actions) := "replace" if actions == ["delete", "create"]
normalize_action(actions) := "replace" if actions == ["create", "delete"]
normalize_action(actions) := "none" if actions == ["no-op"]
normalize_action(actions) := "none" if actions == ["read"]

normalize_action(actions) := "invalid" if {
	not known_action(actions)
	not no_coverage_action(actions)
}

known_action(actions) if actions == ["create"]
known_action(actions) if actions == ["update"]
known_action(actions) if actions == ["delete"]
known_action(actions) if actions == ["delete", "create"]
known_action(actions) if actions == ["create", "delete"]

no_coverage_action(actions) if actions == ["no-op"]
no_coverage_action(actions) if actions == ["read"]

change_action(change) := normalize_action(object.get(change_of(change), "actions", null))

is_unknown_field(change, field) if {
	object.get(after_unknown_of(change), field, false) == true
}

# ---------------------------------------------------------------------------
# CIDR and field helpers
# ---------------------------------------------------------------------------

valid_v4(cidr) if net.cidr_contains("0.0.0.0/0", cidr)
valid_v6(cidr) if net.cidr_contains("::/0", cidr)

is_private_v4(cidr) if {
	some private in private_v4
	net.cidr_contains(private, cidr)
}

is_private_v6(cidr) if {
	some private in private_v6
	net.cidr_contains(private, cidr)
}

is_public_v4(cidr) if {
	valid_v4(cidr)
	not is_private_v4(cidr)
}

is_public_v6(cidr) if {
	valid_v6(cidr)
	not is_private_v6(cidr)
}

cidr_v4_ok(after) if {
	cidr := object.get(after, "cidr_ipv4", null)
	cidr == null
}

cidr_v4_ok(after) if {
	cidr := object.get(after, "cidr_ipv4", null)
	cidr != null
	valid_v4(cidr)
}

cidr_v6_ok(after) if {
	cidr := object.get(after, "cidr_ipv6", null)
	cidr == null
}

cidr_v6_ok(after) if {
	cidr := object.get(after, "cidr_ipv6", null)
	cidr != null
	valid_v6(cidr)
}

has_source(after) if object.get(after, "cidr_ipv4", null) != null
has_source(after) if object.get(after, "cidr_ipv6", null) != null
has_source(after) if object.get(after, "prefix_list_id", null) != null
has_source(after) if object.get(after, "referenced_security_group_id", null) != null

unsupported_source(after) if object.get(after, "prefix_list_id", null) != null
unsupported_source(after) if object.get(after, "referenced_security_group_id", null) != null

source_complete(after) if {
	has_source(after)
	not unsupported_source(after)
	cidr_v4_ok(after)
	cidr_v6_ok(after)
}

public_ingress(after) if {
	cidr := object.get(after, "cidr_ipv4", null)
	cidr != null
	is_public_v4(cidr)
}

public_ingress(after) if {
	cidr := object.get(after, "cidr_ipv6", null)
	cidr != null
	is_public_v6(cidr)
}

public_egress(after) if public_ingress(after)

full_public(after) if object.get(after, "cidr_ipv4", null) == "0.0.0.0/0"
full_public(after) if object.get(after, "cidr_ipv6", null) == "::/0"

protocol_known(p) if p in {"-1", "all", "tcp", "6", "udp", "17", "icmp", "icmpv6"}
protocol_all(p) if p == "-1"
protocol_all(p) if p == "all"
protocol_tcp(p) if p == "tcp"
protocol_tcp(p) if p == "6"
protocol_udp(p) if p == "udp"
protocol_udp(p) if p == "17"
protocol_icmp(p) if p == "icmp"
protocol_icmp(p) if p == "icmpv6"

ports_valid(after) if {
	from := object.get(after, "from_port", null)
	to := object.get(after, "to_port", null)
	is_number(from)
	is_number(to)
	from >= 0
	to >= from
}

ports_ok(after, protocol) if protocol_all(protocol)

ports_ok(after, protocol) if {
	not protocol_all(protocol)
	ports_valid(after)
}

port_hits(after, port) if {
	from := object.get(after, "from_port", null)
	to := object.get(after, "to_port", null)
	is_number(from)
	is_number(to)
	from <= port
	to >= port
}

admin_port_hit(after) if {
	protocol := object.get(after, "ip_protocol", null)
	protocol_all(protocol)
}

admin_port_hit(after) if {
	protocol := object.get(after, "ip_protocol", null)
	protocol_tcp(protocol)
	port_hits(after, 22)
}

admin_port_hit(after) if {
	protocol := object.get(after, "ip_protocol", null)
	protocol_tcp(protocol)
	port_hits(after, 3389)
}

database_port_hit(after) if {
	protocol := object.get(after, "ip_protocol", null)
	protocol_all(protocol)
}

database_port_hit(after) if {
	protocol := object.get(after, "ip_protocol", null)
	protocol_tcp(protocol)
	port_hits(after, 5432)
}

database_port_hit(after) if {
	protocol := object.get(after, "ip_protocol", null)
	protocol_tcp(protocol)
	port_hits(after, 3306)
}

ingress_complete(change) if {
	is_object(after_of(change))
	not is_unknown_field(change, "cidr_ipv4")
	not is_unknown_field(change, "cidr_ipv6")
	not is_unknown_field(change, "ip_protocol")
	not is_unknown_field(change, "from_port")
	not is_unknown_field(change, "to_port")
	not is_unknown_field(change, "prefix_list_id")
	not is_unknown_field(change, "referenced_security_group_id")
	not is_unknown_field(change, "security_group_id")
	after := after_of(change)
	object.get(after, "security_group_id", null) != null
	source_complete(after)
	protocol := object.get(after, "ip_protocol", null)
	protocol_known(protocol)
	ports_ok(after, protocol)
}

egress_partial_public_all(change) if {
	after := after_of(change)
	protocol := object.get(after, "ip_protocol", null)
	protocol_all(protocol)
	public_egress(after)
	not full_public(after)
}

egress_complete(change) if {
	is_object(after_of(change))
	not is_unknown_field(change, "cidr_ipv4")
	not is_unknown_field(change, "cidr_ipv6")
	not is_unknown_field(change, "ip_protocol")
	not is_unknown_field(change, "from_port")
	not is_unknown_field(change, "to_port")
	not is_unknown_field(change, "prefix_list_id")
	not is_unknown_field(change, "referenced_security_group_id")
	not is_unknown_field(change, "security_group_id")
	after := after_of(change)
	object.get(after, "security_group_id", null) != null
	source_complete(after)
	protocol := object.get(after, "ip_protocol", null)
	protocol_known(protocol)
	ports_ok(after, protocol)
	not egress_partial_public_all(change)
}

# ---------------------------------------------------------------------------
# Violations
# ---------------------------------------------------------------------------

admin_violation(change) := violation if {
	type_class(change_type(change)) == "supported_ingress"
	change_action(change) in {"create", "update", "replace"}
	ingress_complete(change)
	after := after_of(change)
	public_ingress(after)
	admin_port_hit(after)
	violation := {
		"decision_id": "INF-001",
		"resource_address": change_address(change),
		"change_action": change_action(change),
		"reason": "public ingress on administrative port 22 or 3389",
	}
}

database_violation(change) := violation if {
	type_class(change_type(change)) == "supported_ingress"
	change_action(change) in {"create", "update", "replace"}
	ingress_complete(change)
	after := after_of(change)
	public_ingress(after)
	database_port_hit(after)
	violation := {
		"decision_id": "INF-002",
		"resource_address": change_address(change),
		"change_action": change_action(change),
		"reason": "public ingress on database port 5432 or 3306",
	}
}

egress_violation(change) := violation if {
	type_class(change_type(change)) == "supported_egress"
	change_action(change) in {"create", "update", "replace"}
	egress_complete(change)
	after := after_of(change)
	protocol := object.get(after, "ip_protocol", null)
	protocol_all(protocol)
	full_public(after)
	violation := {
		"decision_id": "INF-003",
		"resource_address": change_address(change),
		"change_action": change_action(change),
		"reason": "unrestricted egress to 0.0.0.0/0 or ::/0",
	}
}

violations contains violation if {
	is_array(resource_changes)
	some change in resource_changes
	violation := admin_violation(change)
}

violations contains violation if {
	is_array(resource_changes)
	some change in resource_changes
	violation := database_violation(change)
}

violations contains violation if {
	is_array(resource_changes)
	some change in resource_changes
	violation := egress_violation(change)
}

# ---------------------------------------------------------------------------
# Incomplete evaluations and input errors
# ---------------------------------------------------------------------------

incomplete contains record if {
	is_array(resource_changes)
	some change in resource_changes
	type_class(change_type(change)) == "supported_ingress"
	change_action(change) in {"create", "update", "replace"}
	some decision in ingress_decisions
	not ingress_complete(change)
	record := {
		"decision_id": decision,
		"resource_address": change_address(change),
		"change_action": change_action(change),
		"reason": "supported ingress resource has unknown or incomplete fields",
	}
}

incomplete contains record if {
	is_array(resource_changes)
	some change in resource_changes
	type_class(change_type(change)) == "supported_egress"
	change_action(change) in {"create", "update", "replace"}
	some decision in egress_decisions
	not egress_complete(change)
	record := {
		"decision_id": decision,
		"resource_address": change_address(change),
		"change_action": change_action(change),
		"reason": "supported egress resource has unknown, partial-public, or incomplete fields",
	}
}

input_errors contains record if {
	not is_array(resource_changes)
	record := {
		"resource_address": null,
		"change_action": "invalid",
		"reason": "resource_changes is missing or not a list",
	}
}

input_errors contains record if {
	is_array(resource_changes)
	some change in resource_changes
	change_action(change) == "invalid"
	record := {
		"resource_address": change_address(change),
		"change_action": "invalid",
		"reason": "unrecognized Terraform action list",
	}
}

# ---------------------------------------------------------------------------
# Coverage
# ---------------------------------------------------------------------------

coverage_record(change, decision, action, "unknown") := {
	"decision_id": decision,
	"resource_address": change_address(change),
	"change_action": action,
	"outcome": "UNEVALUATED",
	"reason_code": "unknown_or_unsupported_resource_type",
	"reason": "resource type is not supported and not explicitly excluded",
}

coverage_record(change, decision, action, class) := {
	"decision_id": decision,
	"resource_address": change_address(change),
	"change_action": action,
	"outcome": "EXCLUDED",
	"reason_code": "supported_delete_no_post_state",
	"reason": "supported deletion has no post-change resource",
} if {
	class in {"supported_ingress", "supported_egress"}
	action == "delete"
}

coverage_record(change, decision, action, class) := {
	"decision_id": decision,
	"resource_address": change_address(change),
	"change_action": action,
	"outcome": "APPLIED",
	"reason_code": "supported_resource_evaluated",
	"reason": "supported change is in decision scope",
} if {
	class in {"supported_ingress", "supported_egress"}
	action in {"create", "update", "replace"}
}

coverage_for_change(change) := [] if {
	type_class(change_type(change)) == "excluded"
}

coverage_for_change(change) := [] if {
	change_action(change) in {"none", "invalid"}
}

coverage_for_change(change) := records if {
	class := type_class(change_type(change))
	class != "excluded"
	action := change_action(change)
	action != "none"
	action != "invalid"
	records := [record |
		some decision in decisions_for_class(class)
		record := coverage_record(change, decision, action, class)
	]
}

coverage := [record |
	is_array(resource_changes)
	some change in resource_changes
	some record in coverage_for_change(change)
]

# ---------------------------------------------------------------------------
# Decision documents
# ---------------------------------------------------------------------------

violations_for(decision) := [violation |
	some violation in violations
	violation.decision_id == decision
]

coverage_for_decision(decision) := [record |
	some record in coverage
	record.decision_id == decision
]

incomplete_for(decision) := [record |
	some record in incomplete
	record.decision_id == decision
]

any_unevaluated(decision) if {
	some record in coverage_for_decision(decision)
	record.outcome == "UNEVALUATED"
}

status_for(decision) := "BLOCK" if count(violations_for(decision)) > 0

status_for(decision) := "UNEVALUATED" if {
	count(violations_for(decision)) == 0
	count(input_errors) > 0
}

status_for(decision) := "UNEVALUATED" if {
	count(violations_for(decision)) == 0
	count(input_errors) == 0
	count(incomplete_for(decision)) > 0
}

status_for(decision) := "UNEVALUATED" if {
	count(violations_for(decision)) == 0
	count(input_errors) == 0
	count(incomplete_for(decision)) == 0
	any_unevaluated(decision)
}

status_for(decision) := "PASS" if {
	count(violations_for(decision)) == 0
	count(input_errors) == 0
	count(incomplete_for(decision)) == 0
	not any_unevaluated(decision)
}

decision_doc(decision) := {
	"status": status_for(decision),
	"violations": violations_for(decision),
	"coverage": coverage_for_decision(decision),
	"incomplete": incomplete_for(decision),
	"input_errors": [record | some record in input_errors],
}

admin_decision := decision_doc("INF-001")
database_decision := decision_doc("INF-002")
egress_decision := decision_doc("INF-003")
