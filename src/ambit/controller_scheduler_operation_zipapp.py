"""Reproducible builder for the production scheduler-operation gateway."""

from __future__ import annotations

import argparse
import hashlib
import io
import os
import stat
import zipfile
from pathlib import Path


_SHEBANG = b"#!/usr/bin/python3.10\n"
_FIXED_TIME = (1980, 1, 1, 0, 0, 0)
_RUNTIME_SOURCES = (
    "src/ambit/controller_scheduler_operation_cli.py",
    "src/ambit/controller_scheduler_inventory_client.py",
    "src/ambit/controller_scheduler_operation_linux.py",
    "src/ambit/controller_scheduler_operation_normalizer.py",
    "src/ambit/controller_scheduler_operation_recovery.py",
    "src/ambit/host_clock.py",
    "src/ambit/identifiers.py",
    "src/ambit/production_runtime_subject_linux.py",
    "src/ambit/runtime_implementation_identity.py",
)
_SCHEMA_SOURCES = (
    "src/ambit/schemas/binding_records.py",
    "src/ambit/schemas/canonical_records.py",
    "src/ambit/schemas/controller_scheduler_operation.py",
    "src/ambit/schemas/controller_scheduler_operation_recovery.py",
    "src/ambit/schemas/operation_records.py",
    "src/ambit/schemas/production_runtime_subject.py",
    "src/ambit/schemas/run_artifacts.py",
    "src/ambit/schemas/runtime_relationship_records.py",
    "src/ambit/schemas/sensor_health_records.py",
    "src/ambit/schemas/state_change_records.py",
)
_STORAGE_SOURCES = (
    "src/ambit/storage/json_controller_scheduler_operation.py",
    "src/ambit/storage/json_controller_scheduler_operation_recovery.py",
    "src/ambit/storage/jsonl_canonical_records.py",
)
_SOURCES = (*_RUNTIME_SOURCES, *_SCHEMA_SOURCES, *_STORAGE_SOURCES)
CONTROLLER_SCHEDULER_OPERATION_ZIPAPP_MEMBERS_V01 = (
    "__main__.py",
    "src/__init__.py",
    "src/ambit/__init__.py",
    *_RUNTIME_SOURCES,
    "src/ambit/schemas/__init__.py",
    *_SCHEMA_SOURCES,
    "src/ambit/storage/__init__.py",
    *_STORAGE_SOURCES,
)
_SYNTHETIC = {
    "__main__.py": (
        b"from src.ambit.controller_scheduler_operation_cli import main\n"
        b"raise SystemExit(main())\n"
    ),
    "src/__init__.py": b'"""AMBIT production gateway package root."""\n',
    "src/ambit/__init__.py": b'"""Narrow AMBIT production gateway."""\n',
    "src/ambit/schemas/__init__.py": b'"""Narrow schema package."""\n',
    "src/ambit/storage/__init__.py": b'"""Narrow storage package."""\n',
}


class ControllerSchedulerOperationZipappBuildError(RuntimeError):
    """Raised when the fixed scheduler gateway cannot be built safely."""


def _source_bytes(repository_root: Path, relative: str) -> bytes:
    path = repository_root / relative
    try:
        metadata = path.lstat()
    except OSError as exc:
        raise ControllerSchedulerOperationZipappBuildError(
            f"source is missing: {relative}"
        ) from exc
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode):
        raise ControllerSchedulerOperationZipappBuildError(
            f"source is unsafe: {relative}"
        )
    try:
        return path.read_bytes()
    except OSError as exc:
        raise ControllerSchedulerOperationZipappBuildError(
            f"cannot read source: {relative}"
        ) from exc


def _entry(name: str, payload: bytes) -> tuple[zipfile.ZipInfo, bytes]:
    info = zipfile.ZipInfo(name, _FIXED_TIME)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.create_system = 3
    info.external_attr = 0o444 << 16
    return info, payload


def build_controller_scheduler_operation_zipapp_v01(
    repository_root: Path,
    output: Path,
) -> str:
    """Build one fixed-byte executable gateway without replacing output."""

    if not isinstance(repository_root, Path) or not repository_root.is_absolute():
        raise ControllerSchedulerOperationZipappBuildError(
            "repository root must be absolute"
        )
    if not isinstance(output, Path) or not output.is_absolute():
        raise ControllerSchedulerOperationZipappBuildError(
            "output path must be absolute"
        )
    if output.exists() or output.is_symlink():
        raise ControllerSchedulerOperationZipappBuildError(
            f"output already exists: {output}"
        )
    if not output.parent.is_dir() or output.parent.is_symlink():
        raise ControllerSchedulerOperationZipappBuildError(
            "output parent must be an existing real directory"
        )

    payloads = dict(_SYNTHETIC)
    payloads.update(
        (relative, _source_bytes(repository_root, relative))
        for relative in _SOURCES
    )
    archive_bytes = io.BytesIO()
    with zipfile.ZipFile(
        archive_bytes,
        mode="w",
        compression=zipfile.ZIP_DEFLATED,
        compresslevel=9,
        strict_timestamps=True,
    ) as archive:
        for name in CONTROLLER_SCHEDULER_OPERATION_ZIPAPP_MEMBERS_V01:
            info, payload = _entry(name, payloads[name])
            archive.writestr(info, payload)
    result = _SHEBANG + archive_bytes.getvalue()

    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(output, flags, 0o555)
        os.fchmod(descriptor, 0o555)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(result)
            stream.flush()
            os.fsync(stream.fileno())
    except FileExistsError as exc:
        raise ControllerSchedulerOperationZipappBuildError(
            f"output already exists: {output}"
        ) from exc
    return hashlib.sha256(result).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m src.ambit.controller_scheduler_operation_zipapp"
    )
    parser.add_argument("--repository-root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    arguments = parser.parse_args(argv)
    try:
        digest = build_controller_scheduler_operation_zipapp_v01(
            arguments.repository_root.resolve(),
            arguments.output.resolve(),
        )
    except (ControllerSchedulerOperationZipappBuildError, OSError) as exc:
        parser.exit(1, f"ambit-controller-scheduler-gateway-build-v01: {exc}\n")
    print(f"artifact={arguments.output.resolve()}")
    print(f"sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
