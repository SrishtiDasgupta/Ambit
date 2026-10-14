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
