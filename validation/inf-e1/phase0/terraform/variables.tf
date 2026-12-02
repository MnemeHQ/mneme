variable "security_group_id" {
  type    = string
  default = "sg-0123456789abcdef0"
}

variable "ingress_rules" {
  type = list(object({
    key         = string
    cidr_ipv4   = optional(string)
    cidr_ipv6   = optional(string)
    from_port   = optional(number)
    to_port     = optional(number)
    ip_protocol = string
    description = optional(string)
  }))
  default = []
}

variable "egress_rules" {
  type = list(object({
    key         = string
    cidr_ipv4   = optional(string)
    cidr_ipv6   = optional(string)
    from_port   = optional(number)
    to_port     = optional(number)
    ip_protocol = string
    description = optional(string)
  }))
  default = []
}

variable "unknown_port" {
  type    = bool
  default = false
}
