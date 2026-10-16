"""Trusted coordinator for the production workload release barrier."""

from __future__ import annotations

import hashlib
import os
import re
import secrets
import stat
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Protocol

from .production_workload_barrier import validate_production_workload_release
from .schemas.compatibility_manifest import CompatibilityManifest
from .schemas.production_channel_precondition import (
    PRODUCTION_CHANNEL_PRECONDITION_KIND_BY_CHANNEL,
    ProductionChannelPreconditionReceipt,
)
from .schemas.production_workload_barrier import (
    ProductionChannelPrecondition,
    ProductionWorkloadReady,
    ProductionWorkloadRelease,
    derive_command_argv_sha256,
)
from .schemas.sensor_bundle import SensorChannel
from .storage.json_compatibility_manifest import decode_compatibility_manifest
from .storage.json_production_channel_precondition import (
    encode_production_channel_precondition_receipt,
    production_channel_precondition_receipt_sha256,
    read_production_channel_precondition_receipt,
    write_production_channel_precondition_receipt,
)
from .storage.json_production_runtime_subject import (
    production_runtime_subject_sha256,
)
from .storage.json_production_workload_barrier import (
    decode_production_workload_ready,
    encode_production_workload_release,
    read_production_workload_release,
    write_production_workload_release,
)


_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_SAFE_FAILURE_DETAIL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._:-]{0,255}$")
_MAX_DOCUMENT_BYTES = 16 * 1024 * 1024


class ProductionWorkloadReleaseCoordinatorError(ValueError):
    """Raised when all seven trusted release preconditions do not hold."""


def _verifier_failure(channel: SensorChannel, exc: Exception) -> str:
    """Return a bounded diagnostic without relaying arbitrary exception data."""

    detail = str(exc).strip()
    if _SAFE_FAILURE_DETAIL.fullmatch(detail) is None:
        return f"{channel.value} precondition verification failed"
    return f"{channel.value} precondition verification failed: {detail}"


@dataclass(frozen=True)
class ProductionPreconditionVerificationContext:
    """Immutable inputs supplied to one channel-specific verifier."""

    coordination_root: Path
    ready: ProductionWorkloadReady
    subject_sha256: str
    compatibility_manifest: CompatibilityManifest
    compatibility_manifest_sha256: str


class ProductionChannelPreconditionVerifier(Protocol):
    """A pinned verifier that establishes one live channel precondition."""

    channel: SensorChannel
    implementation_sha256: str

    def verify(
        self,
        context: ProductionPreconditionVerificationContext,
    ) -> ProductionChannelPreconditionReceipt: ...


