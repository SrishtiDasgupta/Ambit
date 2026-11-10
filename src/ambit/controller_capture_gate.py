"""Unprivileged launch gate released only after trusted controller enrollment."""

from __future__ import annotations

import argparse
import json
import os
import sys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release-fd", required=True, type=int)
    parser.add_argument("--executable-fd", required=True, type=int)
    parser.add_argument("--parent-pid", required=True, type=int)
    args = parser.parse_args(argv)
    try:
        with os.fdopen(args.release_fd, "rb") as stream:
            payload = stream.readline(65537)
        if len(payload) > 65536 or not payload.endswith(b"\n") or os.getppid() != args.parent_pid:
            raise ValueError("trusted controller release is unavailable")
        value = json.loads(payload)
        if set(value) != {"schema_version", "argv", "environment", "cwd"} or value["schema_version"] != "ambit.controller-release/v0.1":
            raise ValueError("trusted controller release is invalid")
        os.chdir(value["cwd"])
        os.set_inheritable(args.executable_fd, False)
        os.execve(args.executable_fd, value["argv"], value["environment"])
    except (OSError, TypeError, ValueError):
        print("ambit-controller-capture-gate: controller release failed", file=sys.stderr)
        return 65
    return 65


if __name__ == "__main__":
    raise SystemExit(main())
