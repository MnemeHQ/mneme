# Pinned Terraform fixture generation

This directory generates Phase 0 plan JSON with Terraform 1.17.2 and AWS
provider 6.74.0. It never applies, refreshes, or calls AWS.

## Offline CLI config

Use a `*.tfrc` file (Windows requires that spelling for
`TF_CLI_CONFIG_FILE`) with a filesystem mirror containing
`terraform-provider-aws_6.74.0_windows_amd64.zip`:

```hcl
disable_checkpoint = true

provider_installation {
  filesystem_mirror {
    path    = "<toolchain-root>/provider-mirror"
    include = ["registry.terraform.io/hashicorp/aws"]
  }
}
```

Then:

```text
terraform init -input=false
python generate_create_plans.py --terraform <terraform.exe> --out-dir ../fixtures --temp-dir <temp>
python generate_state_plans.py --terraform <terraform.exe> --out-dir ../fixtures --temp-dir <temp>
```

`generate_create_plans.py` covers create cases. `generate_state_plans.py` covers
update/delete cases using the synthetic state files in `states/`. The state
files are fixture state, not cloud state. The generated plan files are committed
under `../fixtures/` and described in `../fixtures/PROVENANCE.json`.

The provider block uses dummy static credentials plus
`skip_credentials_validation`, `skip_requesting_account_id`, and
`skip_metadata_api_check`; no AWS API call is made at plan time.

The matrix enforces the Terraform binary, provider archive and provider lock
hashes from [`../toolchain.lock.json`](../toolchain.lock.json), and the plan
generation metadata recorded in `../fixtures/PROVENANCE.json`. A final run
requires the approved Terraform and provider archives to be supplied for hash
verification before the matrix starts.
