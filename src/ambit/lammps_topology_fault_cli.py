"""CLI for verifying the frozen LAMMPS topology fault."""

from __future__ import annotations

import argparse
import errno
import json
import os
import stat
import sys
from pathlib import Path

from .lammps_topology_fault import (
    LammpsTopologyFaultError,
    evaluate_lammps_topology_fault,
)


def _regular(path: Path, field: str) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    descriptor = os.open(path, flags)
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise LammpsTopologyFaultError(f"{field} must be a regular file")
        chunks: list[bytes] = []
        while chunk := os.read(descriptor, 1024 * 1024):
            chunks.append(chunk)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    payload = b"".join(chunks)
    identity = lambda value: (  # noqa: E731
        value.st_dev,
        value.st_ino,
        value.st_size,
        value.st_mtime_ns,
        value.st_ctime_ns,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise LammpsTopologyFaultError(f"{field} changed while read")
    return payload


def _publish(path: Path, payload: bytes) -> None:
    flags = (
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0)
    )
    descriptor = os.open(path, flags, 0o600)
    try:
        view = memoryview(payload)
        while view:
            written = os.write(descriptor, view)
            if written <= 0:
                raise OSError(errno.EIO, "short result write")
            view = view[written:]
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-verify-lammps-topology-fault-v01")
    parser.add_argument("task_input", type=Path)
    parser.add_argument("stdout", type=Path)
    parser.add_argument("stderr", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--execution-returncode", required=True, type=int)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        result = evaluate_lammps_topology_fault(
            input_payload=_regular(arguments.task_input, "task input"),
            stdout_payload=_regular(arguments.stdout, "standard output"),
            stderr_payload=_regular(arguments.stderr, "standard error"),
            execution_returncode=arguments.execution_returncode,
        )
        payload = (
            json.dumps(
                {
                    "attempted_ranks": result.attempted_ranks,
                    "disposition": result.disposition,
                    "execution_returncode": result.execution_returncode,
                    "input_sha256": result.input_sha256,
                    "reason": result.reason,
                    "required_processor_grid": list(result.required_processor_grid),
                    "schema_version": result.schema_version,
                    "task_id": result.task_id,
                },
                allow_nan=False,
                ensure_ascii=False,
                separators=(",", ":"),
                sort_keys=True,
            )
            + "\n"
        ).encode("utf-8")
        _publish(arguments.output, payload)
    except (LammpsTopologyFaultError, OSError, TypeError, ValueError) as exc:
        print(f"ambit-verify-lammps-topology-fault-v01: {exc}", file=sys.stderr)
        return 65
    print(payload.decode("utf-8"), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
