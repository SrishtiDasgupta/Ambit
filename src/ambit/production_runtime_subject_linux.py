"""Linux observation of one strongly identified production runtime subject."""

from __future__ import annotations

import hashlib
import os
import stat
from pathlib import Path, PurePosixPath

from .schemas.production_runtime_subject import (
    ProductionRuntimeSubject,
    ProductionRuntimeSubjectValidationError,
    derive_process_lifetime_identity,
)


_MAX_PROC_BYTES = 1024 * 1024


class ProductionRuntimeSubjectLinuxError(RuntimeError):
    """Raised when live Linux facts cannot prove one stable subject."""


def _stable_read(path: Path, label: str) -> bytes:
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_size > _MAX_PROC_BYTES:
            raise OSError("unsafe")
        payload = os.read(descriptor, _MAX_PROC_BYTES + 1)
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionRuntimeSubjectLinuxError(
            f"{label} must be a stable readable file"
        ) from exc
    finally:
        if "descriptor" in locals():
            os.close(descriptor)
    if (
        len(payload) > _MAX_PROC_BYTES
        or (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino)
    ):
        raise ProductionRuntimeSubjectLinuxError(f"{label} changed while read")
    return payload


def _process_start_ticks(payload: bytes, expected_pid: int) -> int:
    try:
        text = payload.decode("ascii").strip()
        opening = text.index("(")
        closing = text.rindex(")")
        if int(text[:opening].strip()) != expected_pid:
            raise ValueError("pid")
        fields = text[closing + 1 :].strip().split()
        start_ticks = int(fields[19])
    except (IndexError, UnicodeDecodeError, ValueError) as exc:
        raise ProductionRuntimeSubjectLinuxError(
            "process stat encoding is invalid"
        ) from exc
    if start_ticks < 1:
        raise ProductionRuntimeSubjectLinuxError(
            "process start identity is invalid"
        )
    return start_ticks


def _process_tgid(payload: bytes, expected_pid: int) -> int:
    try:
        fields: dict[str, str] = {}
        for line in payload.decode("ascii").splitlines():
            key, separator, value = line.partition(":")
            if separator and key in {"Pid", "Tgid"}:
                if key in fields:
                    raise ValueError("duplicate")
                fields[key] = value.strip()
        pid = int(fields["Pid"])
        tgid = int(fields["Tgid"])
    except (KeyError, UnicodeDecodeError, ValueError) as exc:
        raise ProductionRuntimeSubjectLinuxError(
            "process status identity is invalid"
        ) from exc
    if pid != expected_pid or tgid < 1:
        raise ProductionRuntimeSubjectLinuxError(
            "process status identity is invalid"
        )
    return tgid


def _cgroup_membership(payload: bytes) -> str:
    try:
        lines = payload.decode("ascii").strip().splitlines()
        if len(lines) != 1:
            raise ValueError("lines")
        hierarchy, controllers, value = lines[0].split(":", 2)
        path = PurePosixPath(value)
        if (
            hierarchy != "0"
            or controllers
            or not path.is_absolute()
            or value == "/"
            or value != path.as_posix()
            or ".." in path.parts
        ):
            raise ValueError("membership")
    except (UnicodeDecodeError, ValueError) as exc:
        raise ProductionRuntimeSubjectLinuxError(
            "process cgroup v2 membership is invalid"
        ) from exc
    return value


def _executable_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        descriptor = os.open(
            path, os.O_RDONLY | getattr(os, "O_CLOEXEC", 0)
        )
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_size < 1:
            raise OSError("unsafe")
        while True:
            block = os.read(descriptor, 1024 * 1024)
            if not block:
                break
            digest.update(block)
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionRuntimeSubjectLinuxError(
            "process executable must be a stable readable regular file"
        ) from exc
    finally:
        if "descriptor" in locals():
            os.close(descriptor)
    if (
        before.st_size != after.st_size
        or before.st_dev != after.st_dev
        or before.st_ino != after.st_ino
        or before.st_mtime_ns != after.st_mtime_ns
    ):
        raise ProductionRuntimeSubjectLinuxError(
            "process executable changed while read"
        )
    return digest.hexdigest()


def observe_production_runtime_subject(
    *,
    run_id: str,
    cluster_name: str,
    job_id: int,
    step_id: str,
    node_name: str,
    pid: int,
    expected_cgroup_id: int | None = None,
    proc_root: Path = Path("/proc"),
    cgroup_root: Path = Path("/sys/fs/cgroup"),
    boot_id_path: Path = Path("/proc/sys/kernel/random/boot_id"),
) -> ProductionRuntimeSubject:
    """Observe and cross-check one live process without weak identity inference."""

    if isinstance(pid, bool) or not isinstance(pid, int) or pid < 1:
        raise ProductionRuntimeSubjectLinuxError("pid must be positive")
    process = Path(proc_root) / str(pid)
    first_start = _process_start_ticks(
        _stable_read(process / "stat", "process stat"), pid
    )
    tgid = _process_tgid(_stable_read(process / "status", "process status"), pid)
    cgroup_path = _cgroup_membership(
        _stable_read(process / "cgroup", "process cgroup membership")
    )
    hierarchy = Path(cgroup_root)
    if hierarchy.is_symlink() or not hierarchy.is_dir():
        raise ProductionRuntimeSubjectLinuxError(
            "cgroup_root must be a real directory"
        )
    target = hierarchy.joinpath(*PurePosixPath(cgroup_path).parts[1:])
    try:
        metadata = target.lstat()
    except OSError as exc:
        raise ProductionRuntimeSubjectLinuxError(
            "process cgroup directory is not safely readable"
        ) from exc
    if target.is_symlink() or not stat.S_ISDIR(metadata.st_mode):
        raise ProductionRuntimeSubjectLinuxError(
            "process cgroup directory is not safely readable"
        )
    cgroup_id = metadata.st_ino
    if cgroup_id < 1:
        raise ProductionRuntimeSubjectLinuxError("cgroup identity is invalid")
    if expected_cgroup_id is not None and expected_cgroup_id != cgroup_id:
        raise ProductionRuntimeSubjectLinuxError(
            "cgroup_id disagrees with process membership"
        )
    executable_sha256 = _executable_sha256(process / "exe")
    second_start = _process_start_ticks(
        _stable_read(process / "stat", "process stat"), pid
    )
    if second_start != first_start:
        raise ProductionRuntimeSubjectLinuxError(
            "process lifetime changed during observation"
        )
    try:
        boot_id = _stable_read(Path(boot_id_path), "kernel boot identity").decode(
            "ascii"
        ).strip()
        return ProductionRuntimeSubject(
            run_id=run_id,
            cluster_name=cluster_name,
            job_id=job_id,
            step_id=step_id,
            node_name=node_name,
            boot_id=boot_id,
            pid=pid,
            tgid=tgid,
            process_start_ticks=first_start,
            cgroup_path=cgroup_path,
            cgroup_id=cgroup_id,
            executable_sha256=executable_sha256,
            process_lifetime_identity=derive_process_lifetime_identity(
                boot_id=boot_id,
                tgid=tgid,
                process_start_ticks=first_start,
            ),
        )
    except (UnicodeDecodeError, ProductionRuntimeSubjectValidationError) as exc:
        raise ProductionRuntimeSubjectLinuxError(
            "production runtime subject is invalid"
        ) from exc
