"""Canonical JSON storage for a distributed node supervisor service."""

from __future__ import annotations

import json
import os
from pathlib import Path

from ..production_event_stream_activation_linux import (
    ProductionEventStreamImplementationPaths,
)
from ..production_event_stream_runtime_linux import (
    ProductionEventStreamRuntimeConfiguration,
)
from ..schemas.production_distributed_node_service import (
    PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V02,
    PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V03,
    PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V04,
    PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V05,
    PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V06,
    PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V07,
    ProductionDistributedNodeServiceConfiguration,
    ProductionNativeSnapshotInputs,
)
from ..schemas.sensor_bundle import SensorChannel
from ..trusted_executable_authority_runtime import (
    TrustedExecutableAuthorityRuntimeError,
    TrustedExecutableAuthorityRuntimeTemplate,
)


class ProductionDistributedNodeServiceDecodeError(ValueError):
    """Raised for invalid or noncanonical node service JSON."""


_FIELDS = {
    "schema_version", "run_id", "job_id", "step_number", "node_name",
    "coordination_root", "plan_sha256", "activation_implementation",
    "activation_implementation_sha256", "runtime", "implementation_paths",
    "channel_preconditions", "seal_destination", "request_timeout_seconds",
    "service_executable", "service_executable_sha256", "systemd_run",
    "systemd_run_sha256", "systemctl", "systemctl_sha256",
    "expected_local_task_count",
}
_V03_FIELDS = _FIELDS | {
    "workload_image_sha256", "workload_command_argv_sha256",
    "apptainer_executable_sha256",
}
_V04_FIELDS = _V03_FIELDS | {"snapshot_inputs"}
_V05_FIELDS = (_V04_FIELDS - {"apptainer_executable_sha256"}) | {
    "apptainer_executable_sha256s"
}
_V06_FIELDS = (_V05_FIELDS - {"workload_command_argv_sha256"}) | {
    "workload_command_argv_sha256s"
}
_V07_FIELDS = _V06_FIELDS | {"executable_authority"}
_SNAPSHOT_INPUT_PATHS = {
    "credential_classification",
    "credential_configuration",
    "credential_implementation",
    "device_configuration",
    "device_implementation",
    "scontrol",
}
_SNAPSHOT_INPUT_FIELDS = set(ProductionNativeSnapshotInputs.__dataclass_fields__)
_RUNTIME_PATHS = {
    "coordination_root", "cgroup_root", "cgroup_probe", "runtime_identity",
    "process_collector", "process_bpf", "filesystem_collector",
    "filesystem_bpf", "network_lifecycle_collector", "network_lifecycle_bpf",
    "network_connect_collector", "network_connect_bpf",
    "network_dns_collector", "network_dns_bpf", "proc_root", "boot_id_path",
    "btf_path",
}
_RUNTIME_FIELDS = set(ProductionEventStreamRuntimeConfiguration.__dataclass_fields__)


