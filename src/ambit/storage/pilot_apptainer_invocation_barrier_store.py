"""Canonical codec and atomic store for Apptainer invocation rendezvous."""

from __future__ import annotations

import json
import os
import stat
import uuid
from pathlib import Path
from typing import Mapping

from ..schemas.pilot_apptainer_invocation_barrier import (
    ApptainerInvocationBarrierRecord,
    ApptainerInvocationBarrierRecordType,
    PilotApptainerInvocationBarrierError,
)


FILENAMES_V01 = {
    ApptainerInvocationBarrierRecordType.READY: "invocation-ready.json",
    ApptainerInvocationBarrierRecordType.RELEASE: "invocation-release.json",
}
_MAX_BYTES = 65_536


class PilotApptainerInvocationBarrierStoreError(RuntimeError):
    """Raised when rendezvous bytes cannot be trusted or stored safely."""


def _data(value: ApptainerInvocationBarrierRecord) -> dict[str, object]:
    result: dict[str, object] = {
        "command_argv_sha256": value.command_argv_sha256,
        "invocation_ordinal": value.invocation_ordinal,
        "nonce": value.nonce,
        "record_type": value.record_type.value,
        "run_id": value.run_id,
        "schema_version": value.schema_version,
        "sif_sha256": value.sif_sha256,
    }
    if value.invocation_identity is not None:
        result["invocation_identity"] = value.invocation_identity
    return result


def encode_apptainer_invocation_barrier(
    value: ApptainerInvocationBarrierRecord,
) -> bytes:
    if not isinstance(value, ApptainerInvocationBarrierRecord):
        raise TypeError("value must be an ApptainerInvocationBarrierRecord")
    return (
        json.dumps(
            _data(value), allow_nan=False, ensure_ascii=False,
            separators=(",", ":"), sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def decode_apptainer_invocation_barrier(
    payload: bytes,
) -> ApptainerInvocationBarrierRecord:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        data = json.loads(payload.decode("utf-8"))
        if not isinstance(data, Mapping):
            raise ValueError("record")
        record_type = ApptainerInvocationBarrierRecordType(data["record_type"])
        required = {
            "command_argv_sha256", "invocation_ordinal", "nonce", "record_type",
            "run_id", "schema_version", "sif_sha256",
        }
        if record_type is ApptainerInvocationBarrierRecordType.RELEASE:
            required.add("invocation_identity")
        if set(data) != required:
            raise ValueError("fields")
        value = ApptainerInvocationBarrierRecord(
            record_type=record_type,
            run_id=data["run_id"],
            nonce=data["nonce"],
            invocation_ordinal=data["invocation_ordinal"],
            sif_sha256=data["sif_sha256"],
            command_argv_sha256=data["command_argv_sha256"],
            invocation_identity=data.get("invocation_identity"),
            schema_version=data["schema_version"],
        )
    except (
        UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, ValueError,
        PilotApptainerInvocationBarrierError,
    ) as exc:
        raise PilotApptainerInvocationBarrierStoreError(
            "invocation barrier is invalid"
        ) from exc
    if encode_apptainer_invocation_barrier(value) != payload:
        raise PilotApptainerInvocationBarrierStoreError(
            "invocation barrier is not canonical"
        )
    return value


def _directory(path: Path) -> Path:
    root = Path(path)
    try:
        metadata = root.lstat()
    except FileNotFoundError as exc:
        raise PilotApptainerInvocationBarrierStoreError(
            "coordination root does not exist"
        ) from exc
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
        raise PilotApptainerInvocationBarrierStoreError(
            "coordination root is unsafe"
        )
    return root


def publish_apptainer_invocation_barrier(
    coordination_root: Path,
    record: ApptainerInvocationBarrierRecord,
) -> Path:
    if not isinstance(record, ApptainerInvocationBarrierRecord):
        raise TypeError("record must be an ApptainerInvocationBarrierRecord")
    root = _directory(coordination_root)
    final = root / FILENAMES_V01[record.record_type]
    try:
        final.lstat()
    except FileNotFoundError:
        pass
    else:
        raise PilotApptainerInvocationBarrierStoreError(
            "invocation barrier already exists"
        )
    temporary = root / f".{final.stem}.{uuid.uuid4().hex}.partial"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(temporary, flags, 0o600)
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(encode_apptainer_invocation_barrier(record))
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, final)
        temporary.unlink()
        directory = os.open(root, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    except OSError as exc:
        raise PilotApptainerInvocationBarrierStoreError(
            "cannot publish invocation barrier"
        ) from exc
    return final


def read_apptainer_invocation_barrier(
    coordination_root: Path,
    *,
    expected_type: ApptainerInvocationBarrierRecordType,
    expected_run_id: str,
    expected_nonce: str,
    expected_invocation_ordinal: int,
) -> ApptainerInvocationBarrierRecord:
    if not isinstance(expected_type, ApptainerInvocationBarrierRecordType):
        raise TypeError("expected_type is invalid")
    root = _directory(coordination_root)
    source = root / FILENAMES_V01[expected_type]
    try:
        before = source.lstat()
        if (
            stat.S_ISLNK(before.st_mode)
            or not stat.S_ISREG(before.st_mode)
            or stat.S_IMODE(before.st_mode) != 0o600
            or before.st_size < 1
            or before.st_size > _MAX_BYTES
        ):
            raise PilotApptainerInvocationBarrierStoreError(
                "invocation barrier metadata is unsafe"
            )
        descriptor = os.open(source, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(descriptor, "rb") as stream:
            opened = os.fstat(stream.fileno())
            payload = stream.read(_MAX_BYTES + 1)
            after = os.fstat(stream.fileno())
    except OSError as exc:
        raise PilotApptainerInvocationBarrierStoreError(
            "cannot read invocation barrier"
        ) from exc
    identity = (before.st_dev, before.st_ino, before.st_size)
    if (
        identity != (opened.st_dev, opened.st_ino, opened.st_size)
        or identity != (after.st_dev, after.st_ino, after.st_size)
        or len(payload) != before.st_size
    ):
        raise PilotApptainerInvocationBarrierStoreError(
            "invocation barrier changed while reading"
        )
    value = decode_apptainer_invocation_barrier(payload)
    if (
        value.record_type is not expected_type
        or value.run_id != expected_run_id
        or value.nonce != expected_nonce
        or value.invocation_ordinal != expected_invocation_ordinal
    ):
        raise PilotApptainerInvocationBarrierStoreError(
            "invocation barrier does not match expected identity"
        )
    return value
