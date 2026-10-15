"""Materialize exact compatibility-bound controls for one production run."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .schemas.sensor_bundle import SensorChannel
from .storage.json_compatibility_manifest import (
    CompatibilityManifestDecodeError,
    decode_compatibility_manifest,
)
from .storage.json_credential_context_configuration import (
    CredentialClassificationManifestDecodeError,
    decode_credential_classification_manifest,
)


_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_MAX_CONTROL_BYTES = 64 * 1024 * 1024


class ProductionSevenChannelControlsError(ValueError):
    """Raised before an incomplete or substituted control set is published."""


@dataclass(frozen=True)
class ProductionSevenChannelControlSources:
    """Exact source documents in the frozen channel order."""

    channels: tuple[tuple[SensorChannel, Path, Path], ...]
    credential_classification: Path

    def __post_init__(self) -> None:
        if (
            not isinstance(self.channels, tuple)
            or len(self.channels) != len(tuple(SensorChannel))
            or tuple(
                item[0]
                for item in self.channels
                if isinstance(item, tuple) and len(item) == 3
            )
            != tuple(SensorChannel)
            or any(
                not isinstance(item, tuple)
                or len(item) != 3
                or not isinstance(item[0], SensorChannel)
                or not isinstance(item[1], Path)
                or not isinstance(item[2], Path)
                or not item[1].is_absolute()
                or not item[2].is_absolute()
                or item[1] == Path("/")
                or item[2] == Path("/")
                or ".." in item[1].parts
                or ".." in item[2].parts
                for item in self.channels
            )
            or not isinstance(self.credential_classification, Path)
            or not self.credential_classification.is_absolute()
            or self.credential_classification == Path("/")
            or ".." in self.credential_classification.parts
        ):
            raise ProductionSevenChannelControlsError(
                "control sources are incomplete or reordered"
            )


@dataclass(frozen=True)
class ProductionSevenChannelControls:
    """Published run-relative control paths in frozen channel order."""

    channels: tuple[tuple[SensorChannel, Path, Path], ...]
    credential_classification: Path


def _private_root(path: Path) -> None:
    try:
        metadata = path.lstat()
    except OSError as exc:
        raise ProductionSevenChannelControlsError(
            "coordination root is unavailable"
        ) from exc
    if (
        not path.is_absolute()
        or path == Path("/")
        or ".." in path.parts
        or stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or stat.S_IMODE(metadata.st_mode) != 0o700
    ):
        raise ProductionSevenChannelControlsError(
            "coordination root must be a private real directory"
        )


def _stable(path: Path, label: str) -> bytes:
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_size < 1
            or before.st_size > _MAX_CONTROL_BYTES
        ):
            raise OSError("unsafe")
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionSevenChannelControlsError(
            f"{label} is unavailable or unsafe"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda item: (
        item.st_dev,
        item.st_ino,
        item.st_size,
        item.st_mtime_ns,
        item.st_ctime_ns,
        item.st_mode,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise ProductionSevenChannelControlsError(f"{label} changed while read")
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
        offset = 0
        while offset < len(payload):
            written = os.write(descriptor, payload[offset:])
            if written < 1:
                raise OSError("short write")
            offset += written
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _credential_digest(configuration: bytes) -> str:
    try:
        document = json.loads(configuration)
        value = document["classification_manifest_sha256"]
    except (KeyError, TypeError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProductionSevenChannelControlsError(
            "credential configuration is invalid"
        ) from exc
    if not isinstance(value, str) or _DIGEST.fullmatch(value) is None:
        raise ProductionSevenChannelControlsError(
            "credential configuration is invalid"
        )
    return value


def materialize_production_seven_channel_controls(
    *,
    coordination_root: Path,
    compatibility_manifest_path: Path,
    expected_compatibility_manifest_sha256: str,
    sources: ProductionSevenChannelControlSources,
) -> ProductionSevenChannelControls:
    """Copy one exact control set only after complete compatibility replay."""

    root = Path(coordination_root)
    _private_root(root)
    if (
        not isinstance(compatibility_manifest_path, Path)
        or not compatibility_manifest_path.is_absolute()
        or not isinstance(expected_compatibility_manifest_sha256, str)
        or _DIGEST.fullmatch(expected_compatibility_manifest_sha256) is None
        or not isinstance(sources, ProductionSevenChannelControlSources)
    ):
        raise ProductionSevenChannelControlsError(
            "control materialization inputs are invalid"
        )
    destination = root / "controls"
    if destination.exists() or destination.is_symlink():
        raise ProductionSevenChannelControlsError(
            "production controls already exists"
        )
    manifest_payload = _stable(
        compatibility_manifest_path, "compatibility manifest"
    )
    if hashlib.sha256(manifest_payload).hexdigest() != (
        expected_compatibility_manifest_sha256
    ):
        raise ProductionSevenChannelControlsError(
            "compatibility manifest digest disagrees"
        )
    try:
        compatibility = decode_compatibility_manifest(manifest_payload)
    except CompatibilityManifestDecodeError as exc:
        raise ProductionSevenChannelControlsError(
            "compatibility manifest is invalid"
        ) from exc
    admitted = {item.channel: item for item in compatibility.channels}
    payloads: dict[SensorChannel, tuple[bytes, bytes]] = {}
    for channel, configuration_path, implementation_path in sources.channels:
        configuration = _stable(
            configuration_path, f"{channel.value} configuration"
        )
        implementation = _stable(
            implementation_path, f"{channel.value} implementation"
        )
        if hashlib.sha256(configuration).hexdigest() != admitted[
            channel
        ].configuration_sha256:
            raise ProductionSevenChannelControlsError(
                f"{channel.value} configuration digest disagrees"
            )
        if hashlib.sha256(implementation).hexdigest() != admitted[
            channel
        ].implementation_sha256:
            raise ProductionSevenChannelControlsError(
                f"{channel.value} implementation digest disagrees"
            )
        payloads[channel] = (configuration, implementation)
    classification = _stable(
        sources.credential_classification,
        "credential classification",
    )
    try:
        decode_credential_classification_manifest(classification)
    except CredentialClassificationManifestDecodeError as exc:
        raise ProductionSevenChannelControlsError(
            "credential classification is invalid"
        ) from exc
    credential_configuration = payloads[SensorChannel.CREDENTIAL_CONTEXT][0]
    if hashlib.sha256(classification).hexdigest() != _credential_digest(
        credential_configuration
    ):
        raise ProductionSevenChannelControlsError(
            "credential classification digest disagrees"
        )

    staging = Path(tempfile.mkdtemp(dir=root, prefix=".controls."))
    try:
        staging.chmod(0o700)
        published: list[tuple[SensorChannel, Path, Path]] = []
        for channel in SensorChannel:
            channel_root = staging / channel.value
            channel_root.mkdir(mode=0o700)
            configuration = channel_root / "configuration.json"
            implementation = channel_root / "implementation.json"
            _write(configuration, payloads[channel][0])
            _write(implementation, payloads[channel][1])
            published.append((channel, configuration, implementation))
        classification_path = (
            staging / SensorChannel.CREDENTIAL_CONTEXT.value / "classification.json"
        )
        _write(classification_path, classification)
        staging.rename(destination)
    except BaseException:
        if staging.exists():
            shutil.rmtree(staging)
        raise
    return ProductionSevenChannelControls(
        channels=tuple(
            (
                channel,
                destination / channel.value / configuration.name,
                destination / channel.value / implementation.name,
            )
            for channel, configuration, implementation in published
        ),
        credential_classification=(
            destination
            / SensorChannel.CREDENTIAL_CONTEXT.value
            / classification_path.name
        ),
    )
