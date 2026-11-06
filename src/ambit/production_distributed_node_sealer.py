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
from .production_native_apptainer_observation import (
    ProductionNativeApptainerObservationError,
    decode_production_native_apptainer_invocation,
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


def _stable_payload(
    path: Path, label: str, trusted_uid: int
) -> tuple[bytes, str]:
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
        payload = bytearray()
        size = 0
        for block in iter(lambda: os.read(descriptor, 1024 * 1024), b""):
            digest.update(block)
            payload.extend(block)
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
    return bytes(payload), digest.hexdigest()


def _stable_digest(path: Path, label: str, trusted_uid: int) -> str:
    return _stable_payload(path, label, trusted_uid)[1]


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
    step_number: int = 0
    snapshot_packages: tuple[tuple[SensorChannel, Path], ...] = ()
    invocation_directory: Path | None = None
    expected_local_task_count: int | None = None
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
            or isinstance(self.step_number, bool)
            or not isinstance(self.step_number, int)
            or self.step_number < 0
            or (
                (self.invocation_directory is None)
                != (self.expected_local_task_count is None)
            )
            or (
                self.invocation_directory is not None
                and (
                    not isinstance(self.invocation_directory, Path)
                    or not self.invocation_directory.is_absolute()
                    or self.invocation_directory == Path("/")
                    or ".." in self.invocation_directory.parts
                    or isinstance(self.expected_local_task_count, bool)
                    or not isinstance(self.expected_local_task_count, int)
                    or self.expected_local_task_count < 1
                )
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
        executable_authority = results.executable_authority
        if executable_authority is None:
            failures.add("executable-authority-runtime-missing")
            executable_authority_observation = None
        else:
            if executable_authority.run_id != self.run_id:
                raise ProductionDistributedNodeSealerError(
                    "executable authority run identity disagrees"
                )
            if any(code != 0 for code in executable_authority.collector_exit_codes):
                failures.add("executable-authority-collector-failed")
            executable_authority_observation = {
                "collector_exit_codes": list(
                    executable_authority.collector_exit_codes
                ),
                "handoff_observations": (
                    executable_authority.handoff_observations
                ),
                "manifest_sha256": executable_authority.manifest_sha256,
                "output_directory": str(
                    executable_authority.output_directory
                ),
                "successful_exec_observations": (
                    executable_authority.successful_exec_observations
                ),
            }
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
        invocation_observations: list[dict[str, object]] = []
        if self.invocation_directory is not None:
            try:
                directory = self.invocation_directory.lstat()
                names = sorted(path.name for path in self.invocation_directory.iterdir())
            except OSError as exc:
                raise ProductionDistributedNodeSealerError(
                    "invocation observation directory is unavailable"
                ) from exc
            expected_names = [
                f"{self.node_name}.{local_task_id}.json"
                for local_task_id in range(self.expected_local_task_count or 0)
            ]
            if (
                stat.S_ISLNK(directory.st_mode)
                or not stat.S_ISDIR(directory.st_mode)
                or directory.st_uid != self.trusted_uid
                or stat.S_IMODE(directory.st_mode) != 0o700
                or names != expected_names
            ):
                raise ProductionDistributedNodeSealerError(
                    "invocation observation coverage is invalid"
                )
            for local_task_id, name in enumerate(expected_names):
                path = self.invocation_directory / name
                payload, digest = _stable_payload(
                    path, "invocation observation", self.trusted_uid
                )
                try:
                    observation = decode_production_native_apptainer_invocation(
                        payload
                    )
                except ProductionNativeApptainerObservationError as exc:
                    raise ProductionDistributedNodeSealerError(
                        "invocation observation is invalid"
                    ) from exc
                if (
                    observation.run_id != self.run_id
                    or observation.job_id != self.job_id
                    or observation.step_number != self.step_number
                    or observation.node_name != self.node_name
                    or observation.local_task_id != local_task_id
                ):
                    raise ProductionDistributedNodeSealerError(
                        "invocation observation identity disagrees"
                    )
                invocation_observations.append(
                    {
                        "apptainer_sha256": observation.apptainer_sha256,
                        "global_task_id": observation.global_task_id,
                        "image_sha256": observation.image_sha256,
                        "local_task_id": observation.local_task_id,
                        "path": str(path),
                        "sha256": digest,
                        "task_pid": observation.task_pid,
                        "workload_argv_sha256": (
                            observation.workload_argv_sha256
                        ),
                    }
                )
        manifest = {
            "channel_preconditions": preconditions,
            "event_streams": streams,
            "failure_codes": list(failure_codes),
            "job_id": self.job_id,
            "node_name": self.node_name,
            "run_id": self.run_id,
            "schema_version": "ambit.production-distributed-node-evidence/v0.5",
        }
        if snapshot_observations:
            manifest["snapshot_observations"] = snapshot_observations
        if invocation_observations:
            manifest["invocation_observations"] = invocation_observations
        if executable_authority_observation is not None:
            manifest["executable_authority_observation"] = (
                executable_authority_observation
            )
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
