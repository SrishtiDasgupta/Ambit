"""Canonical write-once JSON for privacy-safe credential-context snapshots."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from ..schemas.credential_context import (
    CREDENTIAL_CONTEXT_SNAPSHOT_SCHEMA_V01,
    CREDENTIAL_SUBJECT_IDENTITY_SCHEMA_V01,
    CredentialCarrierAnnotation,
    CredentialCarrierKind,
    CredentialClass,
    CredentialContextSnapshot,
    CredentialContextValidationError,
    CredentialExposure,
    CredentialSubjectIdentity,
    CredentialVisibility,
)


class CredentialContextDecodeError(ValueError):
    """Raised when a credential snapshot is invalid or noncanonical."""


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
    parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise ValueError("time")
    return parsed


def _exact(value: object, fields: set[str]) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError("fields")
    return value


def _subject_data(value: CredentialSubjectIdentity) -> dict[str, object]:
    return {
        "boot_id": value.boot_id,
        "tgid": value.tgid,
        "process_start_ticks": value.process_start_ticks,
        "cgroup_id": value.cgroup_id,
        "process_lifetime_identity": value.process_lifetime_identity,
    }


def encode_credential_subject_identity(value: CredentialSubjectIdentity) -> bytes:
    if not isinstance(value, CredentialSubjectIdentity):
        raise TypeError("value must be CredentialSubjectIdentity")
    return _canonical(
        {
            "schema_version": CREDENTIAL_SUBJECT_IDENTITY_SCHEMA_V01,
            "subject": _subject_data(value),
        }
    )


def credential_subject_identity_sha256(value: CredentialSubjectIdentity) -> str:
    return hashlib.sha256(encode_credential_subject_identity(value)).hexdigest()


def decode_credential_subject_identity(payload: bytes) -> CredentialSubjectIdentity:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        root = _exact(json.loads(payload), {"schema_version", "subject"})
        if root["schema_version"] != CREDENTIAL_SUBJECT_IDENTITY_SCHEMA_V01:
            raise ValueError("schema")
        subject = _exact(
            root["subject"],
            {
                "boot_id",
                "tgid",
                "process_start_ticks",
                "cgroup_id",
                "process_lifetime_identity",
            },
        )
        result = CredentialSubjectIdentity(
            boot_id=subject["boot_id"],
            tgid=subject["tgid"],
            process_start_ticks=subject["process_start_ticks"],
            cgroup_id=subject["cgroup_id"],
            process_lifetime_identity=subject["process_lifetime_identity"],
        )
    except (
        KeyError,
        TypeError,
        ValueError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        CredentialContextValidationError,
    ) as exc:
        raise CredentialContextDecodeError(
            "credential subject identity is invalid"
        ) from exc
    if encode_credential_subject_identity(result) != payload:
        raise CredentialContextDecodeError(
            "credential subject identity is noncanonical"
        )
    return result


def _annotation_data(value: CredentialCarrierAnnotation) -> dict[str, object]:
    return {
        "sequence": value.sequence,
        "subject": _subject_data(value.subject),
        "carrier_label": value.carrier_label,
        "carrier_kind": value.carrier_kind.value,
        "credential_class": value.credential_class.value,
        "exposure": value.exposure.value,
        "visibility": value.visibility.value,
        "source_record_id": value.source_record_id,
        "observed_at_monotonic_ns": value.observed_at_monotonic_ns,
    }


def encode_credential_context_snapshot(value: CredentialContextSnapshot) -> bytes:
    if not isinstance(value, CredentialContextSnapshot):
        raise TypeError("value must be CredentialContextSnapshot")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "run_id": value.run_id,
            "cluster_name": value.cluster_name,
            "node_name": value.node_name,
            "snapshot_sequence": value.snapshot_sequence,
            "captured_at_utc": _time(value.captured_at_utc),
            "target_cgroup_id": value.target_cgroup_id,
            "classification_manifest_sha256": (
                value.classification_manifest_sha256
            ),
            "subject_identity_sha256": value.subject_identity_sha256,
            "coverage_complete": value.coverage_complete,
            "values_recorded": value.values_recorded,
            "annotations": [_annotation_data(item) for item in value.annotations],
        }
    )


def decode_credential_context_snapshot(payload: bytes) -> CredentialContextSnapshot:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        root = _exact(
            json.loads(payload),
            {
                "schema_version",
                "run_id",
                "cluster_name",
                "node_name",
                "snapshot_sequence",
                "captured_at_utc",
                "target_cgroup_id",
                "classification_manifest_sha256",
                "subject_identity_sha256",
                "coverage_complete",
                "values_recorded",
                "annotations",
            },
        )
        if root["schema_version"] != CREDENTIAL_CONTEXT_SNAPSHOT_SCHEMA_V01:
            raise ValueError("schema")
        if not isinstance(root["annotations"], list):
            raise ValueError("annotations")
        annotations = []
        for raw in root["annotations"]:
            item = _exact(
                raw,
                {
                    "sequence",
                    "subject",
                    "carrier_label",
                    "carrier_kind",
                    "credential_class",
                    "exposure",
                    "visibility",
                    "source_record_id",
                    "observed_at_monotonic_ns",
                },
            )
            subject = _exact(
                item["subject"],
                {
                    "boot_id",
                    "tgid",
                    "process_start_ticks",
                    "cgroup_id",
                    "process_lifetime_identity",
                },
            )
            annotations.append(
                CredentialCarrierAnnotation(
                    sequence=item["sequence"],
                    subject=CredentialSubjectIdentity(
                        boot_id=subject["boot_id"],
                        tgid=subject["tgid"],
                        process_start_ticks=subject["process_start_ticks"],
                        cgroup_id=subject["cgroup_id"],
                        process_lifetime_identity=subject["process_lifetime_identity"],
                    ),
                    carrier_label=item["carrier_label"],
                    carrier_kind=CredentialCarrierKind(item["carrier_kind"]),
                    credential_class=CredentialClass(item["credential_class"]),
                    exposure=CredentialExposure(item["exposure"]),
                    visibility=CredentialVisibility(item["visibility"]),
                    source_record_id=item["source_record_id"],
                    observed_at_monotonic_ns=item["observed_at_monotonic_ns"],
                )
            )
        result = CredentialContextSnapshot(
            run_id=root["run_id"],
            cluster_name=root["cluster_name"],
            node_name=root["node_name"],
            snapshot_sequence=root["snapshot_sequence"],
            captured_at_utc=_parse_time(root["captured_at_utc"]),
            target_cgroup_id=root["target_cgroup_id"],
            classification_manifest_sha256=root["classification_manifest_sha256"],
            subject_identity_sha256=root["subject_identity_sha256"],
            coverage_complete=root["coverage_complete"],
            values_recorded=root["values_recorded"],
            annotations=tuple(annotations),
            schema_version=root["schema_version"],
        )
    except (
        KeyError,
        TypeError,
        ValueError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        CredentialContextValidationError,
    ) as exc:
        raise CredentialContextDecodeError(
            "credential-context snapshot is invalid"
        ) from exc
    if encode_credential_context_snapshot(result) != payload:
        raise CredentialContextDecodeError(
            "credential-context snapshot is noncanonical"
        )
    return result


def write_credential_context_snapshot(
    path: Path, value: CredentialContextSnapshot
) -> None:
    destination = Path(path)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    if destination.parent.is_symlink() or not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)
    descriptor, name = tempfile.mkstemp(
        dir=destination.parent,
        prefix=f".{destination.name}.",
        suffix=".partial",
    )
    temporary = Path(name)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(encode_credential_context_snapshot(value))
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def read_credential_context_snapshot(path: Path) -> CredentialContextSnapshot:
    source = Path(path)
    if source.is_symlink() or not source.is_file():
        raise CredentialContextDecodeError("snapshot must be a regular file")
    try:
        payload = source.read_bytes()
    except OSError as exc:
        raise CredentialContextDecodeError("cannot read snapshot") from exc
    return decode_credential_context_snapshot(payload)
