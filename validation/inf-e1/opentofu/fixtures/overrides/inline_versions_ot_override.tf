terraform {
  # H2-A fixture-generation amendment: explicit approved provider identity for
  # the inline security-group module. Required_version remains OpenTofu 1.13.11.
  required_version = "= 1.13.11"

  required_providers {
    aws = {
      source  = "registry.terraform.io/hashicorp/aws"
      version = "= 6.74.0"
    }
  }
}
