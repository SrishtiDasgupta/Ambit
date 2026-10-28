"""Frozen root-owned configuration for one node's launch exchange."""

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from pathlib import PurePosixPath


PRODUCTION_DISTRIBUTED_LAUNCH_CONFIGURATION_SCHEMA_V01 = (
    "ambit.production-distributed-launch-configuration/v0.1"
)
PRODUCTION_DISTRIBUTED_LAUNCH_CONFIGURATION_SCHEMA_V02 = (
    "ambit.production-distributed-launch-configuration/v0.2"
)

_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


class ProductionDistributedLaunchConfigurationValidationError(ValueError):
    """Raised when launch transport configuration is incomplete or ambiguous."""


def _digest(value: object, field: str) -> None:
    if not isinstance(value, str) or _DIGEST.fullmatch(value) is None:
        raise ProductionDistributedLaunchConfigurationValidationError(
            f"{field} must be SHA-256"
        )


def _path(value: object, field: str) -> None:
    try:
        path = PurePosixPath(value)
    except TypeError as exc:
        raise ProductionDistributedLaunchConfigurationValidationError(
            f"{field} is invalid"
        ) from exc
    if (
        not isinstance(value, str)
        or not path.is_absolute()
        or value == "/"
        or path.as_posix() != value
        or ".." in path.parts
    ):
        raise ProductionDistributedLaunchConfigurationValidationError(
            f"{field} must be canonical and absolute"
        )


@dataclass(frozen=True)
class ProductionDistributedLaunchNodeConfiguration:
    """All trusted inputs needed by one post-fork node exchange."""

    run_id: str
    job_id: int
    step_number: int
    node_name: str
    coordinator_address: str
    coordinator_port: int
    coordinator_server_hostname: str
    certificate: str
    certificate_sha256: str
    private_key: str
    private_key_sha256: str
    certificate_authority: str
    certificate_authority_sha256: str
    coordinator_certificate: str
    coordinator_certificate_sha256: str
    transport_implementation: str
    transport_implementation_sha256: str
    readiness_timeout_seconds: int
    authorization_timeout_seconds: int
    schema_version: str = (
        PRODUCTION_DISTRIBUTED_LAUNCH_CONFIGURATION_SCHEMA_V02
    )

    def __post_init__(self) -> None:
        if self.schema_version != (
            PRODUCTION_DISTRIBUTED_LAUNCH_CONFIGURATION_SCHEMA_V02
        ):
            raise ProductionDistributedLaunchConfigurationValidationError(
                "unsupported distributed launch configuration schema"
            )
        if not isinstance(self.run_id, str) or _RUN_ID.fullmatch(self.run_id) is None:
            raise ProductionDistributedLaunchConfigurationValidationError(
                "run_id is invalid"
            )
        if isinstance(self.job_id, bool) or not isinstance(
            self.job_id, int
        ) or self.job_id < 1:
            raise ProductionDistributedLaunchConfigurationValidationError(
                "job_id is invalid"
            )
        if (
            isinstance(self.step_number, bool)
            or not isinstance(self.step_number, int)
            or self.step_number < 0
        ):
            raise ProductionDistributedLaunchConfigurationValidationError(
                "step_number is invalid"
            )
        for field in ("node_name", "coordinator_server_hostname"):
            value = getattr(self, field)
            if not isinstance(value, str) or _NAME.fullmatch(value) is None:
                raise ProductionDistributedLaunchConfigurationValidationError(
                    f"{field} is invalid"
                )
        try:
            address = ipaddress.ip_address(self.coordinator_address)
        except (TypeError, ValueError) as exc:
            raise ProductionDistributedLaunchConfigurationValidationError(
                "coordinator_address must be a literal IP address"
            ) from exc
        if (
            str(address) != self.coordinator_address
            or address.is_unspecified
            or address.is_multicast
        ):
            raise ProductionDistributedLaunchConfigurationValidationError(
                "coordinator_address must be a specific canonical IP address"
            )
        if (
            isinstance(self.coordinator_port, bool)
            or not isinstance(self.coordinator_port, int)
            or not 1 <= self.coordinator_port <= 65535
        ):
            raise ProductionDistributedLaunchConfigurationValidationError(
                "coordinator_port is invalid"
            )
        for field in (
            "certificate", "private_key", "certificate_authority",
            "coordinator_certificate", "transport_implementation",
        ):
            _path(getattr(self, field), field)
        for field in (
            "certificate_sha256", "private_key_sha256",
            "certificate_authority_sha256",
            "coordinator_certificate_sha256",
            "transport_implementation_sha256",
        ):
            _digest(getattr(self, field), field)
        for field in (
            "readiness_timeout_seconds", "authorization_timeout_seconds"
        ):
            value = getattr(self, field)
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or not 1 <= value <= 300
            ):
                raise ProductionDistributedLaunchConfigurationValidationError(
                    f"{field} is invalid"
                )