def _stable_regular_bytes(
    path: Path,
    label: str,
    *,
    expected_mode: int | None = None,
    maximum_bytes: int = _MAX_DOCUMENT_BYTES,
    allow_empty: bool = False,
) -> bytes:
    try:
        before = path.lstat()
        if not stat.S_ISREG(before.st_mode) or stat.S_ISLNK(before.st_mode):
            raise OSError("not a regular file")
        if expected_mode is not None and stat.S_IMODE(before.st_mode) != expected_mode:
            raise OSError("wrong mode")
        if (before.st_size == 0 and not allow_empty) or before.st_size > maximum_bytes:
            raise OSError("invalid size")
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
        raise ProductionWorkloadReleaseCoordinatorError(
            f"{label} is not a stable regular file"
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
        raise ProductionWorkloadReleaseCoordinatorError(
            f"{label} changed while read"
        )
    return payload


def _require_coordination_root(path: Path) -> Path:
    root = Path(path)
    try:
        metadata = root.lstat()
    except OSError as exc:
        raise ProductionWorkloadReleaseCoordinatorError(
            "coordination root is invalid"
        ) from exc
    if (
        not root.is_absolute()
        or stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or stat.S_IMODE(metadata.st_mode) != 0o700
    ):
        raise ProductionWorkloadReleaseCoordinatorError(
            "coordination root is invalid"
        )
    return root


def _directory_identity(metadata: os.stat_result) -> tuple[int, ...]:
    return (
        metadata.st_dev,
        metadata.st_ino,
        metadata.st_uid,
        metadata.st_gid,
        metadata.st_mode,
        metadata.st_mtime_ns,
        metadata.st_ctime_ns,
    )


def _require_barrier_root(
    path: Path,
    coordination_root: Path,
) -> tuple[Path, os.stat_result]:
    root = Path(path)
    try:
        metadata = root.lstat()
    except OSError as exc:
        raise ProductionWorkloadReleaseCoordinatorError(
            "barrier root is invalid"
        ) from exc
    if (
        not root.is_absolute()
        or root == Path("/")
        or stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or stat.S_IMODE(metadata.st_mode) != 0o700
        or metadata.st_uid < 1
        or metadata.st_gid < 1
        or root.parts[: len(coordination_root.parts)]
        == coordination_root.parts
        or coordination_root.parts[: len(root.parts)] == root.parts
    ):
        raise ProductionWorkloadReleaseCoordinatorError(
            "barrier root is invalid"
        )
    release_path = root / "workload-release.json"
    if release_path.exists() or release_path.is_symlink():
        raise ProductionWorkloadReleaseCoordinatorError(
            "exchange release already exists"
        )
    return root, metadata


def _publish_exchange_release(
    root: Path,
    expected_root: os.stat_result,
    release: ProductionWorkloadRelease,
) -> None:
    payload = encode_production_workload_release(release)
    directory_descriptor = -1
    temporary_descriptor = -1
    temporary_name = (
        f".workload-release.json.partial.{os.getpid()}."
        f"{secrets.token_hex(16)}"
    )
    published = False
    try:
        directory_descriptor = os.open(
            root,
            os.O_RDONLY
            | getattr(os, "O_DIRECTORY", 0)
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        observed_root = os.fstat(directory_descriptor)
        if _directory_identity(observed_root) != _directory_identity(
            expected_root
        ):
            raise OSError("barrier root changed")
        try:
            os.stat(
                "workload-release.json",
                dir_fd=directory_descriptor,
                follow_symlinks=False,
            )
        except FileNotFoundError:
            pass
        else:
            raise FileExistsError("workload-release.json")
        temporary_descriptor = os.open(
            temporary_name,
            os.O_WRONLY
            | os.O_CREAT
            | os.O_EXCL
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
            0o600,
            dir_fd=directory_descriptor,
        )
        os.fchmod(temporary_descriptor, 0o600)
        offset = 0
        while offset < len(payload):
            written = os.write(temporary_descriptor, payload[offset:])
            if written < 1:
                raise OSError("short write")
            offset += written
        temporary_metadata = os.fstat(temporary_descriptor)
        if (
            temporary_metadata.st_uid != expected_root.st_uid
            or temporary_metadata.st_gid != expected_root.st_gid
        ):
            os.fchown(
                temporary_descriptor,
                expected_root.st_uid,
                expected_root.st_gid,
            )
        os.fsync(temporary_descriptor)
        os.close(temporary_descriptor)
        temporary_descriptor = -1
        os.link(
            temporary_name,
            "workload-release.json",
            src_dir_fd=directory_descriptor,
            dst_dir_fd=directory_descriptor,
            follow_symlinks=False,
        )
        published = True
        os.unlink(temporary_name, dir_fd=directory_descriptor)
        os.fsync(directory_descriptor)
        release_descriptor = os.open(
            "workload-release.json",
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
            dir_fd=directory_descriptor,
        )
        try:
            observed_payload = b"".join(
                iter(lambda: os.read(release_descriptor, 65536), b"")
            )
            release_metadata = os.fstat(release_descriptor)
        finally:
            os.close(release_descriptor)
        if (
            not stat.S_ISREG(release_metadata.st_mode)
            or stat.S_IMODE(release_metadata.st_mode) != 0o600
            or release_metadata.st_uid != expected_root.st_uid
            or release_metadata.st_gid != expected_root.st_gid
            or observed_payload != payload
        ):
            raise OSError("published release disagrees")
    except OSError as exc:
        raise ProductionWorkloadReleaseCoordinatorError(
            "cannot publish exact exchange release"
        ) from exc
    finally:
        if temporary_descriptor >= 0:
            os.close(temporary_descriptor)
        if directory_descriptor >= 0:
            if not published:
                try:
                    os.unlink(temporary_name, dir_fd=directory_descriptor)
                except FileNotFoundError:
                    pass
                except OSError:
                    pass
            os.close(directory_descriptor)


def _artifact_bytes(root: Path, relative_path: str) -> bytes:
    current = root
    parts = Path(relative_path).parts
    for part in parts[:-1]:
        current = current / part
        try:
            metadata = current.lstat()
        except OSError as exc:
            raise ProductionWorkloadReleaseCoordinatorError(
                "precondition artifact path is unsafe"
            ) from exc
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
            raise ProductionWorkloadReleaseCoordinatorError(
                "precondition artifact path is unsafe"
            )
    return _stable_regular_bytes(
        root.joinpath(*parts),
        "precondition artifact",
        allow_empty=True,
    )


def _verify_artifacts(
    root: Path,
    receipt: ProductionChannelPreconditionReceipt,
) -> None:
    for artifact in receipt.artifacts:
        payload = _artifact_bytes(root, artifact.relative_path)
        if (
            len(payload) != artifact.size_bytes
            or hashlib.sha256(payload).hexdigest() != artifact.sha256
        ):
            raise ProductionWorkloadReleaseCoordinatorError(
                f"{receipt.channel.value} precondition artifact disagrees"
            )


def _validate_verifiers(
    verifiers: tuple[ProductionChannelPreconditionVerifier, ...],
    expected: tuple[tuple[SensorChannel, str], ...],
) -> dict[SensorChannel, str]:
    channels = tuple(SensorChannel)
    if (
        not isinstance(verifiers, tuple)
        or tuple(getattr(item, "channel", None) for item in verifiers) != channels
        or not isinstance(expected, tuple)
        or any(not isinstance(item, tuple) or len(item) != 2 for item in expected)
        or tuple(item[0] for item in expected) != channels
        or len(expected) != len(channels)
    ):
        raise ProductionWorkloadReleaseCoordinatorError(
            "exactly one pinned verifier is required for every channel"
        )
    pins: dict[SensorChannel, str] = {}
    for verifier, (channel, digest) in zip(verifiers, expected):
        if (
            not isinstance(channel, SensorChannel)
            or not isinstance(digest, str)
            or _DIGEST.fullmatch(digest) is None
            or getattr(verifier, "implementation_sha256", None) != digest
        ):
            raise ProductionWorkloadReleaseCoordinatorError(
                "exactly one pinned verifier is required for every channel"
            )
        pins[channel] = digest
    return pins


def _receipt_agrees(
    receipt: ProductionChannelPreconditionReceipt,
    channel: SensorChannel,
    context: ProductionPreconditionVerificationContext,
    verifier_sha256: str,
) -> bool:
    admitted = context.compatibility_manifest.channel_by_name[channel]
    return (
        isinstance(receipt, ProductionChannelPreconditionReceipt)
        and receipt.run_id == context.ready.run_id
        and receipt.channel is channel
        and receipt.kind is PRODUCTION_CHANNEL_PRECONDITION_KIND_BY_CHANNEL[channel]
        and receipt.subject_sha256 == context.subject_sha256
        and receipt.compatibility_epoch_id
        == context.compatibility_manifest.compatibility_epoch_id
        and receipt.compatibility_manifest_sha256
        == context.compatibility_manifest_sha256
        and receipt.channel_implementation_sha256
        == admitted.implementation_sha256
        and receipt.channel_configuration_sha256
        == admitted.configuration_sha256
        and receipt.qualification_evidence_sha256
        == admitted.qualification_evidence_sha256
        and receipt.verifier_implementation_sha256 == verifier_sha256
    )


def coordinate_production_workload_release(
    *,
    coordination_root: Path,
    barrier_root: Path,
    compatibility_manifest_path: Path,
    expected_compatibility_manifest_sha256: str,
    command_argv: tuple[str, ...],
    verifiers: tuple[ProductionChannelPreconditionVerifier, ...],
    expected_verifier_implementation_sha256: tuple[
        tuple[SensorChannel, str], ...
    ],
    clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
) -> ProductionWorkloadRelease:
    """Verify all live channel preconditions and publish one release."""

    root = _require_coordination_root(coordination_root)
    exchange_root, exchange_metadata = _require_barrier_root(
        barrier_root,
        root,
    )
    pins = _validate_verifiers(
        verifiers,
        expected_verifier_implementation_sha256,
    )
    ready_path = root / "workload-ready.json"
    ready_payload = _stable_regular_bytes(
        ready_path,
        "workload-ready",
        expected_mode=0o600,
    )
    try:
        ready = decode_production_workload_ready(ready_payload)
    except (TypeError, ValueError) as exc:
        raise ProductionWorkloadReleaseCoordinatorError(
            "workload-ready is invalid"
        ) from exc
    manifest_path = Path(compatibility_manifest_path)
    manifest_payload = _stable_regular_bytes(
        manifest_path,
        "compatibility manifest",
    )
    observed_manifest_sha256 = hashlib.sha256(manifest_payload).hexdigest()
    if (
        not isinstance(expected_compatibility_manifest_sha256, str)
        or _DIGEST.fullmatch(expected_compatibility_manifest_sha256) is None
        or observed_manifest_sha256 != expected_compatibility_manifest_sha256
    ):
        raise ProductionWorkloadReleaseCoordinatorError(
            "compatibility manifest digest disagrees"
        )
    try:
        compatibility = decode_compatibility_manifest(manifest_payload)
    except (TypeError, ValueError) as exc:
        raise ProductionWorkloadReleaseCoordinatorError(
            "compatibility manifest is invalid"
        ) from exc
    if (
        ready.subject.cluster_name != compatibility.cluster_name
        or ready.subject.node_name
        not in {item.node_name for item in compatibility.nodes}
    ):
        raise ProductionWorkloadReleaseCoordinatorError(
            "workload subject is outside the compatibility manifest"
        )
    try:
        command_sha256 = derive_command_argv_sha256(command_argv)
    except (TypeError, ValueError) as exc:
        raise ProductionWorkloadReleaseCoordinatorError(
            "command disagrees with workload-ready"
        ) from exc
    if command_sha256 != ready.command_argv_sha256:
        raise ProductionWorkloadReleaseCoordinatorError(
            "command disagrees with workload-ready"
        )
    subject_sha256 = production_runtime_subject_sha256(ready.subject)
    context = ProductionPreconditionVerificationContext(
        coordination_root=root,
        ready=ready,
        subject_sha256=subject_sha256,
        compatibility_manifest=compatibility,
        compatibility_manifest_sha256=observed_manifest_sha256,
    )
    receipts: list[ProductionChannelPreconditionReceipt] = []
    for verifier in verifiers:
        channel = verifier.channel
        try:
            receipt = verifier.verify(context)
        except Exception as exc:
            raise ProductionWorkloadReleaseCoordinatorError(
                _verifier_failure(channel, exc)
            ) from exc
        if not _receipt_agrees(receipt, channel, context, pins[channel]):
            raise ProductionWorkloadReleaseCoordinatorError(
                f"{channel.value} precondition disagrees"
            )
        _verify_artifacts(root, receipt)
        receipts.append(receipt)

    preconditions_root = root / "preconditions"
    try:
        preconditions_root.mkdir(mode=0o700)
        preconditions_root.chmod(0o700)
    except OSError as exc:
        raise ProductionWorkloadReleaseCoordinatorError(
            "cannot publish precondition receipts"
        ) from exc
    for receipt in receipts:
        write_production_channel_precondition_receipt(
            preconditions_root / f"{receipt.channel.value}.json",
            receipt,
        )

    release = ProductionWorkloadRelease(
        run_id=ready.run_id,
        nonce=ready.nonce,
        created_at_utc=clock(),
        subject_sha256=subject_sha256,
        compatibility_epoch_id=compatibility.compatibility_epoch_id,
        compatibility_manifest_sha256=observed_manifest_sha256,
        sif_sha256=ready.sif_sha256,
        command_argv=command_argv,
        command_argv_sha256=command_sha256,
        channel_preconditions=tuple(
            ProductionChannelPrecondition(
                channel=receipt.channel,
                evidence_sha256=(
                    production_channel_precondition_receipt_sha256(receipt)
                ),
            )
            for receipt in receipts
        ),
    )
    validate_production_workload_release(ready, release)

    if (
        _stable_regular_bytes(
            ready_path,
            "workload-ready",
            expected_mode=0o600,
        )
        != ready_payload
        or _stable_regular_bytes(manifest_path, "compatibility manifest")
        != manifest_payload
    ):
        raise ProductionWorkloadReleaseCoordinatorError(
            "release inputs changed before publication"
        )
    for receipt in receipts:
        _verify_artifacts(root, receipt)
        receipt_path = preconditions_root / f"{receipt.channel.value}.json"
        if (
            read_production_channel_precondition_receipt(receipt_path)
            != receipt
            or _stable_regular_bytes(
                receipt_path,
                "precondition receipt",
                expected_mode=0o600,
            )
            != encode_production_channel_precondition_receipt(receipt)
        ):
            raise ProductionWorkloadReleaseCoordinatorError(
                "precondition receipt changed before publication"
            )
    release_path = root / "workload-release.json"
    write_production_workload_release(release_path, release)
    published = read_production_workload_release(release_path)
    validate_production_workload_release(ready, published)
    _publish_exchange_release(exchange_root, exchange_metadata, published)
    return published
