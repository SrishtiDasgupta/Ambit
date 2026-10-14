"""Linux device-namespace visibility probe for accelerator interfaces."""

from __future__ import annotations

import os
import re
import stat
from pathlib import Path

from .schemas.device_accelerator import (
    VisibleAcceleratorDevice,
    VisibleAcceleratorInterface,
)


_NVIDIA = re.compile(r"^nvidia[0-9]+$")
_DRM_RENDER = re.compile(r"^renderD[0-9]+$")


class DeviceAcceleratorLinuxError(RuntimeError):
    """Raised when the live device namespace cannot be inspected safely."""


def _stable_cgroup_membership(path: Path) -> str:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
        before = os.fstat(descriptor)
        payload = os.read(descriptor, 16 * 1024 + 1)
        after = os.fstat(descriptor)
    except OSError as exc:
        raise DeviceAcceleratorLinuxError(
            "process cgroup membership is not safely readable"
        ) from exc
    finally:
        if "descriptor" in locals():
            os.close(descriptor)
    if (
        not stat.S_ISREG(before.st_mode)
        or len(payload) > 16 * 1024
        or (before.st_dev, before.st_ino, before.st_size)
        != (after.st_dev, after.st_ino, after.st_size)
    ):
        raise DeviceAcceleratorLinuxError(
            "process cgroup membership changed or is invalid"
        )
    try:
        lines = payload.decode("ascii").strip().splitlines()
        if len(lines) != 1:
            raise ValueError("membership")
        hierarchy, controllers, cgroup_path = lines[0].split(":", 2)
        parts = cgroup_path.split("/")
        if (
            hierarchy != "0"
            or controllers != ""
            or not cgroup_path.startswith("/")
            or any(part in {"", ".", ".."} for part in parts[1:])
        ):
            raise ValueError("membership")
    except (UnicodeDecodeError, ValueError) as exc:
        raise DeviceAcceleratorLinuxError(
            "process cgroup v2 membership is invalid"
        ) from exc
    return cgroup_path


def observe_current_slurm_job_cgroup_path(
    *,
    job_id: int,
    expected_cgroup_id: int,
    proc_self_cgroup: Path = Path("/proc/self/cgroup"),
    cgroup_root: Path = Path("/sys/fs/cgroup"),
) -> str:
    """Prove that this process is a member of the declared Slurm job cgroup."""

    for value, field in ((job_id, "job_id"), (expected_cgroup_id, "cgroup_id")):
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise DeviceAcceleratorLinuxError(f"{field} must be positive")
    cgroup_path = _stable_cgroup_membership(Path(proc_self_cgroup))
    parts = cgroup_path.split("/")
    if f"job_{job_id}" not in parts:
        raise DeviceAcceleratorLinuxError(
            "capture process is not in the declared Slurm job cgroup"
        )
    root = Path(cgroup_root)
    if root.is_symlink() or not root.is_dir():
        raise DeviceAcceleratorLinuxError("cgroup root must be a real directory")
    target = root.joinpath(*parts[1:])
    try:
        metadata = target.lstat()
    except OSError as exc:
        raise DeviceAcceleratorLinuxError(
            "process cgroup directory is not safely readable"
        ) from exc
    if (
        target.is_symlink()
        or not stat.S_ISDIR(metadata.st_mode)
        or metadata.st_ino != expected_cgroup_id
    ):
        raise DeviceAcceleratorLinuxError(
            "process cgroup path and kernel identity disagree"
        )
    return cgroup_path


def _candidate_paths(root: Path) -> tuple[tuple[Path, VisibleAcceleratorInterface], ...]:
    candidates: list[tuple[Path, VisibleAcceleratorInterface]] = []
    try:
        top = tuple(root.iterdir())
    except OSError as exc:
        raise DeviceAcceleratorLinuxError("device root is not readable") from exc
    for path in top:
        if _NVIDIA.fullmatch(path.name):
            candidates.append((path, VisibleAcceleratorInterface.NVIDIA_CHARACTER))
        elif path.name == "kfd":
            candidates.append((path, VisibleAcceleratorInterface.AMD_KFD))
    render_root = root / "dri"
    if render_root.exists() or render_root.is_symlink():
        if render_root.is_symlink() or not render_root.is_dir():
            raise DeviceAcceleratorLinuxError("DRM device directory is unsafe")
        try:
            render_entries = tuple(render_root.iterdir())
        except OSError as exc:
            raise DeviceAcceleratorLinuxError("DRM device directory is unreadable") from exc
        for path in render_entries:
            if _DRM_RENDER.fullmatch(path.name):
                candidates.append((path, VisibleAcceleratorInterface.DRM_RENDER))
    return tuple(sorted(candidates, key=lambda item: (item[1].value, item[0].name)))


def observe_visible_accelerator_devices(
    dev_root: Path = Path("/dev"),
) -> tuple[VisibleAcceleratorDevice, ...]:
    """Record kernel device identities, never path names as device identity."""

    root = Path(dev_root)
    if root.is_symlink() or not root.is_dir():
        raise DeviceAcceleratorLinuxError("device root must be a real directory")
    observed: list[VisibleAcceleratorDevice] = []
    for path, interface in _candidate_paths(root):
        try:
            metadata = path.lstat()
        except OSError as exc:
            raise DeviceAcceleratorLinuxError(
                "accelerator device changed during inspection"
            ) from exc
        if path.is_symlink() or not stat.S_ISCHR(metadata.st_mode):
            raise DeviceAcceleratorLinuxError(
                "accelerator interface is not a character device"
            )
        observed.append(
            VisibleAcceleratorDevice(
                interface=interface,
                major=os.major(metadata.st_rdev),
                minor=os.minor(metadata.st_rdev),
            )
        )
    return tuple(sorted(set(observed)))