def _document(value: ProductionDistributedNodeServiceConfiguration) -> dict:
    runtime = {
        name: (
            str(getattr(value.runtime, name))
            if name in _RUNTIME_PATHS
            else getattr(value.runtime, name)
        )
        for name in _RUNTIME_FIELDS
    }
    document = {
        "activation_implementation": str(value.activation_implementation),
        "activation_implementation_sha256": value.activation_implementation_sha256,
        "channel_preconditions": [
            {"channel": channel.value, "path": str(path)}
            for channel, path in value.channel_preconditions
        ],
        "coordination_root": str(value.coordination_root),
        "implementation_paths": {
            "filesystem": value.implementation_paths.filesystem,
            "network": value.implementation_paths.network,
            "process": value.implementation_paths.process,
        },
        "job_id": value.job_id,
        "expected_local_task_count": value.expected_local_task_count,
        "node_name": value.node_name,
        "plan_sha256": value.plan_sha256,
        "request_timeout_seconds": value.request_timeout_seconds,
        "run_id": value.run_id,
        "runtime": runtime,
        "schema_version": value.schema_version,
        "seal_destination": str(value.seal_destination),
        "service_executable": str(value.service_executable),
        "service_executable_sha256": value.service_executable_sha256,
        "step_number": value.step_number,
        "systemd_run": str(value.systemd_run),
        "systemd_run_sha256": value.systemd_run_sha256,
        "systemctl": str(value.systemctl),
        "systemctl_sha256": value.systemctl_sha256,
    }
    if value.schema_version in {
        PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V03,
        PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V04,
        PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V05,
        PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V06,
        PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V07,
    }:
        document.update(
            {
                "workload_image_sha256": value.workload_image_sha256,
                **(
                    {"workload_command_argv_sha256s": list(value.workload_command_argv_sha256s or ())}
                    if value.schema_version in {
                        PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V06,
                        PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V07,
                    }
                    else {"workload_command_argv_sha256": value.workload_command_argv_sha256}
                ),
                **(
                    {"apptainer_executable_sha256s": list(value.apptainer_executable_sha256s or ())}
                    if value.schema_version in {
                        PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V05,
                        PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V06,
                        PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V07,
                    }
                    else {"apptainer_executable_sha256": value.apptainer_executable_sha256}
                ),
            }
        )
    if value.schema_version in {
        PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V04,
        PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V05,
        PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V06,
        PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V07,
    }:
        assert value.snapshot_inputs is not None
        document["snapshot_inputs"] = {
            name: (
                str(getattr(value.snapshot_inputs, name))
                if name in _SNAPSHOT_INPUT_PATHS
                else getattr(value.snapshot_inputs, name)
            )
            for name in _SNAPSHOT_INPUT_FIELDS
        }
    if value.schema_version == PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V07:
        assert value.executable_authority is not None
        document["executable_authority"] = {
            "handoff_collector": str(
                value.executable_authority.handoff_collector
            ),
            "output_relative_path": value.executable_authority.output_relative_path,
            "successful_exec_bpf": str(
                value.executable_authority.successful_exec_bpf
            ),
            "successful_exec_collector": str(
                value.executable_authority.successful_exec_collector
            ),
            "trust_domain": value.executable_authority.trust_domain,
            "watched_mounts": [
                str(path) for path in value.executable_authority.watched_mounts
            ],
        }
    return document


