"""Reproducible executable for the resident native admission service."""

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
_MAIN = (
    b"from src.ambit.production_native_slurm_admission_cli import main\n"
    b"raise SystemExit(main())\n"
)


class ProductionNativeSlurmAdmissionZipappError(RuntimeError):
    """Raised when the service executable cannot be built exactly."""


def _stable(path: Path, relative: str) -> bytes:
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise OSError("unsafe")
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionNativeSlurmAdmissionZipappError(
            f"source is unavailable or unsafe: {relative}"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda value: (
        value.st_dev,
        value.st_ino,
        value.st_mode,
        value.st_size,
        value.st_mtime_ns,
        value.st_ctime_ns,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise ProductionNativeSlurmAdmissionZipappError(
            f"source changed while read: {relative}"
        )
    return payload


def build_production_native_slurm_admission_zipapp_v01(
    repository_root: Path, output: Path
) -> str:
    """Build one source-complete, byte-reproducible service executable."""

    if (
        not repository_root.is_absolute()
        or not output.is_absolute()
        or output.exists()
        or output.is_symlink()
    ):
        raise ProductionNativeSlurmAdmissionZipappError(
            "admission zipapp paths are invalid or already used"
        )
    package_root = repository_root / "src/ambit"
    sources: list[tuple[str, bytes]] = [("__main__.py", _MAIN)]
    src_init = repository_root / "src/__init__.py"
    sources.append(
        (
            "src/__init__.py",
            _stable(src_init, "src/__init__.py")
            if src_init.exists()
            else b'"""AMBIT package root."""\n',
        )
    )
    for path in sorted(package_root.rglob("*.py")):
        relative = path.relative_to(repository_root).as_posix()
        sources.append((relative, _stable(path, relative)))
    archive_bytes = io.BytesIO()
    with zipfile.ZipFile(
        archive_bytes,
        mode="w",
        compression=zipfile.ZIP_DEFLATED,
        compresslevel=9,
        strict_timestamps=True,
    ) as archive:
        for name, payload in sources:
            info = zipfile.ZipInfo(name, _FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o444 << 16
            archive.writestr(info, payload)
    result = _SHEBANG + archive_bytes.getvalue()
    descriptor = -1
    try:
        descriptor = os.open(
            output,
            os.O_WRONLY
            | os.O_CREAT
            | os.O_EXCL
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
            0o555,
        )
        os.fchmod(descriptor, 0o555)
        offset = 0
        while offset < len(result):
            written = os.write(descriptor, result[offset:])
            if written < 1:
                raise OSError("short write")
            offset += written
        os.fsync(descriptor)
    except OSError as exc:
        if descriptor >= 0:
            os.close(descriptor)
            descriptor = -1
        output.unlink(missing_ok=True)
        raise ProductionNativeSlurmAdmissionZipappError(
            "admission service executable cannot be written"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    return hashlib.sha256(result).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m src.ambit.production_native_slurm_admission_zipapp"
    )
    parser.add_argument("--repository-root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    arguments = parser.parse_args(argv)
    try:
        digest = build_production_native_slurm_admission_zipapp_v01(
            arguments.repository_root.resolve(), arguments.output.resolve()
        )
    except (OSError, ProductionNativeSlurmAdmissionZipappError) as exc:
        print(f"ambit-native-admission-build-v01: {exc}", file=sys.stderr)
        return 1
    print(f"artifact={arguments.output.resolve()}")
    print(f"sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
