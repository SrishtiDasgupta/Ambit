"""Immutable materialization and verification of a pilot batch artifact."""

from __future__ import annotations

import hashlib
import json
import os
import stat
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Union

from ..pilot_batch_artifact import PilotBatchArtifact
from ..pilot_batch_artifact_v02 import PilotBatchArtifactV02


PILOT_BATCH_MANIFEST_SCHEMA_V01 = "ambit.pilot-batch-manifest/v0.1"
PILOT_BATCH_MANIFEST_SCHEMA_V02 = "ambit.pilot-batch-manifest/v0.2"
_SCRIPT_NAME = "pilot.sbatch"
_PLAN_NAME = "pilot-batch-plan.json"
_MANIFEST_NAME = "pilot-batch-manifest.json"
_MAX_FILE_BYTES = 1_048_576


class PilotBatchArtifactStoreError(RuntimeError):
    """Raised when a pilot batch artifact cannot be stored or verified safely."""


class PilotBatchArtifactAlreadyExistsError(PilotBatchArtifactStoreError):
    """Raised when immutable publication would replace an existing file."""


@dataclass(frozen=True)
class PilotBatchArtifactFiles:
    script: Path
    plan: Path
    manifest: Path


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


PilotBatchArtifactValue = Union[PilotBatchArtifact, PilotBatchArtifactV02]


def _paths(artifact: PilotBatchArtifactValue) -> PilotBatchArtifactFiles:
    if not isinstance(artifact, (PilotBatchArtifact, PilotBatchArtifactV02)):
        raise TypeError("artifact must be a versioned pilot batch artifact")
    if len(artifact.sbatch_argv) != 3:
        raise PilotBatchArtifactStoreError("artifact has an invalid sbatch command")
    script = Path(artifact.sbatch_argv[-1])
    if not script.is_absolute() or script.name != _SCRIPT_NAME:
        raise PilotBatchArtifactStoreError(
            "artifact batch script must be an absolute pilot.sbatch path"
        )
    return PilotBatchArtifactFiles(
        script=script,
        plan=script.parent / _PLAN_NAME,
        manifest=script.parent / _MANIFEST_NAME,
    )


def _directory(path: Path) -> None:
    try:
        metadata = path.lstat()
    except FileNotFoundError as exc:
        raise PilotBatchArtifactStoreError(
            f"artifact directory does not exist: {path}"
        ) from exc
    if (
        stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or stat.S_IMODE(metadata.st_mode) != 0o700
        or metadata.st_uid != os.geteuid()
    ):
        raise PilotBatchArtifactStoreError(
            f"artifact directory must be real, owner-controlled, and mode 0700: {path}"
        )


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


def _publish(path: Path, payload: bytes) -> None:
    partial = path.parent / f".{path.name}.{uuid.uuid4().hex}.partial"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(partial, flags, 0o400)
    except OSError as exc:
        raise PilotBatchArtifactStoreError(
            f"cannot create artifact partial: {partial}"
        ) from exc
    try:
        os.fchmod(descriptor, 0o400)
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException as exc:
        raise PilotBatchArtifactStoreError(
            f"cannot write artifact partial: {partial}; partial retained"
        ) from exc
    try:
        os.link(partial, path)
    except FileExistsError as exc:
        raise PilotBatchArtifactAlreadyExistsError(
            f"artifact file won publication race: {path}; partial retained"
        ) from exc
    except OSError as exc:
        raise PilotBatchArtifactStoreError(
            f"cannot publish artifact file: {path}; partial retained"
        ) from exc
    try:
        partial.unlink()
        _sync_directory(path.parent)
    except OSError as exc:
        raise PilotBatchArtifactStoreError(
            f"artifact published but directory sync failed: {path}"
        ) from exc


def _read(path: Path) -> bytes:
    try:
        before = path.lstat()
    except FileNotFoundError as exc:
        raise PilotBatchArtifactStoreError(f"artifact file is missing: {path}") from exc
    if (
        stat.S_ISLNK(before.st_mode)
        or not stat.S_ISREG(before.st_mode)
        or stat.S_IMODE(before.st_mode) != 0o400
        or before.st_uid != os.geteuid()
        or before.st_size <= 0
        or before.st_size > _MAX_FILE_BYTES
    ):
        raise PilotBatchArtifactStoreError(f"unsafe artifact file: {path}")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
        opened = os.fstat(descriptor)
        if (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino):
            raise PilotBatchArtifactStoreError(
                f"artifact file changed while opening: {path}"
            )
        with os.fdopen(descriptor, "rb") as handle:
            payload = handle.read(_MAX_FILE_BYTES + 1)
            after = os.fstat(handle.fileno())
    except PilotBatchArtifactStoreError:
        raise
    except OSError as exc:
        raise PilotBatchArtifactStoreError(f"cannot read artifact file: {path}") from exc
    if (
        (after.st_dev, after.st_ino, after.st_size)
        != (before.st_dev, before.st_ino, before.st_size)
        or len(payload) != before.st_size
    ):
        raise PilotBatchArtifactStoreError(
            f"artifact file changed while reading: {path}"
        )
    return payload


def _manifest(artifact: PilotBatchArtifactValue) -> bytes:
    return _canonical(
        {
            "files": [
                {
                    "name": _SCRIPT_NAME,
                    "sha256": artifact.script_sha256,
                    "size_bytes": len(artifact.script_bytes),
                },
                {
                    "name": _PLAN_NAME,
                    "sha256": artifact.plan_sha256,
                    "size_bytes": len(artifact.plan_bytes),
                },
            ],
            "plan_sha256": artifact.plan_sha256,
            "schema_version": (
                PILOT_BATCH_MANIFEST_SCHEMA_V02
                if isinstance(artifact, PilotBatchArtifactV02)
                else PILOT_BATCH_MANIFEST_SCHEMA_V01
            ),
            "script_sha256": artifact.script_sha256,
        }
    )


def materialize_pilot_batch_artifact(
    artifact: PilotBatchArtifactValue,
) -> PilotBatchArtifactFiles:
    files = _paths(artifact)
    _directory(files.script.parent)
    for path in (files.script, files.plan, files.manifest):
        if _exists(path):
            raise PilotBatchArtifactAlreadyExistsError(
                f"artifact file already exists: {path}"
            )
    _publish(files.script, artifact.script_bytes)
    _publish(files.plan, artifact.plan_bytes)
    _publish(files.manifest, _manifest(artifact))
    return verify_materialized_pilot_batch_artifact(artifact)


def verify_materialized_pilot_batch_artifact(
    artifact: PilotBatchArtifactValue,
) -> PilotBatchArtifactFiles:
    files = _paths(artifact)
    _directory(files.script.parent)
    if not _exists(files.manifest):
        raise PilotBatchArtifactStoreError("artifact commit manifest is missing")
    script = _read(files.script)
    plan = _read(files.plan)
    manifest = _read(files.manifest)
    if (
        script != artifact.script_bytes
        or hashlib.sha256(script).hexdigest() != artifact.script_sha256
    ):
        raise PilotBatchArtifactStoreError("materialized batch script does not match")
    if (
        plan != artifact.plan_bytes
        or hashlib.sha256(plan).hexdigest() != artifact.plan_sha256
    ):
        raise PilotBatchArtifactStoreError("materialized batch plan does not match")
    expected_manifest = _manifest(artifact)
    if manifest != expected_manifest:
        raise PilotBatchArtifactStoreError("artifact commit manifest is not canonical")
    return files
