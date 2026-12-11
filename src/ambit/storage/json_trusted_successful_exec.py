"""Canonical JSONL for successful Linux exec file-identity evidence."""

from __future__ import annotations

import base64
import binascii
import json
from collections.abc import Iterable
from typing import Union

from ..schemas.trusted_successful_exec import (
    SITE_SBATCH_FILENAME,
    TRUSTED_SUCCESSFUL_EXEC_SCHEMA_E1,
    TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V01,
    TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V02,
    TrustedSuccessfulExecContext,
    TrustedSuccessfulExecObservation,
    TrustedSuccessfulExecStatus,
    TrustedSuccessfulExecTerminal,
    TrustedSuccessfulExecValidationError,
    TrustedSbatchStdout,
)


class TrustedSuccessfulExecCodecError(ValueError):
    """Raised when successful-exec JSONL is noncanonical or incomplete."""


TrustedSuccessfulExecRecord = Union[
    TrustedSuccessfulExecContext,
    TrustedSuccessfulExecObservation,
    TrustedSuccessfulExecTerminal,
    TrustedSbatchStdout,
]
_ARGV_FIELDS = {'argv', 'argv_status', 'argv_bytes_total'}
_E1_FIELDS = {'uid', 'gid', 'session_id', 'session_pid_namespace_inode', 'realtime_min_ns', 'realtime_max_ns'}
_STDOUT_FIELDS = {'producer_instance_id', 'tgid', 'exec_boot_ns', 'boot_ns', 'bytes_written', 'prefix'}


def _encoded_bytes(value: bytes) -> dict[str, str]:
    return {
        "data": base64.b64encode(value).decode("ascii"),
        "encoding": "base64",
    }


def _decoded_bytes(value: object) -> bytes:
    if (
        not isinstance(value, dict)
        or set(value) != {"data", "encoding"}
        or value.get("encoding") != "base64"
        or not isinstance(value.get("data"), str)
    ):
        raise TrustedSuccessfulExecCodecError("byte encoding is invalid")
    try:
        result = base64.b64decode(value["data"], validate=True)
    except (binascii.Error, ValueError) as exc:
        raise TrustedSuccessfulExecCodecError("byte encoding is invalid") from exc
    if base64.b64encode(result).decode("ascii") != value["data"]:
        raise TrustedSuccessfulExecCodecError("byte encoding is noncanonical")
    return result


def _record(value: TrustedSuccessfulExecRecord) -> dict[str, object]:
    if isinstance(value, TrustedSuccessfulExecContext):
        kind = "context"
        payload: dict[str, object] = {
            "boot_id": value.boot_id,
            "producer_instance_id": value.producer_instance_id,
            "run_id": value.run_id,
            "scope_match": value.scope_match,
            "source_host": value.source_host,
            "target_cgroup_id": value.target_cgroup_id,
            "target_cgroup_path": value.target_cgroup_path,
        }
    elif isinstance(value, TrustedSuccessfulExecObservation):
        kind = "observation"
        payload = {
            "boot_ns": value.boot_ns,
            "cgroup_id": value.cgroup_id,
            "ctime_ns": value.ctime_ns,
            "device_major": value.device_major,
            "device_minor": value.device_minor,
            "exec_pid": value.exec_pid,
            "file_mode": value.file_mode,
            "file_size": value.file_size,
            "filename": _encoded_bytes(value.filename),
            "filename_truncated": value.filename_truncated,
            "inode": value.inode,
            "old_pid": value.old_pid,
            "producer_instance_id": value.producer_instance_id,
            "sequence": value.sequence,
            "tgid": value.tgid,
        }
    elif isinstance(value, TrustedSuccessfulExecTerminal):
        kind = "terminal"
        payload = {
            field: (
                getattr(value, field).value
                if field == "status"
                else getattr(value, field)
            )
            for field in (
                "abi_records_rejected",
                "error_code",
                "identity_read_failures",
                "kernel_events_observed",
                "observations_written",
                "producer_instance_id",
                "ring_events_submitted",
                "ring_reservation_failures",
                "runtime_failures",
                "status",
                "userspace_events_received",
                "userspace_write_failures",
            )
        }
    elif isinstance(value, TrustedSbatchStdout):
        kind = 'sbatch_stdout'
        payload = {field: getattr(value, field) for field in _STDOUT_FIELDS}
        payload['prefix'] = _encoded_bytes(value.prefix)
    else:
        raise TrustedSuccessfulExecCodecError(
            "successful-exec record type is invalid"
        )
    if value.schema_version != TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V01:
        if isinstance(value, TrustedSuccessfulExecObservation):
            payload.update(argv=_encoded_bytes(value.argv), argv_status=value.argv_status,
                           argv_bytes_total=value.argv_bytes_total)
        elif isinstance(value, TrustedSuccessfulExecTerminal):
            payload.update(argv_read_failures=value.argv_read_failures, argv_truncations=value.argv_truncations)
    if value.schema_version == TRUSTED_SUCCESSFUL_EXEC_SCHEMA_E1:
        if isinstance(value, TrustedSuccessfulExecObservation):
            payload.update({field: getattr(value, field) for field in _E1_FIELDS})
        elif isinstance(value, TrustedSuccessfulExecTerminal):
            payload.update(stdout_captured=value.stdout_captured, stdout_dropped=value.stdout_dropped)
    return {
        "payload": payload,
        "record_kind": kind,
        "schema_version": value.schema_version,
    }


