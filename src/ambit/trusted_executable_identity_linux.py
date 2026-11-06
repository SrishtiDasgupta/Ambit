"""Linux exact-open-handle producer for trusted executable observations."""

from __future__ import annotations

import hashlib
import os
import stat
from dataclasses import dataclass

from .schemas.trusted_executable_identity import (
    TrustedExecutableIdentityObservation,
)


class TrustedExecutableIdentityLinuxError(ValueError):
    """Raised when an open executable handle and kernel attestation disagree."""


def _positive(value: object, field: str, *, zero: bool = False) -> None:
    minimum = 0 if zero else 1
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise TrustedExecutableIdentityLinuxError(f"{field} is invalid")


@dataclass(frozen=True)
class TrustedExecutableKernelAttestation:
    """File identity sampled by the kernel at the exact exec event."""

    device_major: int
    device_minor: int
    inode: int
    inode_generation: int
    file_size: int
    ctime_ns: int
    mount_namespace_inode: int
    mount_id: int

    def __post_init__(self) -> None:
        for value, field, zero in (
            (self.device_major, "device_major", True),
            (self.device_minor, "device_minor", True),
            (self.inode, "inode", False),
            (self.inode_generation, "inode_generation", True),
            (self.file_size, "file_size", True),
            (self.ctime_ns, "ctime_ns", True),
            (self.mount_namespace_inode, "mount_namespace_inode", False),
            (self.mount_id, "mount_id", False),
        ):
            _positive(value, field, zero=zero)


def _identity(value: os.stat_result) -> tuple[int, ...]:
    return (
        value.st_dev,
        value.st_ino,
        value.st_mode,
        value.st_size,
        value.st_mtime_ns,
        value.st_ctime_ns,
    )


def observe_trusted_executable_handle(
    *,
    descriptor: int,
    attestation: TrustedExecutableKernelAttestation,
    run_id: str,
    source_host: str,
    boot_id: str,
    sensor_instance_id: str,
    source_sequence: int,
    exec_pid: int,
    process_start_ticks: int | None,
    process_fork_sequence: int | None,
    observed_filename: bytes,
    trust_domain: str,
) -> TrustedExecutableIdentityObservation:
    """Hash one already-open exec handle after exact kernel identity agreement."""

    if (
        isinstance(descriptor, bool)
        or not isinstance(descriptor, int)
        or descriptor < 0
        or not isinstance(attestation, TrustedExecutableKernelAttestation)
    ):
        raise TrustedExecutableIdentityLinuxError(
            "executable handle request is invalid"
        )
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise OSError("not regular")
        observed = (
            os.major(before.st_dev),
            os.minor(before.st_dev),
            before.st_ino,
            before.st_size,
            before.st_ctime_ns,
        )
        expected = (
            attestation.device_major,
            attestation.device_minor,
            attestation.inode,
            attestation.file_size,
            attestation.ctime_ns,
        )
        if observed != expected:
            raise TrustedExecutableIdentityLinuxError(
                "open executable handle and kernel attestation disagree"
            )
        digest = hashlib.sha256()
        offset = 0
        while offset < before.st_size:
            chunk = os.pread(
                descriptor,
                min(1024 * 1024, before.st_size - offset),
                offset,
            )
            if not chunk:
                raise OSError("short read")
            digest.update(chunk)
            offset += len(chunk)
        after = os.fstat(descriptor)
    except TrustedExecutableIdentityLinuxError:
        raise
    except OSError as exc:
        raise TrustedExecutableIdentityLinuxError(
            "executable handle is unavailable or unsafe"
        ) from exc
    if _identity(before) != _identity(after):
        raise TrustedExecutableIdentityLinuxError(
            "executable handle changed while hashed"
        )
    try:
        return TrustedExecutableIdentityObservation(
            run_id=run_id,
            source_host=source_host,
            boot_id=boot_id,
            sensor_instance_id=sensor_instance_id,
            source_sequence=source_sequence,
            exec_pid=exec_pid,
            process_start_ticks=process_start_ticks,
            process_fork_sequence=process_fork_sequence,
            observed_filename=observed_filename,
            mount_namespace_inode=attestation.mount_namespace_inode,
            mount_id=attestation.mount_id,
            device_major=attestation.device_major,
            device_minor=attestation.device_minor,
            inode=attestation.inode,
            inode_generation=attestation.inode_generation,
            file_size=attestation.file_size,
            ctime_ns=attestation.ctime_ns,
            executable_sha256=digest.hexdigest(),
            trust_domain=trust_domain,
        )
    except ValueError as exc:
        raise TrustedExecutableIdentityLinuxError(
            "executable observation metadata is invalid"
        ) from exc
