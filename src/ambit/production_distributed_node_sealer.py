"""Deterministically seal one node's distributed capture results."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from dataclasses import dataclass
from pathlib import Path

from .production_distributed_node_helper_linux import (
    ProductionDistributedNodeFinalization,
)
from .production_distributed_seven_channel_runtime import (
    ProductionDistributedEventStreamResults,
)
from .schemas.sensor_bundle import SensorChannel


class ProductionDistributedNodeSealerError(RuntimeError):
    """Raised when exact node evidence cannot be sealed write-once."""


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


def _stable_digest(path: Path, label: str, trusted_uid: int) -> str:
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
            or before.st_uid != trusted_uid
            or before.st_size < 1
            or before.st_size > 64 * 1024 * 1024
        ):
            raise OSError("unsafe")
        digest = hashlib.sha256()
        size = 0
        for block in iter(lambda: os.read(descriptor, 1024 * 1024), b""):
            digest.update(block)
            size += len(block)
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionDistributedNodeSealerError(
            f"{label} is unavailable or unsafe"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda value: (
        value.st_dev,
        value.st_ino,
        value.st_mode,
        value.st_size,
        value.st_mtime_ns,
        value.st_ctime_ns,
    )
    if identity(before) != identity(after) or size != before.st_size:
        raise ProductionDistributedNodeSealerError(
            f"{label} changed while hashed"
        )
    return digest.hexdigest()


def _write_once(path: Path, payload: bytes) -> None:
    if (
        not path.is_absolute()
        or path == Path("/")
        or ".." in path.parts
        or path.exists()
        or path.is_symlink()
    ):
        raise ProductionDistributedNodeSealerError(
            "node seal destination is unsafe or already exists"
        )
    try:
        parent = path.parent.lstat()
        if (
            stat.S_ISLNK(parent.st_mode)
            or not stat.S_ISDIR(parent.st_mode)
            or stat.S_IMODE(parent.st_mode) != 0o700
        ):
            raise OSError("unsafe parent")
        descriptor = os.open(
            path,
            os.O_WRONLY
            | os.O_CREAT
            | os.O_EXCL
            | getattr(os, "O_NOFOLLOW", 0),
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
    except OSError as exc:
        path.unlink(missing_ok=True)
        raise ProductionDistributedNodeSealerError(
            "cannot publish node seal"
        ) from exc


@dataclass(frozen=True)
class ProductionDistributedNodeSealer:
    """Seal node-local collector results separately from allocation outcome."""

    run_id: str
    job_id: int
    node_name: str
    destination: Path
    channel_preconditions: tuple[tuple[SensorChannel, Path], ...]
    snapshot_packages: tuple[tuple[SensorChannel, Path], ...] = ()
    trusted_uid: int = 0

    def __post_init__(self) -> None:
        if (
            not isinstance(self.run_id, str)
            or not self.run_id
            or not self.run_id.isascii()
            or any(character.isspace() for character in self.run_id)
            or isinstance(self.job_id, bool)
            or not isinstance(self.job_id, int)
            or self.job_id < 1
            or not isinstance(self.node_name, str)
            or not self.node_name
            or not self.node_name.isascii()
            or any(character.isspace() for character in self.node_name)
            or not isinstance(self.destination, Path)
            or not self.destination.is_absolute()
            or self.destination == Path("/")
            or ".." in self.destination.parts
            or not isinstance(self.channel_preconditions, tuple)
            or tuple(
                item[0]
                for item in self.channel_preconditions
                if isinstance(item, tuple) and len(item) == 2
            )
            != tuple(SensorChannel)
            or any(
                not isinstance(item[1], Path) or not item[1].is_absolute()
                for item in self.channel_preconditions
            )
            or not isinstance(self.snapshot_packages, tuple)
            or (
                self.snapshot_packages
                and tuple(item[0] for item in self.snapshot_packages)
                != (
                    SensorChannel.CREDENTIAL_CONTEXT,
                    SensorChannel.DEVICE_ACCELERATOR,
                )
            )
            or any(
                not isinstance(item, tuple)
                or len(item) != 2
                or not isinstance(item[1], Path)
                or not item[1].is_absolute()
                for item in self.snapshot_packages
            )
            or isinstance(self.trusted_uid, bool)
            or not isinstance(self.trusted_uid, int)
            or self.trusted_uid < 0
        ):
            raise ProductionDistributedNodeSealerError(
                "node sealer configuration is invalid"
            )

    def __call__(
        self, results: ProductionDistributedEventStreamResults
    ) -> ProductionDistributedNodeFinalization:
        if not isinstance(results, ProductionDistributedEventStreamResults):
            raise ProductionDistributedNodeSealerError(
                "node event-stream results are invalid"
            )
        try:
            metadata = self.destination.lstat()
        except OSError as exc:
            raise ProductionDistributedNodeSealerError(
                "node seal destination is unavailable"
            ) from exc
        if (
            stat.S_ISLNK(metadata.st_mode)
            or not stat.S_ISDIR(metadata.st_mode)
            or metadata.st_uid != self.trusted_uid
            or stat.S_IMODE(metadata.st_mode) != 0o700
        ):
            raise ProductionDistributedNodeSealerError(
                "node seal destination is unsafe"
            )
        failures = set(results.failure_codes)
        streams = []
        for channel, value in (
            (SensorChannel.PROCESS_LIFECYCLE, results.process),
            (SensorChannel.FILESYSTEM, results.filesystem),
        ):
            if value is None:
                failures.add(f"{channel.value}-runtime-missing")
                continue
            if value.run_id != self.run_id:
                raise ProductionDistributedNodeSealerError(
                    "event-stream run identity disagrees"
                )
            exit_codes = (
                [value.collector_exit_code]
                if hasattr(value, "collector_exit_code")
                else list(value.collector_exit_codes)
            )
            if any(code != 0 for code in exit_codes):
                failures.add(f"{channel.value}-collector-failed")
            streams.append(
                {
                    "channel": channel.value,
                    "collector_exit_codes": exit_codes,
                    "manifest_sha256": value.manifest_sha256,
                    "output_directory": str(value.output_directory),
                }
            )
        if not results.network:
            failures.add("network-service-runtime-missing")
        for local_task_id, value in (results.network or ()):
            if value.run_id != self.run_id:
                raise ProductionDistributedNodeSealerError(
                    "event-stream run identity disagrees"
                )
            exit_codes = list(value.collector_exit_codes)
            if any(code != 0 for code in exit_codes):
                failures.add("network-service-collector-failed")
            streams.append(
                {
                    "channel": SensorChannel.NETWORK_SERVICE.value,
                    "collector_exit_codes": exit_codes,
                    "local_task_id": local_task_id,
                    "manifest_sha256": value.manifest_sha256,
                    "output_directory": str(value.output_directory),
                }
            )
        preconditions = [
            {
                "channel": channel.value,
                "path": str(path),
                "sha256": _stable_digest(
                    path, channel.value, self.trusted_uid
                ),
            }
            for channel, path in self.channel_preconditions
        ]
        failure_codes = tuple(sorted(failures))
        snapshot_observations = [
            {
                "channel": channel.value,
                "package_directory": str(path),
                "manifest_sha256": _stable_digest(
                    path / "SHA256SUMS", channel.value, self.trusted_uid
                ),
            }
            for channel, path in self.snapshot_packages
        ]
        manifest = {
            "channel_preconditions": preconditions,
            "event_streams": streams,
            "failure_codes": list(failure_codes),
            "job_id": self.job_id,
            "node_name": self.node_name,
            "run_id": self.run_id,
            "schema_version": (
                "ambit.production-distributed-node-evidence/v0.3"
                if snapshot_observations
                else "ambit.production-distributed-node-evidence/v0.2"
            ),
        }
        if snapshot_observations:
            manifest["snapshot_observations"] = snapshot_observations
        manifest_path = self.destination / "node-evidence-manifest.json"
        manifest_payload = _canonical(manifest)
        manifest_sha256 = hashlib.sha256(manifest_payload).hexdigest()
        outcome_path = self.destination / "node-sensor-outcome.json"
        outcome_payload = _canonical(
            {
                "evidence_manifest_sha256": manifest_sha256,
                "failure_codes": list(failure_codes),
                "job_id": self.job_id,
                "node_name": self.node_name,
                "qualified": not failure_codes,
                "run_id": self.run_id,
                "schema_version": (
                    "ambit.production-distributed-node-outcome/v0.1"
                ),
            }
        )
        _write_once(manifest_path, manifest_payload)
        _write_once(outcome_path, outcome_payload)
        return ProductionDistributedNodeFinalization(
            evidence_manifest=manifest_path,
            sensor_bundle_outcome=outcome_path,
            qualified=not failure_codes,
            failure_codes=failure_codes,
        )
