"""Linux device-namespace visibility probe for accelerator interfaces."""

from __future__ import annotations

import enum
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path

from .schemas.device_accelerator import (
    VisibleAcceleratorDevice,
    VisibleAcceleratorInterface,
)


_NVIDIA = re.compile(r"^nvidia[0-9]+$")
_DRM_RENDER = re.compile(r"^renderD[0-9]+$")
_PCI_ID = re.compile(r"^0x[0-9a-f]{4}$")


class AcceleratorCandidateDisposition(str, enum.Enum):
    """Whether a visible kernel interface is a compute-accelerator candidate."""

    ACCELERATOR = "accelerator"
    EXCLUDED = "excluded-non-compute"


@dataclass(frozen=True, order=True)
class AcceleratorDeviceCandidate:
    """Auditable classification of one visible accelerator-like device node."""

    interface: VisibleAcceleratorInterface
    major: int
    minor: int
    driver: str | None
    pci_vendor_id: str | None
    pci_device_id: str | None
    disposition: AcceleratorCandidateDisposition
    reason_code: str | None

    def __post_init__(self) -> None:
        if not isinstance(self.interface, VisibleAcceleratorInterface):
            raise ValueError("candidate interface is invalid")
        if any(
            isinstance(value, bool) or not isinstance(value, int) or value < 0
            for value in (self.major, self.minor)
        ):
            raise ValueError("candidate kernel identity is invalid")
        if self.driver is not None and (
            not isinstance(self.driver, str)
            or not self.driver
            or "/" in self.driver
        ):
            raise ValueError("candidate driver is invalid")
        for value in (self.pci_vendor_id, self.pci_device_id):
            if value is not None and (
                not isinstance(value, str) or _PCI_ID.fullmatch(value) is None
            ):
                raise ValueError("candidate PCI identity is invalid")
        expected, reason = _candidate_classification(
            self.interface,
            self.driver,
            self.pci_vendor_id,
            self.pci_device_id,
        )
        if self.disposition is not expected or self.reason_code != reason:
            raise ValueError("candidate classification disagrees with identity")


class DeviceAcceleratorLinuxError(RuntimeError):
    """Raised when the live device namespace cannot be inspected safely."""


def _candidate_classification(
    interface: VisibleAcceleratorInterface,
    driver: str | None,
    pci_vendor_id: str | None,
    pci_device_id: str | None,
) -> tuple[AcceleratorCandidateDisposition, str | None]:
    if interface is VisibleAcceleratorInterface.DRM_RENDER:
        if driver is None or pci_vendor_id is None or pci_device_id is None:
            raise ValueError("DRM render identity is incomplete")
        if (
            driver == "virtio-pci"
            and pci_vendor_id == "0x1af4"
            and pci_device_id == "0x1050"
        ):
            return (
                AcceleratorCandidateDisposition.EXCLUDED,
                "virtio-display-device",
            )
    return AcceleratorCandidateDisposition.ACCELERATOR, None


def classify_accelerator_candidate(
    *,
    interface: VisibleAcceleratorInterface,
    major: int,
    minor: int,
    driver: str | None,
    pci_vendor_id: str | None,
    pci_device_id: str | None,
) -> AcceleratorDeviceCandidate:
    """Classify one kernel device identity using explicit compute semantics."""

    try:
        disposition, reason = _candidate_classification(
            interface, driver, pci_vendor_id, pci_device_id
        )
    except ValueError as exc:
        raise DeviceAcceleratorLinuxError(str(exc)) from exc
    return AcceleratorDeviceCandidate(
        interface=interface,
        major=major,
        minor=minor,
        driver=driver,
        pci_vendor_id=pci_vendor_id,
        pci_device_id=pci_device_id,
        disposition=disposition,
        reason_code=reason,
    )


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


