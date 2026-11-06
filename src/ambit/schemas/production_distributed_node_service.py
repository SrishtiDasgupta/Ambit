"""Frozen configuration for one root-owned distributed node supervisor."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from ..production_event_stream_activation_linux import (
    ProductionEventStreamImplementationPaths,
)
from ..production_event_stream_runtime_linux import (
    ProductionEventStreamRuntimeConfiguration,
)
from .sensor_bundle import SensorChannel
from ..trusted_executable_authority_runtime import (
    TrustedExecutableAuthorityRuntimeTemplate,
)


PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V02 = (
    "ambit.production-distributed-node-service/v0.2"
)
PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V03 = (
    "ambit.production-distributed-node-service/v0.3"
)
PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V04 = (
    "ambit.production-distributed-node-service/v0.4"
)
PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V05 = (
    "ambit.production-distributed-node-service/v0.5"
)
PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V06 = (
    "ambit.production-distributed-node-service/v0.6"
)
PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V07 = (
    "ambit.production-distributed-node-service/v0.7"
)
_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


class ProductionDistributedNodeServiceValidationError(ValueError):
    """Raised when a supervisor service configuration is incomplete."""


def _absolute(path: object, field: str) -> None:
    if (
        not isinstance(path, Path)
        or not path.is_absolute()
        or path == Path("/")
        or ".." in path.parts
    ):
        raise ProductionDistributedNodeServiceValidationError(
            f"{field} is invalid"
        )


@dataclass(frozen=True)
class ProductionNativeSnapshotInputs:
    """Immutable source controls for live credential and device snapshots."""

    credential_classification: Path
    credential_classification_sha256: str
    credential_configuration: Path
    credential_configuration_sha256: str
    credential_implementation: Path
    credential_implementation_sha256: str
    device_configuration: Path
    device_configuration_sha256: str
    device_implementation: Path
    device_implementation_sha256: str
    scontrol: Path
    scontrol_sha256: str

    def __post_init__(self) -> None:
        for field in (
            "credential_classification",
            "credential_configuration",
            "credential_implementation",
            "device_configuration",
            "device_implementation",
            "scontrol",
        ):
            _absolute(getattr(self, field), field)
        if any(
            not isinstance(getattr(self, field), str)
            or _DIGEST.fullmatch(getattr(self, field)) is None
            for field in (
                "credential_classification_sha256",
                "credential_configuration_sha256",
                "credential_implementation_sha256",
                "device_configuration_sha256",
                "device_implementation_sha256",
                "scontrol_sha256",
            )
        ):
            raise ProductionDistributedNodeServiceValidationError(
                "native snapshot input digest is invalid"
            )


@dataclass(frozen=True)
class ProductionDistributedNodeServiceConfiguration:
    """Every immutable input used across prolog, post-fork, and epilog."""

    run_id: str
    job_id: int
    step_number: int
    node_name: str
    coordination_root: Path
    plan_sha256: str
    service_executable: Path
    service_executable_sha256: str
    systemd_run: Path
    systemd_run_sha256: str
    systemctl: Path
    systemctl_sha256: str
    activation_implementation: Path
    activation_implementation_sha256: str
    runtime: ProductionEventStreamRuntimeConfiguration
    implementation_paths: ProductionEventStreamImplementationPaths
    channel_preconditions: tuple[tuple[SensorChannel, Path], ...]
    seal_destination: Path
    expected_local_task_count: int
    request_timeout_seconds: int
    workload_image_sha256: str | None = None
    workload_command_argv_sha256: str | None = None
    workload_command_argv_sha256s: tuple[str, ...] | None = None
    apptainer_executable_sha256: str | None = None
    apptainer_executable_sha256s: tuple[str, ...] | None = None
    snapshot_inputs: ProductionNativeSnapshotInputs | None = None
    executable_authority: TrustedExecutableAuthorityRuntimeTemplate | None = None
    schema_version: str = PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V02

    def __post_init__(self) -> None:
        if (
            self.schema_version not in {
                PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V02,
                PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V03,
                PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V04,
                PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V05,
                PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V06,
                PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V07,
            }
            or not isinstance(self.run_id, str)
            or _RUN_ID.fullmatch(self.run_id) is None
            or isinstance(self.job_id, bool)
            or not isinstance(self.job_id, int)
            or self.job_id < 1
            or isinstance(self.step_number, bool)
            or not isinstance(self.step_number, int)
            or self.step_number < 0
            or not isinstance(self.node_name, str)
            or _NAME.fullmatch(self.node_name) is None
            or not isinstance(self.plan_sha256, str)
            or _DIGEST.fullmatch(self.plan_sha256) is None
            or not isinstance(self.service_executable_sha256, str)
            or _DIGEST.fullmatch(self.service_executable_sha256) is None
            or not isinstance(self.systemd_run_sha256, str)
            or _DIGEST.fullmatch(self.systemd_run_sha256) is None
            or not isinstance(self.systemctl_sha256, str)
            or _DIGEST.fullmatch(self.systemctl_sha256) is None
            or not isinstance(self.activation_implementation_sha256, str)
            or _DIGEST.fullmatch(self.activation_implementation_sha256) is None
            or not isinstance(
                self.runtime, ProductionEventStreamRuntimeConfiguration
            )
            or self.runtime.run_id != self.run_id
            or not isinstance(
                self.implementation_paths,
                ProductionEventStreamImplementationPaths,
            )
            or not isinstance(self.channel_preconditions, tuple)
            or tuple(
                item[0]
                for item in self.channel_preconditions
                if isinstance(item, tuple) and len(item) == 2
            )
            != tuple(SensorChannel)
            or any(
                not isinstance(item, tuple)
                or len(item) != 2
                or not isinstance(item[0], SensorChannel)
                or not isinstance(item[1], Path)
                or not item[1].is_absolute()
                or item[1] == Path("/")
                or ".." in item[1].parts
                for item in self.channel_preconditions
            )
            or isinstance(self.request_timeout_seconds, bool)
            or not isinstance(self.request_timeout_seconds, int)
            or not 1 <= self.request_timeout_seconds <= 300
            or isinstance(self.expected_local_task_count, bool)
            or not isinstance(self.expected_local_task_count, int)
            or self.expected_local_task_count < 1
            or (
                self.schema_version
                == PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V07
                and not isinstance(
                    self.executable_authority,
                    TrustedExecutableAuthorityRuntimeTemplate,
                )
            )
            or (
                self.schema_version
                != PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V07
                and self.executable_authority is not None
            )
            or (
                self.schema_version
                in {
                    PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V03,
                    PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V04,
                    PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V05,
                    PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V06,
                    PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V07,
                }
                and any(
                    not isinstance(value, str)
                    or _DIGEST.fullmatch(value) is None
                    for value in (
                        self.workload_image_sha256,
                        (
                            self.workload_command_argv_sha256
                            if self.workload_command_argv_sha256s is None
                            else self.workload_command_argv_sha256s[0]
                            if self.workload_command_argv_sha256s
                            else None
                        ),
                        (
                            self.apptainer_executable_sha256
                            if self.apptainer_executable_sha256s is None
                            else self.apptainer_executable_sha256s[0]
                            if self.apptainer_executable_sha256s
                            else None
                        ),
                    )
                )
            )
            or (
                self.workload_command_argv_sha256s is not None
                and (
                    self.schema_version not in {
                        PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V06,
                        PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V07,
                    }
                    or self.workload_command_argv_sha256 is not None
                    or self.workload_command_argv_sha256s
                    != tuple(sorted(set(self.workload_command_argv_sha256s)))
                    or any(
                        _DIGEST.fullmatch(value) is None
                        for value in self.workload_command_argv_sha256s
                    )
                )
            )
            or (
                self.apptainer_executable_sha256s is not None
                and (
                    self.schema_version not in {
                        PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V05,
                        PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V06,
                        PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V07,
                    }
                    or self.apptainer_executable_sha256 is not None
                    or self.apptainer_executable_sha256s
                    != tuple(sorted(set(self.apptainer_executable_sha256s)))
                    or any(_DIGEST.fullmatch(value) is None for value in self.apptainer_executable_sha256s)
                )
            )
            or (
                self.schema_version
                == PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V02
                and any(
                    value is not None
                    for value in (
                        self.workload_image_sha256,
                        self.workload_command_argv_sha256,
                        self.workload_command_argv_sha256s,
                        self.apptainer_executable_sha256,
                        self.apptainer_executable_sha256s,
                    )
                )
            )
            or (
                self.schema_version
                in {
                    PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V04,
                    PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V05,
                    PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V06,
                    PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V07,
                }
                and not isinstance(
                    self.snapshot_inputs, ProductionNativeSnapshotInputs
                )
            )
            or (
                self.schema_version
                not in {
                    PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V04,
                    PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V05,
                    PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V06,
                    PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V07,
                }
                and self.snapshot_inputs is not None
            )
        ):
            raise ProductionDistributedNodeServiceValidationError(
                "distributed node service configuration is invalid"
            )
        for field in (
            "coordination_root",
            "service_executable",
            "systemd_run",
            "systemctl",
            "activation_implementation",
            "seal_destination",
        ):
            _absolute(getattr(self, field), field)
