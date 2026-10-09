"""Canonical write-once JSON for independent evidence verification reports."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from ..schemas.evidence_verification import (
    EvidenceVerificationReport,
    EvidenceVerificationValidationError,
    VerificationDisposition,
    VerifiedFile,
)


class EvidenceVerificationAlreadyExistsError(FileExistsError):
    """Raised when a report destination already exists."""


class EvidenceVerificationDecodeError(ValueError):
    """Raised when report JSON is unsafe, invalid, or noncanonical."""


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def _time(value: datetime) -> str:
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _parse_time(value: object) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ValueError("timestamp")
    parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise ValueError("timestamp")
    return parsed


def _exact(value: object, fields: set[str]) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError("fields")
    return value


def _file_value(value: VerifiedFile) -> dict[str, object]:
    return {
        "logical_id": value.logical_id,
        "relative_path": value.relative_path,
        "size_bytes": value.size_bytes,
        "sha256": value.sha256,
    }


def _parse_files(value: object) -> tuple[VerifiedFile, ...]:
    if not isinstance(value, list):
        raise ValueError("files")
    return tuple(
        VerifiedFile(
            logical_id=item["logical_id"],
            relative_path=item["relative_path"],
            size_bytes=item["size_bytes"],
            sha256=item["sha256"],
        )
        for raw in value
        for item in [
            _exact(raw, {"logical_id", "relative_path", "size_bytes", "sha256"})
        ]
    )


def encode_evidence_verification_report(
    value: EvidenceVerificationReport,
) -> bytes:
    if not isinstance(value, EvidenceVerificationReport):
        raise TypeError("value must be EvidenceVerificationReport")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "verification_id": value.verification_id,
            "run_id": value.run_id,
            "verified_at_utc": _time(value.verified_at_utc),
            "disposition": value.disposition.value,
            "failure_codes": list(value.failure_codes),
            "compatibility_epoch_id": value.compatibility_epoch_id,
            "control_artifacts": [
                _file_value(item) for item in value.control_artifacts
            ],
            "verified_inputs": [_file_value(item) for item in value.verified_inputs],
            "verified_evidence": [
                _file_value(item) for item in value.verified_evidence
            ],
        }
    )


def decode_evidence_verification_report(
    payload: bytes,
) -> EvidenceVerificationReport:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        data = _exact(
            json.loads(payload),
            {
                "schema_version",
                "verification_id",
                "run_id",
                "verified_at_utc",
                "disposition",
                "failure_codes",
                "compatibility_epoch_id",
                "control_artifacts",
                "verified_inputs",
                "verified_evidence",
            },
        )
        failures = data["failure_codes"]
        if not isinstance(failures, list):
            raise ValueError("failure_codes")
        result = EvidenceVerificationReport(
            schema_version=data["schema_version"],
            verification_id=data["verification_id"],
            run_id=data["run_id"],
            verified_at_utc=_parse_time(data["verified_at_utc"]),
            disposition=VerificationDisposition(data["disposition"]),
            failure_codes=tuple(failures),
            compatibility_epoch_id=data["compatibility_epoch_id"],
            control_artifacts=_parse_files(data["control_artifacts"]),
            verified_inputs=_parse_files(data["verified_inputs"]),
            verified_evidence=_parse_files(data["verified_evidence"]),
        )
    except (
        UnicodeDecodeError,
        json.JSONDecodeError,
        KeyError,
        TypeError,
        ValueError,
        EvidenceVerificationValidationError,
    ) as exc:
        raise EvidenceVerificationDecodeError(
            "evidence verification report is invalid"
        ) from exc
    if encode_evidence_verification_report(result) != payload:
        raise EvidenceVerificationDecodeError(
            "evidence verification report is not canonical"
        )
    return result


def write_evidence_verification_report(
    path: Path,
    value: EvidenceVerificationReport,
) -> None:
    destination = Path(path)
    if destination.exists() or destination.is_symlink():
        raise EvidenceVerificationAlreadyExistsError(destination)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    descriptor, temporary_name = tempfile.mkstemp(
        dir=destination.parent,
        prefix=f".{destination.name}.",
        suffix=".partial",
    )
    temporary = Path(temporary_name)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(encode_evidence_verification_report(value))
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.link(temporary, destination)
        except FileExistsError as exc:
            raise EvidenceVerificationAlreadyExistsError(destination) from exc
    finally:
        temporary.unlink(missing_ok=True)


def read_evidence_verification_report(path: Path) -> EvidenceVerificationReport:
    source = Path(path)
    if source.is_symlink() or not source.is_file():
        raise EvidenceVerificationDecodeError(
            "evidence verification report must be a regular file"
        )
    try:
        return decode_evidence_verification_report(source.read_bytes())
    except OSError as exc:
        raise EvidenceVerificationDecodeError(
            "cannot read evidence verification report"
        ) from exc