def encode_trusted_successful_exec_record(
    value: TrustedSuccessfulExecRecord,
) -> bytes:
    try:
        return (
            json.dumps(
                _record(value),
                allow_nan=False,
                ensure_ascii=False,
                separators=(",", ":"),
                sort_keys=True,
            )
            + "\n"
        ).encode()
    except (TypeError, ValueError) as exc:
        raise TrustedSuccessfulExecCodecError(
            "successful-exec record is not encodable"
        ) from exc


def _exact(value: object, fields: set[str]) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != fields:
        raise TrustedSuccessfulExecCodecError(
            "successful-exec fields are invalid"
        )
    return value


def decode_trusted_successful_exec_record(
    line: bytes,
) -> TrustedSuccessfulExecRecord:
    try:
        if not isinstance(line, bytes) or not line.endswith(b"\n"):
            raise ValueError
        outer = _exact(
            json.loads(line),
            {"payload", "record_kind", "schema_version"},
        )
        schema = outer['schema_version']
        if schema not in {TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V01, TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V02,
                          TRUSTED_SUCCESSFUL_EXEC_SCHEMA_E1}:
            raise ValueError
        kind = outer["record_kind"]
        data = outer["payload"]
        if kind == "context":
            data = _exact(data, {
                "boot_id", "producer_instance_id", "run_id", "scope_match",
                "source_host", "target_cgroup_id", "target_cgroup_path",
            })
            value: TrustedSuccessfulExecRecord = TrustedSuccessfulExecContext(
                schema_version=schema,
                run_id=data["run_id"],
                source_host=data["source_host"],
                boot_id=data["boot_id"],
                producer_instance_id=data["producer_instance_id"],
                target_cgroup_path=data["target_cgroup_path"],
                target_cgroup_id=data["target_cgroup_id"],
                scope_match=data["scope_match"],
            )
        elif kind == "observation":
            data = _exact(data, {
                "boot_ns", "cgroup_id", "ctime_ns", "device_major",
                "device_minor", "exec_pid", "file_mode", "file_size",
                "filename", "filename_truncated", "inode", "old_pid",
                "producer_instance_id", "sequence", "tgid",
            } | (_ARGV_FIELDS if schema != TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V01 else set())
              | (_E1_FIELDS if schema == TRUSTED_SUCCESSFUL_EXEC_SCHEMA_E1 else set()))
            value = TrustedSuccessfulExecObservation(
                schema_version=schema,
                argv=_decoded_bytes(data['argv']) if schema != TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V01 else None,
                argv_status=data.get('argv_status'), argv_bytes_total=data.get('argv_bytes_total'),
                producer_instance_id=data["producer_instance_id"],
                sequence=data["sequence"],
                boot_ns=data["boot_ns"],
                cgroup_id=data["cgroup_id"],
                tgid=data["tgid"],
                exec_pid=data["exec_pid"],
                old_pid=data["old_pid"],
                device_major=data["device_major"],
                device_minor=data["device_minor"],
                inode=data["inode"],
                file_size=data["file_size"],
                ctime_ns=data["ctime_ns"],
                file_mode=data["file_mode"],
                filename=_decoded_bytes(data["filename"]),
                filename_truncated=data["filename_truncated"],
                **{field: data.get(field) for field in _E1_FIELDS},
            )
        elif kind == 'sbatch_stdout' and schema == TRUSTED_SUCCESSFUL_EXEC_SCHEMA_E1:
            data = _exact(data, _STDOUT_FIELDS)
            value = TrustedSbatchStdout(**dict(data, prefix=_decoded_bytes(data['prefix'])))
        elif kind == "terminal":
            data = _exact(data, {
                "abi_records_rejected", "error_code",
                "identity_read_failures",
                "kernel_events_observed", "observations_written",
                "producer_instance_id", "ring_events_submitted",
                "ring_reservation_failures", "runtime_failures", "status",
                "userspace_events_received", "userspace_write_failures",
            } | ({'argv_read_failures', 'argv_truncations'} if schema != TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V01 else set())
              | ({'stdout_captured', 'stdout_dropped'} if schema == TRUSTED_SUCCESSFUL_EXEC_SCHEMA_E1 else set()))
            value = TrustedSuccessfulExecTerminal(
                schema_version=schema, argv_read_failures=data.get('argv_read_failures', 0),
                argv_truncations=data.get('argv_truncations', 0),
                producer_instance_id=data["producer_instance_id"],
                status=TrustedSuccessfulExecStatus(data["status"]),
                kernel_events_observed=data["kernel_events_observed"],
                ring_events_submitted=data["ring_events_submitted"],
                ring_reservation_failures=data["ring_reservation_failures"],
                identity_read_failures=data["identity_read_failures"],
                userspace_events_received=data["userspace_events_received"],
                observations_written=data["observations_written"],
                abi_records_rejected=data["abi_records_rejected"],
                userspace_write_failures=data["userspace_write_failures"],
                runtime_failures=data["runtime_failures"],
                error_code=data["error_code"],
                stdout_captured=data.get('stdout_captured', 0), stdout_dropped=data.get('stdout_dropped', 0),
            )
        else:
            raise ValueError
    except (
        AttributeError,
        KeyError,
        TypeError,
        ValueError,
        TrustedSuccessfulExecValidationError,
    ) as exc:
        raise TrustedSuccessfulExecCodecError(
            "successful-exec record is invalid"
        ) from exc
    if encode_trusted_successful_exec_record(value) != line:
        raise TrustedSuccessfulExecCodecError(
            "successful-exec record is noncanonical"
        )
    return value


