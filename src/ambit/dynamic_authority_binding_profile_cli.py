"""Command line replay for pre-run dynamic-authority binding profiles."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import sys
from pathlib import Path

from .dynamic_authority_binding_profile import (
    DynamicAuthorityBindingProfileError,
    validate_dynamic_authority_binding_profile,
)


_MAX_BYTES = 16 * 1024 * 1024


def _read(path: Path, expected_sha256: str, field: str) -> bytes:
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_size < 1
            or before.st_size > _MAX_BYTES
            or before.st_mode & stat.S_IWOTH
        ):
            raise OSError("unsafe")
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    except OSError as exc:
        raise DynamicAuthorityBindingProfileError(
            f"{field} is unavailable or unsafe"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda value: (  # noqa: E731
        value.st_dev,
        value.st_ino,
        value.st_mode,
        value.st_size,
        value.st_mtime_ns,
        value.st_ctime_ns,
    )
    if (
        identity(before) != identity(after)
        or len(payload) != before.st_size
        or hashlib.sha256(payload).hexdigest() != expected_sha256
    ):
        raise DynamicAuthorityBindingProfileError(f"{field} identity disagrees")
    return payload


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-dynamic-authority-binding-profile-v01")
    parser.add_argument("binding_plan", type=Path)
    parser.add_argument("resource_policy", type=Path)
    parser.add_argument("task_contract", type=Path)
    parser.add_argument("--binding-plan-sha256", required=True)
    parser.add_argument("--resource-policy-sha256", required=True)
    parser.add_argument("--task-contract-sha256", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        result = validate_dynamic_authority_binding_profile(
            binding_plan_payload=_read(
                arguments.binding_plan,
                arguments.binding_plan_sha256,
                "binding plan",
            ),
            resource_policy_payload=_read(
                arguments.resource_policy,
                arguments.resource_policy_sha256,
                "resource policy",
            ),
            task_contract_payload=_read(
                arguments.task_contract,
                arguments.task_contract_sha256,
                "task contract",
            ),
        )
    except DynamicAuthorityBindingProfileError as exc:
        print(f"ambit-dynamic-authority-binding-profile-v01: {exc}", file=sys.stderr)
        return 65
    print(json.dumps(result, allow_nan=False, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
