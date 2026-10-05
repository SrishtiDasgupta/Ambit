"""Immutable per-transition storage for pilot harness journals."""

from __future__ import annotations

import os
import re
import stat
import uuid
from pathlib import Path

from ..pilot_harness_journal import (
    PilotHarnessJournalError,
    validate_pilot_harness_journal,
)
from ..schemas.pilot_harness import PilotHarnessTransition
from .json_pilot_harness import (
    PilotHarnessTransitionDecodeError,
    decode_pilot_harness_transition,
    encode_pilot_harness_transition,
)


_FINAL_RE = re.compile(r"^(?P<sequence>[0-9]{6})-(?P<phase>[a-z-]+)\.json$")
_MAX_TRANSITION_BYTES = 65_536


class PilotHarnessJournalStoreError(RuntimeError):
    """Raised when a harness journal cannot be safely stored or loaded."""


class PilotHarnessJournalAlreadyExistsError(PilotHarnessJournalStoreError):
    """Raised when immutable publication would replace a transition."""


def _root(path: Path) -> Path:
    root = Path(path)
    try:
        metadata = root.lstat()
    except FileNotFoundError as exc:
        raise PilotHarnessJournalStoreError(
            f"journal directory does not exist: {root}"
        ) from exc
    if (
        stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or stat.S_IMODE(metadata.st_mode) != 0o700
        or metadata.st_uid != os.geteuid()
    ):
        raise PilotHarnessJournalStoreError(
            f"journal directory must be real, owner-controlled, and mode 0700: {root}"
        )
    return root


def _filename(record: PilotHarnessTransition) -> str:
    if record.sequence_number > 999_999:
        raise PilotHarnessJournalStoreError("journal sequence exceeds filename range")
    return f"{record.sequence_number:06d}-{record.phase.value}.json"


def _exists(path: Path) -> bool:
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    return True


def _sync_directory(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _read_transition(path: Path) -> PilotHarnessTransition:
    try:
        before = path.lstat()
    except FileNotFoundError as exc:
        raise PilotHarnessJournalStoreError(
            f"journal transition disappeared: {path}"
        ) from exc
    if (
        stat.S_ISLNK(before.st_mode)
        or not stat.S_ISREG(before.st_mode)
        or stat.S_IMODE(before.st_mode) != 0o600
        or before.st_uid != os.geteuid()
        or before.st_size <= 0
        or before.st_size > _MAX_TRANSITION_BYTES
    ):
        raise PilotHarnessJournalStoreError(f"unsafe journal transition: {path}")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise PilotHarnessJournalStoreError(
            f"cannot open journal transition: {path}"
        ) from exc
    try:
        opened = os.fstat(descriptor)
        if (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino):
            raise PilotHarnessJournalStoreError(
                f"journal transition changed while opening: {path}"
            )
        with os.fdopen(descriptor, "rb") as handle:
            payload = handle.read(_MAX_TRANSITION_BYTES + 1)
            after = os.fstat(handle.fileno())
    except OSError as exc:
        raise PilotHarnessJournalStoreError(
            f"cannot read journal transition: {path}"
        ) from exc
    if (
        (after.st_dev, after.st_ino, after.st_size)
        != (before.st_dev, before.st_ino, before.st_size)
        or len(payload) != before.st_size
    ):
        raise PilotHarnessJournalStoreError(
            f"journal transition changed while reading: {path}"
        )
    try:
        return decode_pilot_harness_transition(payload)
    except PilotHarnessTransitionDecodeError as exc:
        raise PilotHarnessJournalStoreError(
            f"journal transition is not canonical: {path}"
        ) from exc


def read_pilot_harness_journal(root_path: Path) -> tuple[PilotHarnessTransition, ...]:
    root = _root(root_path)
    finals: list[tuple[int, str, Path]] = []
    for path in root.iterdir():
        if path.name.startswith(".") and path.name.endswith(".partial"):
            continue
        matched = _FINAL_RE.fullmatch(path.name)
        if matched is None:
            raise PilotHarnessJournalStoreError(
                f"unknown journal directory entry: {path}"
            )
        finals.append((int(matched.group("sequence")), matched.group("phase"), path))
    finals.sort(key=lambda item: item[0])
    records: list[PilotHarnessTransition] = []
    for expected_sequence, (sequence, phase, path) in enumerate(finals, start=1):
        if sequence != expected_sequence:
            raise PilotHarnessJournalStoreError("journal filenames contain a sequence gap")
        record = _read_transition(path)
        if record.sequence_number != sequence or record.phase.value != phase:
            raise PilotHarnessJournalStoreError(
                f"journal filename does not match transition: {path}"
            )
        records.append(record)
    if records:
        try:
            validate_pilot_harness_journal(records)
        except PilotHarnessJournalError as exc:
            raise PilotHarnessJournalStoreError("journal state validation failed") from exc
    return tuple(records)


def append_pilot_harness_transition(
    root_path: Path,
    record: PilotHarnessTransition,
) -> Path:
    if not isinstance(record, PilotHarnessTransition):
        raise TypeError("record must be a PilotHarnessTransition")
    root = _root(root_path)
    final = root / _filename(record)
    if _exists(final):
        raise PilotHarnessJournalAlreadyExistsError(
            f"journal transition already exists: {final}"
        )
    existing = read_pilot_harness_journal(root)
    try:
        validate_pilot_harness_journal((*existing, record))
    except PilotHarnessJournalError as exc:
        raise PilotHarnessJournalStoreError(
            "transition cannot be appended to the current journal"
        ) from exc

    stem = final.name.removesuffix(".json")
    partial = root / f".{stem}.{uuid.uuid4().hex}.partial"
    payload = encode_pilot_harness_transition(record)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(partial, flags, 0o600)
    except OSError as exc:
        raise PilotHarnessJournalStoreError(
            f"cannot create journal partial: {partial}"
        ) from exc
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException as exc:
        raise PilotHarnessJournalStoreError(
            f"cannot write journal partial: {partial}"
        ) from exc
    try:
        os.link(partial, final)
    except FileExistsError as exc:
        raise PilotHarnessJournalAlreadyExistsError(
            f"journal transition won publication race: {final}; partial retained"
        ) from exc
    except OSError as exc:
        raise PilotHarnessJournalStoreError(
            f"cannot publish journal transition: {final}; partial retained"
        ) from exc
    try:
        partial.unlink()
        _sync_directory(root)
    except OSError as exc:
        raise PilotHarnessJournalStoreError(
            f"transition published but journal sync failed: {final}"
        ) from exc
    return final
