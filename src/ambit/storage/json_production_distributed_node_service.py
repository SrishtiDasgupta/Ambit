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
    ProductionDistributedNodeServiceConfiguration,
)
from ..schemas.sensor_bundle import SensorChannel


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
    return {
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
            or set(document) != _FIELDS
            or document["schema_version"]
            != PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V02
            or not isinstance(document["runtime"], dict)
            or set(document["runtime"]) != _RUNTIME_FIELDS
            or not isinstance(document["implementation_paths"], dict)
            or set(document["implementation_paths"])
            != {"process", "filesystem", "network"}
            or not isinstance(document["channel_preconditions"], list)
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
            schema_version=document["schema_version"],
        )
    except (KeyError, TypeError, ValueError, UnicodeDecodeError) as exc:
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