def encode_trusted_successful_exec_stream(
    records: Iterable[TrustedSuccessfulExecRecord],
) -> bytes:
    return b"".join(encode_trusted_successful_exec_record(item) for item in records)


def decode_successful_exec_with_stdout(
    payload: bytes,
) -> tuple[TrustedSuccessfulExecRecord, ...]:
    if not isinstance(payload, bytes) or not payload:
        raise TrustedSuccessfulExecCodecError("successful-exec stream is empty")
    records = tuple(
        decode_trusted_successful_exec_record(line)
        for line in payload.splitlines(keepends=True)
    )
    if (
        len(records) < 2
        or not isinstance(records[0], TrustedSuccessfulExecContext)
        or not isinstance(records[-1], TrustedSuccessfulExecTerminal)
        or any(
            not isinstance(item, (TrustedSuccessfulExecObservation, TrustedSbatchStdout))
            for item in records[1:-1]
        )
    ):
        raise TrustedSuccessfulExecCodecError(
            "successful-exec stream ordering is invalid"
        )
    context = records[0]
    terminal = records[-1]
    assert isinstance(context, TrustedSuccessfulExecContext)
    assert isinstance(terminal, TrustedSuccessfulExecTerminal)
    observations = [item for item in records[1:-1] if isinstance(item, TrustedSuccessfulExecObservation)]
    stdout = [item for item in records[1:-1] if isinstance(item, TrustedSbatchStdout)]
    keys = [(item.tgid, item.exec_boot_ns) for item in stdout]
    exec_keys = {(item.tgid, item.boot_ns) for item in observations
                 if item.filename == SITE_SBATCH_FILENAME and not item.filename_truncated}
    sequences = tuple(item.sequence for item in observations)
    # Sequence follows ring consumption order. A slot can be reserved before
    # the timestamp is sampled, so timestamps can invert across CPUs.
    if (
        any(item.schema_version != context.schema_version for item in records)
        or terminal.argv_read_failures != sum(item.argv_status == 'unavailable' for item in observations)
        or terminal.argv_truncations != sum(item.argv_status == 'truncated' for item in observations)
        or terminal.producer_instance_id != context.producer_instance_id
        or terminal.observations_written != len(observations)
        or terminal.stdout_captured != len(stdout)
        or len(set(keys)) != len(keys) or not set(keys) <= exec_keys
        or any(
            item.producer_instance_id != context.producer_instance_id
            for item in records[1:-1]
        )
        or sequences != tuple(range(1, len(observations) + 1))
    ):
        raise TrustedSuccessfulExecCodecError(
            "successful-exec stream accounting disagrees"
        )
    return records


def decode_trusted_successful_exec_stream(payload: bytes) -> tuple[TrustedSuccessfulExecRecord, ...]:
    """Verify the complete stream and project it onto the existing exec interface."""
    return tuple(item for item in decode_successful_exec_with_stdout(payload) if not isinstance(item, TrustedSbatchStdout))
