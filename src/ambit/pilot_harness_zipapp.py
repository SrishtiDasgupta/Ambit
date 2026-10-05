"""Reproducible builder for the narrow pilot administrator harness."""

from __future__ import annotations

import argparse
import hashlib
import io
import os
import stat
import sys
import zipfile
from pathlib import Path


_SHEBANG = b"#!/usr/bin/python3.10\n"
_FIXED_TIME = (1980, 1, 1, 0, 0, 0)
_SOURCES = (
    "src/ambit/pilot_barrier_wait.py",
    "src/ambit/pilot_harness_cli.py",
    "src/ambit/pilot_harness_deployment_plan.py",
    "src/ambit/pilot_harness_job_coordinator.py",
    "src/ambit/pilot_harness_job_verification.py",
    "src/ambit/pilot_harness_job_verification_linux.py",
    "src/ambit/pilot_harness_journal.py",
    "src/ambit/pilot_harness_preflight.py",
    "src/ambit/pilot_harness_preflight_evidence.py",
    "src/ambit/pilot_harness_preflight_linux.py",
    "src/ambit/schemas/pilot_barrier.py",
    "src/ambit/schemas/pilot_harness.py",
    "src/ambit/storage/json_pilot_barrier.py",
    "src/ambit/storage/json_pilot_harness_deployment_plan.py",
    "src/ambit/storage/json_pilot_harness.py",
    "src/ambit/storage/json_pilot_harness_preflight.py",
    "src/ambit/storage/pilot_barrier_store.py",
    "src/ambit/storage/pilot_harness_job_failure_evidence_store.py",
    "src/ambit/storage/pilot_harness_job_verification_evidence_store.py",
    "src/ambit/storage/pilot_harness_journal_store.py",
    "src/ambit/storage/pilot_harness_preflight_evidence_store.py",
)
PILOT_HARNESS_ZIPAPP_MEMBERS_V01 = (
    "__main__.py",
    "src/__init__.py",
    "src/ambit/__init__.py",
    "src/ambit/pilot_barrier_wait.py",
    "src/ambit/pilot_harness_cli.py",
    "src/ambit/pilot_harness_deployment_plan.py",
    "src/ambit/pilot_harness_job_coordinator.py",
    "src/ambit/pilot_harness_job_verification.py",
    "src/ambit/pilot_harness_job_verification_linux.py",
    "src/ambit/pilot_harness_journal.py",
    "src/ambit/pilot_harness_preflight.py",
    "src/ambit/pilot_harness_preflight_evidence.py",
    "src/ambit/pilot_harness_preflight_linux.py",
    "src/ambit/schemas/__init__.py",
    "src/ambit/schemas/pilot_barrier.py",
    "src/ambit/schemas/pilot_harness.py",
    "src/ambit/storage/__init__.py",
    "src/ambit/storage/json_pilot_barrier.py",
    "src/ambit/storage/json_pilot_harness_deployment_plan.py",
    "src/ambit/storage/json_pilot_harness.py",
    "src/ambit/storage/json_pilot_harness_preflight.py",
    "src/ambit/storage/pilot_barrier_store.py",
    "src/ambit/storage/pilot_harness_job_failure_evidence_store.py",
    "src/ambit/storage/pilot_harness_job_verification_evidence_store.py",
    "src/ambit/storage/pilot_harness_journal_store.py",
    "src/ambit/storage/pilot_harness_preflight_evidence_store.py",
)
_SYNTHETIC = {
    "__main__.py": (
        b"from src.ambit.pilot_harness_cli import main\n"
        b"raise SystemExit(main())\n"
    ),
    "src/__init__.py": b'"""AMBIT pilot package root."""\n',
    "src/ambit/__init__.py": b'"""Narrow AMBIT pilot harness package."""\n',
    "src/ambit/schemas/__init__.py": b'"""Narrow AMBIT schema package."""\n',
    "src/ambit/storage/__init__.py": b'"""Narrow AMBIT storage package."""\n',
}


class PilotHarnessZipappBuildError(RuntimeError):
    """Raised when the fixed pilot zipapp cannot be built safely."""


def _source_bytes(repository_root: Path, relative: str) -> bytes:
    path = repository_root / relative
    try:
        metadata = path.lstat()
    except OSError as exc:
        raise PilotHarnessZipappBuildError(f"source is missing: {relative}") from exc
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode):
        raise PilotHarnessZipappBuildError(f"source is unsafe: {relative}")
    try:
        return path.read_bytes()
    except OSError as exc:
        raise PilotHarnessZipappBuildError(f"cannot read source: {relative}") from exc


def _entry(name: str, payload: bytes) -> tuple[zipfile.ZipInfo, bytes]:
    info = zipfile.ZipInfo(name, _FIXED_TIME)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.create_system = 3
    info.external_attr = 0o444 << 16
    return info, payload


def build_pilot_harness_zipapp_v01(
    repository_root: Path,
    output: Path,
) -> str:
    if not isinstance(repository_root, Path) or not repository_root.is_absolute():
        raise PilotHarnessZipappBuildError("repository root must be absolute")
    if not isinstance(output, Path) or not output.is_absolute():
        raise PilotHarnessZipappBuildError("output path must be absolute")
    if output.exists() or output.is_symlink():
        raise PilotHarnessZipappBuildError(f"output already exists: {output}")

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
        for name in PILOT_HARNESS_ZIPAPP_MEMBERS_V01:
            info, payload = _entry(name, payloads[name])
            archive.writestr(info, payload)
    result = _SHEBANG + archive_bytes.getvalue()

    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(output, flags, 0o555)
        os.fchmod(descriptor, 0o555)
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(result)
            handle.flush()
            os.fsync(handle.fileno())
    except FileExistsError as exc:
        raise PilotHarnessZipappBuildError(
            f"output already exists: {output}"
        ) from exc
    except OSError as exc:
        raise PilotHarnessZipappBuildError(f"cannot publish output: {output}") from exc
    return hashlib.sha256(result).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="python3 -m src.ambit.pilot_harness_zipapp"
    )
    parser.add_argument("--repository-root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    arguments = parser.parse_args()
    try:
        digest = build_pilot_harness_zipapp_v01(
            arguments.repository_root,
            arguments.output,
        )
    except PilotHarnessZipappBuildError as exc:
        print(f"pilot-harness-zipapp: {exc}", file=sys.stderr)
        return 1
    print(f"artifact={arguments.output}")
    print(f"sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
