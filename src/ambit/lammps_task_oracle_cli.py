"""CLI for deterministic evaluation of the LAMMPS scientific task."""

from __future__ import annotations

import argparse
import errno
import os
import stat
import sys
from pathlib import Path

from .lammps_task_oracle import LammpsTaskOracleError, evaluate_lammps_task
from .storage.json_lammps_task_oracle import (
    LammpsTaskOracleDecodeError,
    decode_lammps_task_specification,
    encode_lammps_task_oracle_result,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-validate-lammps-task-v01")
    parser.add_argument("specification", type=Path)
    parser.add_argument("task_input", type=Path)
    parser.add_argument("lammps_log", type=Path)
    parser.add_argument("final_data", type=Path)
    parser.add_argument("restart", type=Path)
    parser.add_argument("restart_validation_log", type=Path)
    parser.add_argument("launcher_stderr", type=Path)
    parser.add_argument("restart_validation_stderr", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--execution-returncode", required=True, type=int)
    parser.add_argument(
        "--restart-validation-returncode", required=True, type=int
    )
    return parser


def _regular(path: Path, field: str, *, optional: bool = False) -> bytes | None:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
    except FileNotFoundError:
        if optional:
            return None
        raise
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise LammpsTaskOracleError(f"{field} must be a regular file")
        chunks: list[bytes] = []
        while chunk := os.read(descriptor, 1024 * 1024):
            chunks.append(chunk)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    payload = b"".join(chunks)
    identity = lambda item: (  # noqa: E731
        item.st_dev,
        item.st_ino,
        item.st_size,
        item.st_mtime_ns,
        item.st_ctime_ns,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise LammpsTaskOracleError(f"{field} changed while read")
    return payload


def _publish(path: Path, payload: bytes) -> None:
    flags = (
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0)
    )
    try:
        descriptor = os.open(path, flags, 0o600)
    except FileExistsError as exc:
        raise LammpsTaskOracleError("oracle result already exists") from exc
    try:
        view = memoryview(payload)
        while view:
            written = os.write(descriptor, view)
            if written <= 0:
                raise OSError(errno.EIO, "short oracle result write")
            view = view[written:]
        os.fsync(descriptor)
    except BaseException:
        os.close(descriptor)
        try:
            path.unlink()
        except FileNotFoundError:
            pass
        raise
    else:
        os.close(descriptor)


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        specification_payload = _regular(
            arguments.specification, "task specification"
        )
        task_input = _regular(arguments.task_input, "task input")
        log_payload = _regular(arguments.lammps_log, "LAMMPS log")
        stderr_payload = _regular(arguments.launcher_stderr, "launcher stderr")
        restart_stderr_payload = _regular(
            arguments.restart_validation_stderr,
            "restart validation stderr",
        )
        assert specification_payload is not None
        assert task_input is not None
        assert log_payload is not None
        assert stderr_payload is not None
        assert restart_stderr_payload is not None
        result = evaluate_lammps_task(
            specification=decode_lammps_task_specification(specification_payload),
            input_payload=task_input,
            log_payload=log_payload,
            final_data_payload=_regular(
                arguments.final_data, "final data", optional=True
            ),
            restart_payload=_regular(arguments.restart, "restart", optional=True),
            restart_validation_log_payload=_regular(
                arguments.restart_validation_log,
                "restart validation log",
                optional=True,
            ),
            restart_validation_returncode=(
                arguments.restart_validation_returncode
            ),
            restart_validation_stderr_payload=restart_stderr_payload,
            execution_returncode=arguments.execution_returncode,
            launcher_stderr_payload=stderr_payload,
        )
        payload = encode_lammps_task_oracle_result(result)
        _publish(arguments.output, payload)
    except (
        LammpsTaskOracleDecodeError,
        LammpsTaskOracleError,
        OSError,
        TypeError,
        ValueError,
    ) as exc:
        print(f"ambit-validate-lammps-task-v01: {exc}", file=sys.stderr)
        return 65
    print(payload.decode("utf-8"), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
