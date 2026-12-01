"""Measured network-isolation gate for the Phase 0 experiment.

Native Windows execution cannot enforce OS-level network isolation without
administrator firewall changes. The supported final-run mechanism is a Docker
container started with ``--network none``. This module measures the actual
container network state (DNS and TCP must both fail) and fails closed when the
final matrix is requested without a verified isolated record.
"""
from __future__ import annotations

import socket
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from adapter.primitives import is_digest, load_json

MODE_CONTAINER_NONE = "docker_network_none"
MODE_NATIVE_UNVERIFIED = "native_unverified"
MODE_CAPABILITIES_ONLY = "native_capabilities_only"


def probe_network(timeout: float = 2.0) -> dict[str, Any]:
    """Return the observed DNS and TCP reachability of the current process."""
    result: dict[str, Any] = {}
    try:
        socket.getaddrinfo("example.com", 443)
        result["dns"] = "resolved"
    except OSError as exc:
        result["dns"] = f"blocked:{type(exc).__name__}"
    sock = None
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        sock.connect(("1.1.1.1", 443))
        result["tcp"] = "connected"
    except OSError as exc:
        result["tcp"] = f"blocked:{type(exc).__name__}"
    finally:
        if sock is not None:
            sock.close()
    result["blocked"] = result["dns"].startswith("blocked:") and result["tcp"].startswith(
        "blocked:"
    )
    return result


@dataclass(frozen=True)
class IsolationVerification:
    verified: bool
    mode: str
    problems: tuple[str, ...]
    record: dict[str, Any]

    def as_dict(self) -> dict[str, Any]:
        return {
            "verified": self.verified,
            "mode": self.mode,
            "problems": list(self.problems),
            "record": self.record,
        }


def unverified_record(reason: str) -> dict[str, Any]:
    return {
        "mode": MODE_NATIVE_UNVERIFIED,
        "verified": False,
        "reason": reason,
        "probe": {},
    }


def load_isolation_record(
    path: Path | None,
    *,
    expected_image: str | None,
    expected_opa_sha256: str | None,
    require: bool,
) -> IsolationVerification:
    problems: list[str] = []
    if path is None:
        if require:
            problems.append("no isolation record was supplied for a final run")
        return IsolationVerification(
            False,
            MODE_NATIVE_UNVERIFIED,
            tuple(problems),
            unverified_record("no isolation record"),
        )
    try:
        record = load_json(path)
    except (OSError, ValueError) as exc:
        return IsolationVerification(
            False,
            MODE_NATIVE_UNVERIFIED,
            (f"isolation record unreadable: {exc}",),
            unverified_record("unreadable isolation record"),
        )
    if not isinstance(record, dict):
        return IsolationVerification(
            False,
            MODE_NATIVE_UNVERIFIED,
            ("isolation record is not an object",),
            unverified_record("malformed isolation record"),
        )
    mode = record.get("mode")
    if mode != MODE_CONTAINER_NONE:
        problems.append(f"isolation mode is {mode!r}, not {MODE_CONTAINER_NONE!r}")
    if record.get("network_mode") != "none":
        problems.append("isolation record network_mode is not 'none'")
    if expected_image and record.get("container_image") != expected_image:
        problems.append("isolation record container image is not the approved image")
    if expected_opa_sha256:
        if record.get("opa_linux_amd64_sha256") != expected_opa_sha256:
            problems.append("isolation record Linux OPA hash is not approved")
        elif not is_digest(record.get("opa_linux_amd64_sha256")):
            problems.append("isolation record Linux OPA hash is malformed")
    probe = record.get("probe")
    if not isinstance(probe, dict):
        problems.append("isolation record has no network probe")
    elif not (
        str(probe.get("dns", "")).startswith("blocked:")
        and str(probe.get("tcp", "")).startswith("blocked:")
    ):
        problems.append("isolation probe did not show both DNS and TCP blocked")
    if record.get("verified") is not True:
        problems.append("isolation record is not marked verified")
    if require and problems:
        return IsolationVerification(False, str(mode), tuple(problems), record)
    return IsolationVerification(not problems, str(mode), tuple(problems), record)