def _small_sysfs_text(path: Path, field: str) -> str:
    try:
        payload = path.read_bytes()
    except OSError as exc:
        raise DeviceAcceleratorLinuxError(f"DRM {field} is unreadable") from exc
    if not payload or len(payload) > 128:
        raise DeviceAcceleratorLinuxError(f"DRM {field} is invalid")
    try:
        value = payload.decode("ascii").strip().lower()
    except UnicodeDecodeError as exc:
        raise DeviceAcceleratorLinuxError(f"DRM {field} is invalid") from exc
    return value


def _drm_kernel_identity(
    *, major: int, minor: int, sys_dev_char_root: Path
) -> tuple[str, str, str]:
    root = Path(sys_dev_char_root)
    if root.is_symlink() or not root.is_dir():
        raise DeviceAcceleratorLinuxError("sysfs character-device root is unsafe")
    device = root / f"{major}:{minor}" / "device"
    try:
        resolved = device.resolve(strict=True)
    except OSError as exc:
        raise DeviceAcceleratorLinuxError("DRM render identity is incomplete") from exc
    ancestors = (resolved, *tuple(resolved.parents)[:8])
    for candidate in ancestors:
        try:
            subsystem = (candidate / "subsystem").resolve(strict=True).name
        except OSError:
            continue
        if subsystem != "pci":
            continue
        try:
            driver = (candidate / "driver").resolve(strict=True).name
            vendor = _small_sysfs_text(candidate / "vendor", "vendor identity")
            pci_device = _small_sysfs_text(
                candidate / "device", "device identity"
            )
        except OSError as exc:
            raise DeviceAcceleratorLinuxError(
                "DRM render identity is incomplete"
            ) from exc
        if (
            not driver
            or _PCI_ID.fullmatch(vendor) is None
            or _PCI_ID.fullmatch(pci_device) is None
        ):
            raise DeviceAcceleratorLinuxError("DRM render identity is incomplete")
        return driver, vendor, pci_device
    raise DeviceAcceleratorLinuxError("DRM render PCI identity is unavailable")


def observe_accelerator_device_candidates(
    dev_root: Path = Path("/dev"),
    sys_dev_char_root: Path = Path("/sys/dev/char"),
) -> tuple[AcceleratorDeviceCandidate, ...]:
    """Observe and classify every accelerator-like character-device candidate."""

    root = Path(dev_root)
    if root.is_symlink() or not root.is_dir():
        raise DeviceAcceleratorLinuxError("device root must be a real directory")
    observed: list[AcceleratorDeviceCandidate] = []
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
        major = os.major(metadata.st_rdev)
        minor = os.minor(metadata.st_rdev)
        driver: str | None = None
        vendor: str | None = None
        pci_device: str | None = None
        if interface is VisibleAcceleratorInterface.DRM_RENDER:
            driver, vendor, pci_device = _drm_kernel_identity(
                major=major,
                minor=minor,
                sys_dev_char_root=sys_dev_char_root,
            )
        observed.append(
            classify_accelerator_candidate(
                interface=interface,
                major=major,
                minor=minor,
                driver=driver,
                pci_vendor_id=vendor,
                pci_device_id=pci_device,
            )
        )
    return tuple(sorted(set(observed)))


def derive_visible_accelerator_devices(
    candidates: tuple[AcceleratorDeviceCandidate, ...],
) -> tuple[VisibleAcceleratorDevice, ...]:
    """Project classified compute candidates into applicability evidence."""

    if not isinstance(candidates, tuple) or any(
        not isinstance(item, AcceleratorDeviceCandidate) for item in candidates
    ):
        raise DeviceAcceleratorLinuxError("device candidates are invalid")
    return tuple(
        sorted(
            {
                VisibleAcceleratorDevice(item.interface, item.major, item.minor)
                for item in candidates
                if item.disposition is AcceleratorCandidateDisposition.ACCELERATOR
            }
        )
    )


def observe_visible_accelerator_devices(
    dev_root: Path = Path("/dev"),
) -> tuple[VisibleAcceleratorDevice, ...]:
    """Record kernel device identities, never path names as device identity."""

    return derive_visible_accelerator_devices(
        observe_accelerator_device_candidates(dev_root=dev_root)
    )
