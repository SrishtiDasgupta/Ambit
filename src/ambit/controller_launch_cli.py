"""Start or inspect an approved controller run using its public run selector."""

from __future__ import annotations

import argparse
import json
import socket
import sys
from pathlib import Path

from .controller_capture import _canonical
from .controller_capture_transport import peer_identity, receive_line


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("start", "status"))
    parser.add_argument("run_id")
    parser.add_argument("--socket", type=Path, required=True)
    arguments = parser.parse_args(argv)
    try:
        if not arguments.socket.is_absolute() or ".." in arguments.socket.parts:
            raise ValueError("controller launch socket path is invalid")
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(10)
            connection.connect(str(arguments.socket))
            if peer_identity(connection)[1] != 0:
                raise ValueError("controller launch receiver is not root-authenticated")
            connection.sendall(_canonical({"schema_version": "ambit.controller-launch-request/v0.1",
                                           "run_id": arguments.run_id, "action": arguments.action}))
            result = json.loads(receive_line(connection))
        if (not isinstance(result, dict)
                or set(result) != {"schema_version", "run_id", "disposition", "result", "full_workflow_qualified"}
                or result.get("schema_version") != "ambit.controller-launch-response/v0.1"
                or result.get("run_id") != arguments.run_id
                or result.get("full_workflow_qualified") is not False
                or result.get("disposition") not in {"not-started", "running", "launch-failed", "completed", "enrolled-replay-required"}):
            raise ValueError("controller launch response is invalid")
    except (OSError, TypeError, ValueError) as exc:
        print(f"ambit-controller-launch: {exc}", file=sys.stderr)
        return 65
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