def encode_production_distributed_node_service_configuration(
    value: ProductionDistributedNodeServiceConfiguration,
) -> bytes:
    if not isinstance(value, ProductionDistributedNodeServiceConfiguration):
        raise TypeError("value must be a node service configuration")
    return (
        json.dumps(_document(value), sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode("utf-8")


def decode_production_distributed_node_service_configuration(
    payload: bytes,
) -> ProductionDistributedNodeServiceConfiguration:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        document = json.loads(payload)
        if (
            not isinstance(document, dict)
            or (
                document.get("schema_version")
                == PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V02
                and set(document) != _FIELDS
            )
            or (
                document.get("schema_version")
                == PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V03
                and set(document) != _V03_FIELDS
            )
            or (
                document.get("schema_version")
                == PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V04
                and set(document) != _V04_FIELDS
            )
            or (
                document.get("schema_version")
                == PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V05
                and set(document) != _V05_FIELDS
            )
            or (
                document.get("schema_version")
                == PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V06
                and set(document) != _V06_FIELDS
            )
            or (
                document.get("schema_version")
                == PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V07
                and set(document) != _V07_FIELDS
            )
            or document.get("schema_version") not in {
                PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V02,
                PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V03,
                PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V04,
                PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V05,
                PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V06,
                PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V07,
            }
            or not isinstance(document["runtime"], dict)
            or set(document["runtime"]) != _RUNTIME_FIELDS
            or (
                document.get("schema_version")
                == PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V07
                and (
                    not isinstance(document.get("executable_authority"), dict)
                    or set(document["executable_authority"])
                    != {
                        "handoff_collector",
                        "output_relative_path",
                        "successful_exec_bpf",
                        "successful_exec_collector",
                        "trust_domain",
                        "watched_mounts",
                    }
                )
            )
            or not isinstance(document["implementation_paths"], dict)
            or set(document["implementation_paths"])
            != {"process", "filesystem", "network"}
            or not isinstance(document["channel_preconditions"], list)
            or (
                document.get("schema_version")
                in {
                    PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V04,
                    PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V05,
                    PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V06,
                    PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V07,
                }
                and (
                    not isinstance(document["snapshot_inputs"], dict)
                    or set(document["snapshot_inputs"])
                    != _SNAPSHOT_INPUT_FIELDS
                )
            )
        ):
            raise ValueError("fields")
        runtime_values = dict(document["runtime"])
        for name in _RUNTIME_PATHS:
            runtime_values[name] = Path(runtime_values[name])
        preconditions = tuple(
            (SensorChannel(item["channel"]), Path(item["path"]))
            for item in document["channel_preconditions"]
            if isinstance(item, dict) and set(item) == {"channel", "path"}
        )
        if len(preconditions) != len(document["channel_preconditions"]):
            raise ValueError("preconditions")
        snapshot_inputs = None
        if document["schema_version"] in {
            PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V04,
            PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V05,
            PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V06,
            PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V07,
        }:
            snapshot_values = dict(document["snapshot_inputs"])
            for name in _SNAPSHOT_INPUT_PATHS:
                snapshot_values[name] = Path(snapshot_values[name])
            snapshot_inputs = ProductionNativeSnapshotInputs(**snapshot_values)
        executable_authority = None
        if document["schema_version"] == PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V07:
            authority = document["executable_authority"]
            executable_authority = TrustedExecutableAuthorityRuntimeTemplate(
                handoff_collector=Path(authority["handoff_collector"]),
                successful_exec_collector=Path(
                    authority["successful_exec_collector"]
                ),
                successful_exec_bpf=Path(authority["successful_exec_bpf"]),
                watched_mounts=tuple(
                    Path(path) for path in authority["watched_mounts"]
                ),
                trust_domain=authority["trust_domain"],
                output_relative_path=authority["output_relative_path"],
            )
        result = ProductionDistributedNodeServiceConfiguration(
            run_id=document["run_id"],
            job_id=document["job_id"],
            expected_local_task_count=document["expected_local_task_count"],
            step_number=document["step_number"],
            node_name=document["node_name"],
            coordination_root=Path(document["coordination_root"]),
            plan_sha256=document["plan_sha256"],
            service_executable=Path(document["service_executable"]),
            service_executable_sha256=document["service_executable_sha256"],
            systemd_run=Path(document["systemd_run"]),
            systemd_run_sha256=document["systemd_run_sha256"],
            systemctl=Path(document["systemctl"]),
            systemctl_sha256=document["systemctl_sha256"],
            activation_implementation=Path(
                document["activation_implementation"]
            ),
            activation_implementation_sha256=(
                document["activation_implementation_sha256"]
            ),
            runtime=ProductionEventStreamRuntimeConfiguration(**runtime_values),
            implementation_paths=ProductionEventStreamImplementationPaths(
                **document["implementation_paths"]
            ),
            channel_preconditions=preconditions,
            seal_destination=Path(document["seal_destination"]),
            request_timeout_seconds=document["request_timeout_seconds"],
            workload_image_sha256=document.get("workload_image_sha256"),
            workload_command_argv_sha256=document.get(
                "workload_command_argv_sha256"
            ),
            workload_command_argv_sha256s=(
                tuple(document["workload_command_argv_sha256s"])
                if "workload_command_argv_sha256s" in document
                else None
            ),
            apptainer_executable_sha256=document.get(
                "apptainer_executable_sha256"
            ),
            apptainer_executable_sha256s=(
                tuple(document["apptainer_executable_sha256s"])
                if "apptainer_executable_sha256s" in document else None
            ),
            snapshot_inputs=snapshot_inputs,
            executable_authority=executable_authority,
            schema_version=document["schema_version"],
        )
    except (
        KeyError,
        TypeError,
        ValueError,
        UnicodeDecodeError,
        TrustedExecutableAuthorityRuntimeError,
    ) as exc:
        raise ProductionDistributedNodeServiceDecodeError(
            "distributed node service configuration is invalid"
        ) from exc
    if encode_production_distributed_node_service_configuration(result) != payload:
        raise ProductionDistributedNodeServiceDecodeError(
            "distributed node service configuration is noncanonical"
        )
    return result


def write_production_distributed_node_service_configuration(
    path: Path,
    value: ProductionDistributedNodeServiceConfiguration,
) -> None:
    if (
        not isinstance(path, Path)
        or not path.is_absolute()
        or path == Path("/")
        or ".." in path.parts
    ):
        raise ValueError("node service configuration path is invalid")
    payload = encode_production_distributed_node_service_configuration(value)
    descriptor = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL
        | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0),
        0o600,
    )
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(descriptor)
