"""Trusted exact-file-handle content identity for one process exec event."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass


TRUSTED_EXECUTABLE_IDENTITY_SCHEMA_V01 = (
    "ambit.trusted-executable-identity-observation/v0.1"
)
TRUSTED_EXECUTABLE_MEASUREMENT_METHOD_V01 = (
    "trusted-open-file-handle-sha256"
)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_TOKEN = re.compile(r"^[a-z][a-z0-9._:-]*$")


class TrustedExecutableIdentityValidationError(ValueError):
    """Raised when executable content identity is weak or ambiguous."""


def _positive(value: object, field: str, *, zero: bool = False) -> None:
    minimum = 0 if zero else 1
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise TrustedExecutableIdentityValidationError(f"{field} is invalid")


def _digest(value: object, field: str) -> None:
    if not isinstance(value, str) or _SHA256.fullmatch(value) is None:
        raise TrustedExecutableIdentityValidationError(f"{field} is invalid")


@dataclass(frozen=True)
class TrustedExecutableIdentityObservation:
    """Digest obtained from the exact open file handle selected for exec."""

    run_id: str
    source_host: str
    boot_id: str
    sensor_instance_id: str
    source_sequence: int
    exec_pid: int
    process_start_ticks: int | None
    process_fork_sequence: int | None
    observed_filename: bytes
    mount_namespace_inode: int
    mount_id: int
    device_major: int
    device_minor: int
    inode: int
    inode_generation: int
    file_size: int
    ctime_ns: int
    executable_sha256: str
    trust_domain: str
    measurement_method: str = TRUSTED_EXECUTABLE_MEASUREMENT_METHOD_V01
    schema_version: str = TRUSTED_EXECUTABLE_IDENTITY_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != TRUSTED_EXECUTABLE_IDENTITY_SCHEMA_V01:
            raise TrustedExecutableIdentityValidationError(
                "unsupported trusted executable identity schema"
            )
        if self.measurement_method != TRUSTED_EXECUTABLE_MEASUREMENT_METHOD_V01:
            raise TrustedExecutableIdentityValidationError(
                "executable measurement method is not exact-file-handle SHA-256"
            )
        for value, field in (
            (self.run_id, "run_id"),
            (self.source_host, "source_host"),
            (self.sensor_instance_id, "sensor_instance_id"),
        ):
            if not isinstance(value, str) or not value or value != value.strip():
                raise TrustedExecutableIdentityValidationError(f"{field} is invalid")
        try:
            if str(uuid.UUID(self.boot_id)) != self.boot_id:
                raise ValueError
        except (ValueError, AttributeError) as exc:
            raise TrustedExecutableIdentityValidationError(
                "boot_id is invalid"
            ) from exc
        if (
            not isinstance(self.observed_filename, bytes)
            or not self.observed_filename
            or b"\x00" in self.observed_filename
        ):
            raise TrustedExecutableIdentityValidationError(
                "observed_filename is invalid"
            )
        for value, field, zero in (
            (self.source_sequence, "source_sequence", False),
            (self.exec_pid, "exec_pid", False),
            (self.mount_namespace_inode, "mount_namespace_inode", False),
            (self.mount_id, "mount_id", False),
            (self.device_major, "device_major", True),
            (self.device_minor, "device_minor", True),
            (self.inode, "inode", False),
            (self.inode_generation, "inode_generation", True),
            (self.file_size, "file_size", True),
            (self.ctime_ns, "ctime_ns", True),
        ):
            _positive(value, field, zero=zero)
        if self.process_start_ticks is not None:
            _positive(self.process_start_ticks, "process_start_ticks")
        if self.process_fork_sequence is not None:
            _positive(self.process_fork_sequence, "process_fork_sequence")
        if self.process_start_ticks is None and self.process_fork_sequence is None:
            raise TrustedExecutableIdentityValidationError(
                "process birth identity is absent"
            )
        _digest(self.executable_sha256, "executable_sha256")
        if not isinstance(self.trust_domain, str) or _TOKEN.fullmatch(
            self.trust_domain
        ) is None:
            raise TrustedExecutableIdentityValidationError(
                "trust_domain is invalid"
            )
