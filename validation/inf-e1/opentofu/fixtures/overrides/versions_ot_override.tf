terraform {
  # OpenTofu fixture-generation override. The frozen Phase 0 source module pins
  # Terraform = 1.17.2; OpenTofu 1.13.11 cannot satisfy that constraint.
  # Only this toolchain constraint is overridden; provider source and version
  # remain registry.terraform.io/hashicorp/aws = 6.74.0.
  required_version = "= 1.13.11"
}
