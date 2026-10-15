"""Live pre-release verification for production snapshot channels."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Callable

from .credential_context_capture_run import (
    CredentialContextCaptureRunError,
    CredentialContextCaptureResult,
    verify_credential_context_capture,
)
from .credential_context_qualification_binding import (
    credential_context_channel_configuration_v01,
)
from .device_accelerator_capture_run import (
    DeviceAcceleratorCaptureResult,
    DeviceAcceleratorCaptureRunError,
    verify_device_accelerator_capture,
)
from .device_accelerator_qualification_binding import (
    device_accelerator_channel_configuration_v01,
)
from .production_workload_release_coordinator import (
    ProductionPreconditionVerificationContext,
)
from .schemas.device_accelerator import DeviceAcceleratorApplicability
from .schemas.production_channel_precondition import (
    ProductionChannelPreconditionArtifact,
    ProductionChannelPreconditionKind,
    ProductionChannelPreconditionReceipt,
)
from .schemas.sensor_bundle import SensorChannel, SensorTerminalDisposition


_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_MAX_FILE_BYTES = 64 * 1024 * 1024
_CHANNEL_KIND = {
    SensorChannel.CREDENTIAL_CONTEXT: (
        ProductionChannelPreconditionKind.SNAPSHOT_OBSERVED
    ),
    SensorChannel.DEVICE_ACCELERATOR: (
        ProductionChannelPreconditionKind.APPLICABILITY_OBSERVED
    ),
}


class ProductionSnapshotPreconditionError(ValueError):
    """Raised when a live snapshot precondition cannot be established."""


@dataclass(frozen=True)
class ProductionSnapshotPreconditionActivation:
    """Run-relative immutable inputs for one completed live snapshot."""

    channel: SensorChannel
    capture_relative_path: str
    configuration_relative_path: str
    implementation_manifest_relative_path: str

    def __post_init__(self) -> None:
        if self.channel not in _CHANNEL_KIND:
            raise ProductionSnapshotPreconditionError(
                "channel is not a supported snapshot channel"
            )
        for field in (
            "capture_relative_path",
            "configuration_relative_path",
            "implementation_manifest_relative_path",
        ):
            value = getattr(self, field)
            relative = PurePosixPath(value) if isinstance(value, str) else None
            if (
                relative is None
                or relative.is_absolute()
                or not relative.parts
                or ".." in relative.parts
                or relative.as_posix() != value
            ):
                raise ProductionSnapshotPreconditionError(f"{field} is invalid")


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


def _resolve(root: Path, relative_path: str, *, directory: bool) -> Path:
    current = root
    parts = PurePosixPath(relative_path).parts
    for index, part in enumerate(parts):
        current = current / part
        try:
            metadata = current.lstat()
        except OSError as exc:
            raise ProductionSnapshotPreconditionError(
                "snapshot precondition path is unavailable"
            ) from exc
        final = index == len(parts) - 1
        expected_directory = directory if final else True
        if stat.S_ISLNK(metadata.st_mode) or (
            expected_directory and not stat.S_ISDIR(metadata.st_mode)
        ) or (not expected_directory and not stat.S_ISREG(metadata.st_mode)):
            raise ProductionSnapshotPreconditionError(
                "snapshot precondition path is unsafe"
            )
    return current


def _stable_bytes(path: Path, *, allow_empty: bool = False) -> bytes:
    try:
        before = path.lstat()
        if (
            stat.S_ISLNK(before.st_mode)
            or not stat.S_ISREG(before.st_mode)
            or before.st_size > _MAX_FILE_BYTES
            or (before.st_size == 0 and not allow_empty)
        ):
            raise OSError("unsafe")
        descriptor = os.open(
            path,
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
        raise ProductionSnapshotPreconditionError(
            "snapshot artifact is unavailable or unsafe"
        ) from exc
    before_identity = (
        before.st_dev,
        before.st_ino,
        before.st_size,
        before.st_mtime_ns,
        before.st_ctime_ns,
    )
    after_identity = (
        after.st_dev,
        after.st_ino,
        after.st_size,
        after.st_mtime_ns,
        after.st_ctime_ns,
    )
    if before_identity != after_identity or len(payload) != before.st_size:
        raise ProductionSnapshotPreconditionError(
            "snapshot artifact changed while read"
        )
    return payload


def _package_payloads(root: Path) -> dict[str, bytes]:
    try:
        metadata = root.lstat()
        entries = tuple(root.iterdir())
    except OSError as exc:
        raise ProductionSnapshotPreconditionError(
            "snapshot capture package is unavailable"
        ) from exc
    if (
        stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or stat.S_IMODE(metadata.st_mode) != 0o700
        or not entries
    ):
        raise ProductionSnapshotPreconditionError(
            "snapshot capture package is unsafe"
        )
    payloads: dict[str, bytes] = {}
    for entry in sorted(entries, key=lambda item: item.name):
        if (
            entry.name in payloads
            or PurePosixPath(entry.name).name != entry.name
            or entry.name in {".", ".."}
        ):
            raise ProductionSnapshotPreconditionError(
                "snapshot capture package entry is invalid"
            )
        payloads[entry.name] = _stable_bytes(entry, allow_empty=True)
    return payloads


def _implementation(payload: bytes, expected_sha256: str) -> None:
    if hashlib.sha256(payload).hexdigest() != expected_sha256:
        raise ProductionSnapshotPreconditionError(
            "implementation manifest disagrees with compatibility epoch"
        )
    try:
        document = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProductionSnapshotPreconditionError(
            "implementation manifest is invalid"
        ) from exc
    components = document.get("components") if isinstance(document, dict) else None
    if (
        not isinstance(document, dict)
        or set(document) != {"schema_version", "identity", "components"}
        or _canonical(document) != payload
        or not isinstance(document["schema_version"], str)
        or not document["schema_version"]
        or not isinstance(document["identity"], dict)
        or set(document["identity"]) != {"identifier", "version"}
        or any(
            not isinstance(document["identity"][field], str)
            or not document["identity"][field]
            for field in ("identifier", "version")
        )
        or not isinstance(components, list)
        or not components
        or any(
            not isinstance(item, dict)
            or set(item) != {"role", "sha256"}
            or not isinstance(item["role"], str)
            or not item["role"]
            or not isinstance(item["sha256"], str)
            or _DIGEST.fullmatch(item["sha256"]) is None
            for item in components
        )
        or len({item["role"] for item in components}) != len(components)
        or "capture-materializer" not in {item["role"] for item in components}
    ):
        raise ProductionSnapshotPreconditionError(
            "implementation manifest is invalid"
        )


def _credential_configuration(
    payload: bytes,
    expected_sha256: str,
    package_payloads: dict[str, bytes],
) -> None:
    classification = package_payloads.get("credential-classification.json")
    if classification is None:
        raise ProductionSnapshotPreconditionError(
            "credential classification evidence is missing"
        )
    expected = credential_context_channel_configuration_v01(
        hashlib.sha256(classification).hexdigest()
    )
    if (
        payload != expected
        or hashlib.sha256(payload).hexdigest() != expected_sha256
    ):
        raise ProductionSnapshotPreconditionError(
            "credential configuration disagrees with compatibility epoch"
        )


def _device_configuration(payload: bytes, expected_sha256: str) -> None:
    if (
        payload != device_accelerator_channel_configuration_v01()
        or hashlib.sha256(payload).hexdigest() != expected_sha256
    ):
        raise ProductionSnapshotPreconditionError(
            "device configuration disagrees with compatibility epoch"
        )


def _subject_matches_credential(
    result: CredentialContextCaptureResult,
    context: ProductionPreconditionVerificationContext,
) -> None:
    expected = context.ready.subject
    subject = result.subject
    snapshot = result.snapshot
    if (
        snapshot.run_id != context.ready.run_id
        or snapshot.cluster_name != expected.cluster_name
        or snapshot.node_name != expected.node_name
        or snapshot.target_cgroup_id != expected.cgroup_id
        or subject.boot_id != expected.boot_id
        or subject.tgid != expected.tgid
        or subject.process_start_ticks != expected.process_start_ticks
        or subject.cgroup_id != expected.cgroup_id
        or subject.process_lifetime_identity != expected.process_lifetime_identity
    ):
        raise ProductionSnapshotPreconditionError(
            "credential snapshot subject disagrees"
        )


def _subject_matches_device(
    result: DeviceAcceleratorCaptureResult,
    provenance: bytes,
    context: ProductionPreconditionVerificationContext,
) -> None:
    expected = context.ready.subject
    snapshot = result.snapshot
    try:
        document = json.loads(provenance)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProductionSnapshotPreconditionError(
            "device capture provenance is invalid"
        ) from exc
    if (
        not isinstance(document, dict)
        or _canonical(document) != provenance
        or snapshot.run_id != context.ready.run_id
        or snapshot.cluster_name != expected.cluster_name
        or snapshot.node_name != expected.node_name
        or snapshot.job_id != expected.job_id
        or snapshot.target_cgroup_id != expected.cgroup_id
        or snapshot.target_cgroup_path != expected.cgroup_path
        or snapshot.boot_id != expected.boot_id
        or document.get("subject_tgid") != expected.tgid
        or document.get("subject_process_start_ticks")
        != expected.process_start_ticks
        or snapshot.applicability is DeviceAcceleratorApplicability.INCONSISTENT
        or result.outcome.disposition is SensorTerminalDisposition.FAILED
    ):
        raise ProductionSnapshotPreconditionError(
            "device applicability subject or result disagrees"
        )


class ProductionSnapshotPreconditionVerifier:
    """Concrete verifier for credential or accelerator pre-release snapshots."""

    def __init__(
        self,
        *,
        activation: ProductionSnapshotPreconditionActivation,
        implementation_sha256: str,
        clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> None:
        if (
            not isinstance(implementation_sha256, str)
            or _DIGEST.fullmatch(implementation_sha256) is None
        ):
            raise ProductionSnapshotPreconditionError(
                "verifier implementation digest is invalid"
            )
        self.activation = activation
        self.channel = activation.channel
        self.implementation_sha256 = implementation_sha256
        self._clock = clock

    def verify(
        self,
        context: ProductionPreconditionVerificationContext,
    ) -> ProductionChannelPreconditionReceipt:
        activation = self.activation
        capture_root = _resolve(
            context.coordination_root,
            activation.capture_relative_path,
            directory=True,
        )
        configuration_path = _resolve(
            context.coordination_root,
            activation.configuration_relative_path,
            directory=False,
        )
        implementation_path = _resolve(
            context.coordination_root,
            activation.implementation_manifest_relative_path,
            directory=False,
        )
        before = _package_payloads(capture_root)
        try:
            if self.channel is SensorChannel.CREDENTIAL_CONTEXT:
                result = verify_credential_context_capture(capture_root)
            else:
                result = verify_device_accelerator_capture(capture_root)
        except (
            CredentialContextCaptureRunError,
            DeviceAcceleratorCaptureRunError,
        ) as exc:
            raise ProductionSnapshotPreconditionError(
                "snapshot capture replay failed"
            ) from exc
        after = _package_payloads(capture_root)
        if before != after:
            raise ProductionSnapshotPreconditionError(
                "snapshot capture changed during replay"
            )
        configuration_payload = _stable_bytes(configuration_path)
        implementation_payload = _stable_bytes(implementation_path)
        admitted = context.compatibility_manifest.channel_by_name[self.channel]
        _implementation(implementation_payload, admitted.implementation_sha256)
        if isinstance(result, CredentialContextCaptureResult):
            _credential_configuration(
                configuration_payload,
                admitted.configuration_sha256,
                after,
            )
            _subject_matches_credential(result, context)
            captured_at = result.snapshot.captured_at_utc
        else:
            _device_configuration(
                configuration_payload,
                admitted.configuration_sha256,
            )
            provenance = after.get("capture-provenance.json")
            if provenance is None:
                raise ProductionSnapshotPreconditionError(
                    "device capture provenance is missing"
                )
            _subject_matches_device(result, provenance, context)
            captured_at = result.snapshot.captured_at_utc
        now = self._clock()
        if (
            not isinstance(now, datetime)
            or now.tzinfo is None
            or now.utcoffset() != timezone.utc.utcoffset(now)
            or captured_at < context.ready.created_at_utc
            or captured_at > now
        ):
            raise ProductionSnapshotPreconditionError(
                "snapshot capture time is outside the release interval"
            )
        artifacts = [
            ProductionChannelPreconditionArtifact(
                artifact_id=f"{self.channel.value}-capture-{index:02d}",
                relative_path=(
                    f"{activation.capture_relative_path}/{name}"
                ),
                size_bytes=len(payload),
                sha256=hashlib.sha256(payload).hexdigest(),
            )
            for index, (name, payload) in enumerate(sorted(after.items()), start=1)
        ]
        for suffix, relative_path, payload in (
            (
                "configuration",
                activation.configuration_relative_path,
                configuration_payload,
            ),
            (
                "implementation",
                activation.implementation_manifest_relative_path,
                implementation_payload,
            ),
        ):
            artifacts.append(
                ProductionChannelPreconditionArtifact(
                    artifact_id=f"{self.channel.value}-{suffix}",
                    relative_path=relative_path,
                    size_bytes=len(payload),
                    sha256=hashlib.sha256(payload).hexdigest(),
                )
            )
        return ProductionChannelPreconditionReceipt(
            run_id=context.ready.run_id,
            created_at_utc=now,
            channel=self.channel,
            kind=_CHANNEL_KIND[self.channel],
            subject_sha256=context.subject_sha256,
            compatibility_epoch_id=(
                context.compatibility_manifest.compatibility_epoch_id
            ),
            compatibility_manifest_sha256=(
                context.compatibility_manifest_sha256
            ),
            channel_implementation_sha256=admitted.implementation_sha256,
            channel_configuration_sha256=admitted.configuration_sha256,
            qualification_evidence_sha256=(
                admitted.qualification_evidence_sha256
            ),
            verifier_implementation_sha256=self.implementation_sha256,
            artifacts=tuple(artifacts),
        )
