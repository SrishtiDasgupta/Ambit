"""Canonical JSONL codec for trusted executable identity observations."""

from __future__ import annotations

import base64
import binascii
import json

from ..schemas.trusted_executable_identity import (
    TrustedExecutableIdentityObservation,
    TrustedExecutableIdentityValidationError,
)


def _value(item: TrustedExecutableIdentityObservation) -> dict[str, object]:
    return {
        "boot_id": item.boot_id,
        "ctime_ns": item.ctime_ns,
        "device_major": item.device_major,
        "device_minor": item.device_minor,
        "exec_pid": item.exec_pid,
        "executable_sha256": item.executable_sha256,
        "file_size": item.file_size,
        "inode": item.inode,
        "inode_generation": item.inode_generation,
        "measurement_method": item.measurement_method,
        "mount_id": item.mount_id,
        "mount_namespace_inode": item.mount_namespace_inode,
        "observed_filename_base64": base64.b64encode(
            item.observed_filename
        ).decode("ascii"),
        "process_fork_sequence": item.process_fork_sequence,
        "process_start_ticks": item.process_start_ticks,
        "run_id": item.run_id,
        "schema_version": item.schema_version,
        "sensor_instance_id": item.sensor_instance_id,
        "source_host": item.source_host,
        "source_sequence": item.source_sequence,
        "trust_domain": item.trust_domain,
    }


def encode_trusted_executable_identity_observations(
    values: tuple[TrustedExecutableIdentityObservation, ...],
) -> bytes:
    if (
        not isinstance(values, tuple)
        or not values
        or any(
            not isinstance(item, TrustedExecutableIdentityObservation)
            for item in values
        )
        or tuple((item.source_host, item.source_sequence) for item in values)
        != tuple(sorted({(item.source_host, item.source_sequence) for item in values}))
    ):
        raise TypeError("trusted executable observations must be unique and ordered")
    return b"".join(
        (
            json.dumps(
                _value(item),
                allow_nan=False,
                sort_keys=True,
                separators=(",", ":"),
            )
            + "\n"
        ).encode("utf-8")
        for item in values
    )


def decode_trusted_executable_identity_observations(
    payload: bytes,
) -> tuple[TrustedExecutableIdentityObservation, ...]:
    try:
        documents = [
            json.loads(line) for line in payload.splitlines() if line
        ]
        if not documents:
            raise ValueError("observation stream is empty")
        result = tuple(
            TrustedExecutableIdentityObservation(
                run_id=item["run_id"],
                source_host=item["source_host"],
                boot_id=item["boot_id"],
                sensor_instance_id=item["sensor_instance_id"],
                source_sequence=item["source_sequence"],
                exec_pid=item["exec_pid"],
                process_start_ticks=item["process_start_ticks"],
                process_fork_sequence=item["process_fork_sequence"],
                observed_filename=base64.b64decode(
                    item["observed_filename_base64"], validate=True
                ),
                mount_namespace_inode=item["mount_namespace_inode"],
                mount_id=item["mount_id"],
                device_major=item["device_major"],
                device_minor=item["device_minor"],
                inode=item["inode"],
                inode_generation=item["inode_generation"],
                file_size=item["file_size"],
                ctime_ns=item["ctime_ns"],
                executable_sha256=item["executable_sha256"],
                trust_domain=item["trust_domain"],
                measurement_method=item["measurement_method"],
                schema_version=item["schema_version"],
            )
            for item in documents
        )
    except (
        KeyError,
        TypeError,
        ValueError,
        binascii.Error,
        json.JSONDecodeError,
        TrustedExecutableIdentityValidationError,
    ) as exc:
        raise ValueError("trusted executable observations are invalid") from exc
    if encode_trusted_executable_identity_observations(result) != payload:
        raise ValueError("trusted executable observations are noncanonical")
    return result
