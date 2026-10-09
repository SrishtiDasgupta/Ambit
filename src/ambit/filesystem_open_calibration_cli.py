"""Validate one real filesystem-open calibration record against its file."""

from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

from .filesystem_open_calibration import (
    FilesystemOpenCalibrationValidationError,
    decode_filesystem_open_calibration_record,
)


def _safe_file(path: Path, label: str) -> None:
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        raise ValueError(f"{label} must be an absolute regular non-symlink file")


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if len(arguments) != 2:
        print(
            "usage: python -m src.ambit.filesystem_open_calibration_cli "
            "BINARY_RECORD CONTROLLED_FILE",
            file=sys.stderr,
        )
        return 64
    binary = Path(arguments[0])
    target = Path(arguments[1])
    try:
        _safe_file(binary, "binary record")
        _safe_file(target, "controlled file")
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 66
    try:
        payload = binary.read_bytes()
        record = decode_filesystem_open_calibration_record(payload)
        target_bytes = os.fsencode(target)
        metadata = target.stat()
        failures = []
        if record.input_path != target_bytes:
            failures.append("input-path-mismatch")
        if record.resolved_path != target_bytes:
            failures.append("resolved-path-mismatch")
        if record.inode != metadata.st_ino:
            failures.append("inode-mismatch")
        if record.device_major != os.major(metadata.st_dev):
            failures.append("device-major-mismatch")
        if record.device_minor != os.minor(metadata.st_dev):
            failures.append("device-minor-mismatch")
        if record.dirfd != -100:
            failures.append("dirfd-mismatch")
        if record.flags != os.O_RDONLY | os.O_CLOEXEC:
            failures.append("flags-mismatch")
        if record.mode != 0 or record.result < 0 or record.result_errno != 0:
            failures.append("open-result-mismatch")
        if failures:
            raise FilesystemOpenCalibrationValidationError(
                ",".join(failures)
            )
    except (OSError, FilesystemOpenCalibrationValidationError) as exc:
        print(f"filesystem open calibration rejected: {exc}", file=sys.stderr)
        return 65
    print(
        json.dumps(
            {
                "binary_sha256": hashlib.sha256(payload).hexdigest(),
                "cgroup_id": record.cgroup_id,
                "device_major": record.device_major,
                "device_minor": record.device_minor,
                "inode": record.inode,
                "mount_id": record.mount_id,
                "mount_namespace_inode": record.mount_namespace_inode,
                "pid": record.pid,
                "result_fd": record.result,
                "tgid": record.tgid,
                "validation": "pass",
            },
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
