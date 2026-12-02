"""Standalone DNS/TCP reachability probe used inside the isolated container."""
from __future__ import annotations

import json
import socket
import sys


def main() -> int:
    result = {}
    try:
        socket.getaddrinfo("example.com", 443)
        result["dns"] = "resolved"
    except OSError as exc:
        result["dns"] = f"blocked:{type(exc).__name__}"
    sock = None
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(2)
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
    print(json.dumps(result, sort_keys=True))
    return 0 if result["blocked"] else 1


if __name__ == "__main__":
    sys.exit(main())
