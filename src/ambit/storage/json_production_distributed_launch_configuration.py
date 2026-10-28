"""Canonical JSON storage for distributed launch node configuration."""

from __future__ import annotations

import json
import os
from pathlib import Path

from ..schemas.production_distributed_launch_configuration import (
    PRODUCTION_DISTRIBUTED_LAUNCH_CONFIGURATION_SCHEMA_V02,
    ProductionDistributedLaunchConfigurationValidationError,
    ProductionDistributedLaunchNodeConfiguration,
)


class ProductionDistributedLaunchConfigurationDecodeError(ValueError):
    """Raised for invalid or noncanonical launch configuration JSON."""


_FIELDS = {
    "schema_version", "run_id", "job_id", "step_number", "node_name",
    "coordinator_address", "coordinator_port", "coordinator_server_hostname",
    "certificate", "certificate_sha256", "private_key",
    "private_key_sha256", "certificate_authority",
    "certificate_authority_sha256", "coordinator_certificate",
    "coordinator_certificate_sha256", "transport_implementation",
    "transport_implementation_sha256", "readiness_timeout_seconds",
    "authorization_timeout_seconds",
}


def encode_production_distributed_launch_node_configuration(
    value: ProductionDistributedLaunchNodeConfiguration,
) -> bytes:
    """Encode one exact node configuration canonically."""

    if not isinstance(value, ProductionDistributedLaunchNodeConfiguration):
        raise TypeError("value must be a distributed launch node configuration")
    return (
        json.dumps(value.__dict__, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode("utf-8")


def decode_production_distributed_launch_node_configuration(
    payload: bytes,
) -> ProductionDistributedLaunchNodeConfiguration:
    """Decode only canonical v0.2 node configuration."""

    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        document = json.loads(payload)
        if (
            not isinstance(document, dict)
            or set(document) != _FIELDS
            or document.get("schema_version")
            != PRODUCTION_DISTRIBUTED_LAUNCH_CONFIGURATION_SCHEMA_V02
        ):
            raise ValueError("fields")
        result = ProductionDistributedLaunchNodeConfiguration(**document)
    except (
        TypeError, ValueError, UnicodeDecodeError, json.JSONDecodeError,
        ProductionDistributedLaunchConfigurationValidationError,
    ) as exc:
        raise ProductionDistributedLaunchConfigurationDecodeError(
            "distributed launch node configuration is invalid"
        ) from exc
    if encode_production_distributed_launch_node_configuration(result) != payload:
        raise ProductionDistributedLaunchConfigurationDecodeError(
            "distributed launch node configuration is noncanonical"
        )
    return result


def write_production_distributed_launch_node_configuration(
    path: Path, value: ProductionDistributedLaunchNodeConfiguration
) -> None:
    """Publish one root-staged node configuration without replacement."""

    if not isinstance(path, Path) or not path.is_absolute():
        raise ValueError("path must be absolute")
    payload = encode_production_distributed_launch_node_configuration(value)
    descriptor = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0),
        0o600,
    )
    try:
        os.fchmod(descriptor, 0o600)
        offset = 0
        while offset < len(payload):
            written = os.write(descriptor, payload[offset:])
            if written < 1:
                raise OSError("short write")
            offset += written
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
