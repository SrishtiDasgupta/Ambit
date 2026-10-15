"""Canonical write-once JSON for production channel precondition receipts."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from datetime import datetime, timezone
from pathlib import Path

from ..schemas.production_channel_precondition import (
    PRODUCTION_CHANNEL_PRECONDITION_SCHEMA_V01,
    ProductionChannelPreconditionArtifact,
    ProductionChannelPreconditionKind,
    ProductionChannelPreconditionReceipt,
    ProductionChannelPreconditionValidationError,
)
from ..schemas.sensor_bundle import SensorChannel


class ProductionChannelPreconditionDecodeError(ValueError):
    """Raised when a precondition receipt is invalid or noncanonical."""


class ProductionChannelPreconditionAlreadyExistsError(FileExistsError):
    """Raised when publication would replace a precondition receipt."""


_FIELDS = {
    "schema_version",
    "run_id",
    "created_at_utc",
    "channel",
    "kind",
    "subject_sha256",
    "compatibility_epoch_id",
    "compatibility_manifest_sha256",
    "channel_implementation_sha256",
    "channel_configuration_sha256",
    "qualification_evidence_sha256",
    "verifier_implementation_sha256",
    "artifacts",
}
_ARTIFACT_FIELDS = {"artifact_id", "relative_path", "size_bytes", "sha256"}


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


def _time(value: datetime) -> str:
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _parse_time(value: object) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ValueError("time")
    result = datetime.fromisoformat(value[:-1] + "+00:00")
    if result.tzinfo is None or result.utcoffset() != timezone.utc.utcoffset(result):
        raise ValueError("time")
    return result


def encode_production_channel_precondition_receipt(
    value: ProductionChannelPreconditionReceipt,
) -> bytes:
    if not isinstance(value, ProductionChannelPreconditionReceipt):
        raise TypeError("value must be a ProductionChannelPreconditionReceipt")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "run_id": value.run_id,
            "created_at_utc": _time(value.created_at_utc),
            "channel": value.channel.value,
            "kind": value.kind.value,
            "subject_sha256": value.subject_sha256,
            "compatibility_epoch_id": value.compatibility_epoch_id,
            "compatibility_manifest_sha256": (
                value.compatibility_manifest_sha256
            ),
            "channel_implementation_sha256": (
                value.channel_implementation_sha256
            ),
            "channel_configuration_sha256": (
                value.channel_configuration_sha256
            ),
            "qualification_evidence_sha256": (
                value.qualification_evidence_sha256
            ),
            "verifier_implementation_sha256": (
                value.verifier_implementation_sha256
            ),
            "artifacts": [
                {
                    "artifact_id": item.artifact_id,
                    "relative_path": item.relative_path,
                    "size_bytes": item.size_bytes,
                    "sha256": item.sha256,
                }
                for item in value.artifacts
            ],
        }
    )


def production_channel_precondition_receipt_sha256(
    value: ProductionChannelPreconditionReceipt,
) -> str:
    return hashlib.sha256(
        encode_production_channel_precondition_receipt(value)
    ).hexdigest()


def decode_production_channel_precondition_receipt(
    payload: bytes,
) -> ProductionChannelPreconditionReceipt:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        document = json.loads(payload)
        if not isinstance(document, dict) or set(document) != _FIELDS:
            raise ValueError("fields")
        if (
            document["schema_version"]
            != PRODUCTION_CHANNEL_PRECONDITION_SCHEMA_V01
            or not isinstance(document["artifacts"], list)
        ):
            raise ValueError("schema")
        artifacts = []
        for raw in document["artifacts"]:
            if not isinstance(raw, dict) or set(raw) != _ARTIFACT_FIELDS:
                raise ValueError("artifact")
            artifacts.append(
                ProductionChannelPreconditionArtifact(
                    artifact_id=raw["artifact_id"],
                    relative_path=raw["relative_path"],
                    size_bytes=raw["size_bytes"],
                    sha256=raw["sha256"],
                )
            )
        result = ProductionChannelPreconditionReceipt(
            run_id=document["run_id"],
            created_at_utc=_parse_time(document["created_at_utc"]),
            channel=SensorChannel(document["channel"]),
            kind=ProductionChannelPreconditionKind(document["kind"]),
            subject_sha256=document["subject_sha256"],
            compatibility_epoch_id=document["compatibility_epoch_id"],
            compatibility_manifest_sha256=document[
                "compatibility_manifest_sha256"
            ],
            channel_implementation_sha256=document[
                "channel_implementation_sha256"
            ],
            channel_configuration_sha256=document[
                "channel_configuration_sha256"
            ],
            qualification_evidence_sha256=document[
                "qualification_evidence_sha256"
            ],
            verifier_implementation_sha256=document[
                "verifier_implementation_sha256"
            ],
            artifacts=tuple(artifacts),
            schema_version=document["schema_version"],
        )
    except (
        KeyError,
        TypeError,
        ValueError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        ProductionChannelPreconditionValidationError,
    ) as exc:
        raise ProductionChannelPreconditionDecodeError(
            "production channel precondition receipt is invalid"
        ) from exc
    if encode_production_channel_precondition_receipt(result) != payload:
        raise ProductionChannelPreconditionDecodeError(
            "production channel precondition receipt is noncanonical"
        )
    return result


def write_production_channel_precondition_receipt(
    path: Path,
    value: ProductionChannelPreconditionReceipt,
) -> None:
    destination = Path(path)
    if destination.exists() or destination.is_symlink():
        raise ProductionChannelPreconditionAlreadyExistsError(destination)
    if destination.parent.is_symlink() or not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    descriptor = os.open(
        destination,
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0),
        0o600,
    )
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(encode_production_channel_precondition_receipt(value))
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        destination.unlink(missing_ok=True)
        raise
    finally:
        os.close(descriptor)


def read_production_channel_precondition_receipt(
    path: Path,
) -> ProductionChannelPreconditionReceipt:
    source = Path(path)
    try:
        before = source.lstat()
        if stat.S_ISLNK(before.st_mode) or not stat.S_ISREG(before.st_mode):
            raise OSError("unsafe")
        descriptor = os.open(
            source,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        try:
            payload = b"".join(iter(lambda: os.read(descriptor, 65536), b""))
            after = os.fstat(descriptor)
        finally:
            os.close(descriptor)
    except OSError as exc:
        raise ProductionChannelPreconditionDecodeError(
            "cannot read production channel precondition receipt"
        ) from exc
    if (
        (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
        != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
        or len(payload) != before.st_size
    ):
        raise ProductionChannelPreconditionDecodeError(
            "production channel precondition receipt changed while read"
        )
    return decode_production_channel_precondition_receipt(payload)
