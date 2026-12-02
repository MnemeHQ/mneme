locals {
  ingress = { for rule in var.ingress_rules : rule.key => rule }
  egress  = { for rule in var.egress_rules : rule.key => rule }
}

resource "aws_vpc_security_group_ingress_rule" "ingress" {
  for_each = local.ingress

  security_group_id = var.security_group_id
  cidr_ipv4         = try(each.value.cidr_ipv4, null)
  cidr_ipv6         = try(each.value.cidr_ipv6, null)
  from_port         = try(each.value.from_port, null)
  to_port           = try(each.value.to_port, null)
  ip_protocol       = each.value.ip_protocol
  description       = try(each.value.description, null)
}

resource "aws_vpc_security_group_egress_rule" "egress" {
  for_each = local.egress

  security_group_id = var.security_group_id
  cidr_ipv4         = try(each.value.cidr_ipv4, null)
  cidr_ipv6         = try(each.value.cidr_ipv6, null)
  from_port         = try(each.value.from_port, null)
  to_port           = try(each.value.to_port, null)
  ip_protocol       = each.value.ip_protocol
  description       = try(each.value.description, null)
}

resource "aws_vpc_security_group_ingress_rule" "unknown_anchor" {
  count = var.unknown_port ? 1 : 0

  security_group_id = var.security_group_id
  cidr_ipv4         = "10.0.0.0/8"
  from_port         = 443
  to_port           = 443
  ip_protocol       = "tcp"
}

resource "aws_vpc_security_group_ingress_rule" "unknown_port" {
  count = var.unknown_port ? 1 : 0

  security_group_id = var.security_group_id
  cidr_ipv4         = "0.0.0.0/0"
  from_port         = length(aws_vpc_security_group_ingress_rule.unknown_anchor[0].id)
  to_port           = length(aws_vpc_security_group_ingress_rule.unknown_anchor[0].id)
  ip_protocol       = "tcp"
}
