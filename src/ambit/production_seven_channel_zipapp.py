"""Reproducible builder for the complete production seven-channel coordinator."""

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
_MAIN = (
    b"from src.ambit.production_seven_channel_qualification_linux_cli "
    b"import main\nraise SystemExit(main())\n"
)


class ProductionSevenChannelZipappBuildError(RuntimeError):
    """Raised when the fixed coordinator executable cannot be built safely."""


def _stable_source(path: Path, relative: str) -> bytes:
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
        raise ProductionSevenChannelZipappBuildError(
            f"source is unavailable or unsafe: {relative}"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda value: (
        value.st_dev,
        value.st_ino,
        value.st_size,
        value.st_mtime_ns,
        value.st_ctime_ns,
        value.st_mode,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise ProductionSevenChannelZipappBuildError(
            f"source changed while read: {relative}"
        )
    return payload


def _sources(
    repository_root: Path,
    main_source: bytes = _MAIN,
) -> tuple[tuple[str, bytes], ...]:
    package_root = repository_root / "src" / "ambit"
    if package_root.is_symlink() or not package_root.is_dir():
        raise ProductionSevenChannelZipappBuildError(
            "src/ambit package root is unavailable"
        )
    paths = sorted(package_root.rglob("*.py"))
    if not paths:
        raise ProductionSevenChannelZipappBuildError("src/ambit is empty")
    if not isinstance(main_source, bytes) or not main_source.endswith(b"\n"):
        raise ProductionSevenChannelZipappBuildError(
            "zipapp main source is invalid"
        )
    result = [("__main__.py", main_source)]
    src_init = repository_root / "src" / "__init__.py"
    if src_init.exists():
        result.append(("src/__init__.py", _stable_source(src_init, "src/__init__.py")))
    else:
        result.append(("src/__init__.py", b'"""AMBIT package root."""\n'))
    for path in paths:
        relative = path.relative_to(repository_root).as_posix()
        result.append((relative, _stable_source(path, relative)))
    return tuple(result)


def build_ambit_python_zipapp_v01(
    repository_root: Path,
    output: Path,
    *,
    main_source: bytes,
) -> str:
    """Build one fixed-byte executable containing the active Python package."""

    if (
        not isinstance(repository_root, Path)
        or not repository_root.is_absolute()
        or not isinstance(output, Path)
        or not output.is_absolute()
    ):
        raise ProductionSevenChannelZipappBuildError(
            "repository root and output must be absolute"
        )
    if output.exists() or output.is_symlink():
        raise ProductionSevenChannelZipappBuildError(
            f"output already exists: {output}"
        )
    if output.parent.is_symlink() or not output.parent.is_dir():
        raise ProductionSevenChannelZipappBuildError(
            "output parent must be an existing real directory"
        )
    archive_bytes = io.BytesIO()
    with zipfile.ZipFile(
        archive_bytes,
        mode="w",
        compression=zipfile.ZIP_DEFLATED,
        compresslevel=9,
        strict_timestamps=True,
    ) as archive:
        for name, payload in _sources(repository_root, main_source):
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
        raise ProductionSevenChannelZipappBuildError(
            "zipapp executable cannot be written"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    return hashlib.sha256(result).hexdigest()


def build_production_seven_channel_zipapp_v01(
    repository_root: Path,
    output: Path,
) -> str:
    """Build the fixed production seven-channel coordinator executable."""

    return build_ambit_python_zipapp_v01(
        repository_root,
        output,
        main_source=_MAIN,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m src.ambit.production_seven_channel_zipapp"
    )
    parser.add_argument("--repository-root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    arguments = parser.parse_args(argv)
    try:
        digest = build_production_seven_channel_zipapp_v01(
            arguments.repository_root.resolve(),
            arguments.output.resolve(),
        )
    except (OSError, ProductionSevenChannelZipappBuildError) as exc:
        parser.exit(1, f"ambit-production-seven-channel-build-v01: {exc}\n")
    print(f"artifact={arguments.output.resolve()}")
    print(f"sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
