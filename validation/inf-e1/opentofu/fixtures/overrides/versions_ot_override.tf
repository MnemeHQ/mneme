terraform {
  # H2-A fixture-generation amendment: make the approved provider identity
  # explicit so OpenTofu does not normalize "hashicorp/aws" through
  # registry.opentofu.org. This override merges with the frozen Phase 0 module;
  # only required_version and the aws required_providers entry are overridden.
  required_version = "= 1.13.11"

  required_providers {
    aws = {
      source  = "registry.terraform.io/hashicorp/aws"
      version = "= 6.74.0"
    }
  }
}
