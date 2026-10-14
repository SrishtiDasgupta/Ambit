"""Atomic production capture package for one credential-context snapshot."""

from __future__ import annotations

import hashlib
import os
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .credential_context_channel import build_credential_context_channel_outcome
from .credential_context_linux import capture_environment_credential_context
from .schemas.credential_context import (
    CredentialContextSnapshot,
    CredentialSubjectIdentity,
)
from .schemas.credential_context_configuration import (
    CredentialClassificationManifest,
)
from .schemas.sensor_bundle import SensorChannelOutcome
from .storage.json_credential_context import (
    credential_subject_identity_sha256,
    decode_credential_context_snapshot,
    decode_credential_subject_identity,
    encode_credential_context_snapshot,
    encode_credential_subject_identity,
)
from .storage.json_credential_context_configuration import (
    CredentialClassificationManifestDecodeError,
    credential_classification_manifest_sha256,
    decode_credential_classification_manifest,
)
from .storage.json_sensor_bundle import (
    SensorBundleDecodeError,
    decode_sensor_channel_outcome,
    encode_sensor_channel_outcome,
)


_PACKAGE_FILES = {
    "SHA256SUMS",
    "credential-channel-outcome.json",
    "credential-classification.json",
    "credential-context.json",
    "credential-subject.json",
}


class CredentialContextCaptureRunError(RuntimeError):
    """Raised when a credential capture package is unsafe or inconsistent."""


@dataclass(frozen=True)
class CredentialContextCaptureResult:
    directory: Path
    classification_manifest: CredentialClassificationManifest
    subject: CredentialSubjectIdentity
    snapshot: CredentialContextSnapshot
    outcome: SensorChannelOutcome


def _read(path: Path, field: str) -> bytes:
    source = Path(path)
    if source.is_symlink() or not source.is_file():
        raise CredentialContextCaptureRunError(
            f"{field} must be a regular non-symlink file"
        )
    try:
        payload = source.read_bytes()
    except OSError as exc:
        raise CredentialContextCaptureRunError(f"cannot read {field}") from exc
    if not payload:
        raise CredentialContextCaptureRunError(f"{field} must not be empty")
    return payload


def _write(path: Path, payload: bytes) -> None:
    descriptor = os.open(
        path,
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
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(descriptor)


def _manifest(payloads: dict[str, bytes]) -> bytes:
    return "".join(
        f"{hashlib.sha256(payloads[name]).hexdigest()}  {name}\n"
        for name in sorted(payloads)
    ).encode("ascii")


def materialize_credential_context_capture(
    *,
    run_id: str,
    cluster_name: str,
    node_name: str,
    snapshot_sequence: int,
    subject: CredentialSubjectIdentity,
    classification_manifest_path: Path,
    destination: Path,
    proc_root: Path = Path("/proc"),
    utc_clock: Callable[[], datetime] | None = None,
    monotonic_ns: Callable[[], int] | None = None,
) -> CredentialContextCaptureResult:
    """Capture and atomically seal one independently replayable package."""

    manifest_payload = _read(
        classification_manifest_path, "credential classification manifest"
    )
    try:
        classification = decode_credential_classification_manifest(manifest_payload)
    except CredentialClassificationManifestDecodeError as exc:
        raise CredentialContextCaptureRunError(
            "credential classification manifest is invalid"
        ) from exc
    capture_arguments: dict[str, object] = {}
    if utc_clock is not None:
        capture_arguments["utc_clock"] = utc_clock
    if monotonic_ns is not None:
        capture_arguments["monotonic_ns"] = monotonic_ns
    snapshot = capture_environment_credential_context(
        run_id=run_id,
        cluster_name=cluster_name,
        node_name=node_name,
        snapshot_sequence=snapshot_sequence,
        subject=subject,
        classification_manifest=classification,
        proc_root=proc_root,
        **capture_arguments,
    )
    outcome = build_credential_context_channel_outcome(snapshot)
    subject_payload = encode_credential_subject_identity(subject)
    snapshot_payload = encode_credential_context_snapshot(snapshot)
    outcome_payload = encode_sensor_channel_outcome(outcome)
    if snapshot.classification_manifest_sha256 != hashlib.sha256(
        manifest_payload
    ).hexdigest() or snapshot.subject_identity_sha256 != hashlib.sha256(
        subject_payload
    ).hexdigest():
        raise CredentialContextCaptureRunError("capture source digest disagrees")

    output = Path(destination)
    partial = output.with_name(f"{output.name}.partial")
    if not output.is_absolute():
        raise CredentialContextCaptureRunError("destination must be absolute")
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if partial.exists() or partial.is_symlink():
        raise FileExistsError(partial)
    if output.parent.is_symlink() or not output.parent.is_dir():
        raise CredentialContextCaptureRunError(
            "destination parent must be a real directory"
        )
    payloads = {
        "credential-channel-outcome.json": outcome_payload,
        "credential-classification.json": manifest_payload,
        "credential-context.json": snapshot_payload,
        "credential-subject.json": subject_payload,
    }
    try:
        partial.mkdir(mode=0o700)
        os.chmod(partial, 0o700)
        for name, payload in payloads.items():
            _write(partial / name, payload)
        _write(partial / "SHA256SUMS", _manifest(payloads))
        os.rename(partial, output)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise
    return CredentialContextCaptureResult(
        directory=output,
        classification_manifest=classification,
        subject=subject,
        snapshot=snapshot,
        outcome=outcome,
    )


def verify_credential_context_capture(
    directory: Path,
) -> CredentialContextCaptureResult:
    """Independently load and cross-check one sealed credential capture."""

    root = Path(directory)
    if root.is_symlink() or not root.is_dir():
        raise CredentialContextCaptureRunError("capture must be a real directory")
    entries = tuple(root.iterdir())
    if {path.name for path in entries} != _PACKAGE_FILES or any(
        path.is_symlink() or not path.is_file() for path in entries
    ):
        raise CredentialContextCaptureRunError("capture package is incomplete or unsafe")
    payloads = {
        name: _read(root / name, name)
        for name in _PACKAGE_FILES
        if name != "SHA256SUMS"
    }
    if _read(root / "SHA256SUMS", "capture manifest") != _manifest(payloads):
        raise CredentialContextCaptureRunError("capture manifest disagrees")
    try:
        classification = decode_credential_classification_manifest(
            payloads["credential-classification.json"]
        )
        subject = decode_credential_subject_identity(
            payloads["credential-subject.json"]
        )
        snapshot = decode_credential_context_snapshot(
            payloads["credential-context.json"]
        )
        outcome = decode_sensor_channel_outcome(
            payloads["credential-channel-outcome.json"]
        )
    except (
        CredentialClassificationManifestDecodeError,
        SensorBundleDecodeError,
        ValueError,
    ) as exc:
        raise CredentialContextCaptureRunError("capture payload is invalid") from exc
    if (
        snapshot.classification_manifest_sha256
        != credential_classification_manifest_sha256(classification)
        or snapshot.subject_identity_sha256
        != credential_subject_identity_sha256(subject)
        or any(item.subject != subject for item in snapshot.annotations)
        or outcome != build_credential_context_channel_outcome(snapshot)
    ):
        raise CredentialContextCaptureRunError("capture source binding disagrees")
    return CredentialContextCaptureResult(
        directory=root,
        classification_manifest=classification,
        subject=subject,
        snapshot=snapshot,
        outcome=outcome,
    )
