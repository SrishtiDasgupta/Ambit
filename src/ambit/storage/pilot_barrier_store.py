"""Atomic one-time filesystem publication for pilot coordination records."""

from __future__ import annotations

import os
import stat
import uuid
from pathlib import Path

from ..schemas.pilot_barrier import (
    BarrierRecordType,
    PilotBarrierRecord,
)
from .json_pilot_barrier import (
    PilotBarrierDecodeError,
    decode_pilot_barrier_record,
    encode_pilot_barrier_record,
)


PILOT_BARRIER_FILENAMES_V01 = {
    BarrierRecordType.JOB_READY: "job-ready.json",
    BarrierRecordType.JOB_RELEASE: "job-release.json",
    BarrierRecordType.STEP_READY: "step-ready.json",
    BarrierRecordType.WORKLOAD_RELEASE: "workload-release.json",
}
_MAX_RECORD_BYTES = 65_536


class PilotBarrierStoreError(RuntimeError):
    """Raised when coordination evidence cannot be safely stored or read."""


class PilotBarrierAlreadyExistsError(PilotBarrierStoreError):
    """Raised when one-time publication would reuse a final record name."""


class PilotBarrierRecordMismatchError(PilotBarrierStoreError):
    """Raised when a record does not match the expected run and phase."""


def _directory(path: Path) -> Path:
    root = Path(path)
    try:
        metadata = root.lstat()
    except FileNotFoundError as exc:
        raise PilotBarrierStoreError(
            f"coordination directory does not exist: {root}"
        ) from exc
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
        raise PilotBarrierStoreError(
            f"coordination root must be a real directory: {root}"
        )
    return root


def _lexists(path: Path) -> bool:
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    return True


def _fsync_directory(path: Path) -> None:
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    descriptor = os.open(path, flags)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def publish_pilot_barrier_record(
    coordination_root: Path,
    record: PilotBarrierRecord,
) -> Path:
    if not isinstance(record, PilotBarrierRecord):
        raise TypeError("record must be a PilotBarrierRecord")
    root = _directory(coordination_root)
    filename = PILOT_BARRIER_FILENAMES_V01[record.record_type]
    final = root / filename
    if _lexists(final):
        raise PilotBarrierAlreadyExistsError(
            f"barrier record already exists: {final}"
        )

    stem = filename.removesuffix(".json")
    temporary = root / f".{stem}.{uuid.uuid4().hex}.partial"
    payload = encode_pilot_barrier_record(record)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    flags |= getattr(os, "O_NOFOLLOW", 0)

    try:
        descriptor = os.open(temporary, flags, 0o600)
    except OSError as exc:
        raise PilotBarrierStoreError(
            f"cannot create partial barrier record: {temporary}"
        ) from exc

    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException as exc:
        raise PilotBarrierStoreError(
            f"cannot write partial barrier record: {temporary}"
        ) from exc

    try:
        os.link(temporary, final)
    except FileExistsError as exc:
        raise PilotBarrierAlreadyExistsError(
            f"barrier record won publication race: {final}; partial retained"
        ) from exc
    except OSError as exc:
        raise PilotBarrierStoreError(
            f"cannot publish barrier record: {final}; partial retained"
        ) from exc

    try:
        temporary.unlink()
        _fsync_directory(root)
    except OSError as exc:
        raise PilotBarrierStoreError(
            f"barrier record published but directory sync failed: {final}"
        ) from exc
    return final


def read_pilot_barrier_record(
    coordination_root: Path,
    *,
    expected_type: BarrierRecordType,
    expected_run_id: str,
    expected_nonce: str,
) -> PilotBarrierRecord:
    if not isinstance(expected_type, BarrierRecordType):
        raise TypeError("expected_type must be a BarrierRecordType")
    root = _directory(coordination_root)
    source = root / PILOT_BARRIER_FILENAMES_V01[expected_type]
    try:
        before = source.lstat()
    except FileNotFoundError as exc:
        raise PilotBarrierStoreError(f"barrier record does not exist: {source}") from exc
    if stat.S_ISLNK(before.st_mode) or not stat.S_ISREG(before.st_mode):
        raise PilotBarrierStoreError(
            f"barrier record must be a regular non-symlink file: {source}"
        )
    if stat.S_IMODE(before.st_mode) != 0o600:
        raise PilotBarrierStoreError(f"barrier record mode must be 0600: {source}")
    if before.st_size <= 0 or before.st_size > _MAX_RECORD_BYTES:
        raise PilotBarrierStoreError(f"barrier record size is invalid: {source}")

    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(source, flags)
    except OSError as exc:
        raise PilotBarrierStoreError(f"cannot open barrier record: {source}") from exc
    try:
        opened = os.fstat(descriptor)
        if (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino):
            raise PilotBarrierStoreError(
                f"barrier record changed while opening: {source}"
            )
        with os.fdopen(descriptor, "rb") as handle:
            payload = handle.read(_MAX_RECORD_BYTES + 1)
            after = os.fstat(handle.fileno())
    except OSError as exc:
        raise PilotBarrierStoreError(f"cannot read barrier record: {source}") from exc

    if (
        (after.st_dev, after.st_ino, after.st_size)
        != (before.st_dev, before.st_ino, before.st_size)
        or len(payload) != before.st_size
    ):
        raise PilotBarrierStoreError(f"barrier record changed while reading: {source}")
    try:
        record = decode_pilot_barrier_record(payload)
    except PilotBarrierDecodeError as exc:
        raise PilotBarrierStoreError(
            f"barrier record is not canonical: {source}"
        ) from exc

    if (
        record.record_type is not expected_type
        or record.run_id != expected_run_id
        or record.nonce != expected_nonce
    ):
        raise PilotBarrierRecordMismatchError(
            f"barrier record does not match the expected run and phase: {source}"
        )
    return record
