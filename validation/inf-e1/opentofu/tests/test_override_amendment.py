from __future__ import annotations

import hashlib
import re
from pathlib import Path

from conftest import OT_ROOT, PHASE0_ROOT

OVERRIDE = OT_ROOT / "fixtures" / "overrides" / "versions_ot_override.tf"
INLINE_OVERRIDE = OT_ROOT / "fixtures" / "overrides" / "inline_versions_ot_override.tf"
BASE = PHASE0_ROOT / "terraform" / "versions.tf"


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_base_module_uses_short_provider_source():
    text = _text(BASE)
    assert 'source  = "hashicorp/aws"' in text
    assert 'required_version = "= 1.17.2"' in text


def test_override_explicitly_pins_provider_identity():
    for path in (OVERRIDE, INLINE_OVERRIDE):
        text = _text(path)
        assert 'required_version = "= 1.13.11"' in text
        assert re.search(r'source\s*=\s*"registry\.terraform\.io/hashicorp/aws"', text)
        assert re.search(r'version\s*=\s*"= 6\.74\.0"', text)
        assert "hashicorp/aws" in text


def test_override_merge_model_keeps_approved_provider_identity():
    # OpenTofu/Terraform override files merge top-level blocks and override the
    # required_providers map entry by local name. The override must therefore
    # replace the base short source with the approved registry identity.
    base = _text(BASE)
    override = _text(OVERRIDE)
    assert 'source  = "hashicorp/aws"' in base
    assert 'source  = "registry.terraform.io/hashicorp/aws"' in override
    assert 'required_version = "= 1.13.11"' in override
    assert 'version = "= 6.74.0"' in override


def test_override_hash_matches_smoke_pin():
    from fixtures.h2a_p1_smoke import OVERRIDE_SHA256

    assert hashlib.sha256(OVERRIDE.read_bytes()).hexdigest() == OVERRIDE_SHA256
