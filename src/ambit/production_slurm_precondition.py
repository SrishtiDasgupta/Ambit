"""Live Slurm job/step verification for the production release barrier."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Callable

from .production_workload_release_coordinator import (
    ProductionPreconditionVerificationContext,
)
from .schemas.production_channel_precondition import (
    ProductionChannelPreconditionArtifact,
    ProductionChannelPreconditionKind,
    ProductionChannelPreconditionReceipt,
)
from .schemas.sensor_bundle import SensorChannel
from .schemas.slurm_snapshot import SlurmSnapshotKind, SlurmSnapshotRequest
from .slurm_channel_qualification_binding import slurm_channel_configuration_v01
from .slurm_snapshot_collector import (
    SlurmCommandResult,
    SlurmCommandRunner,
    SlurmSnapshotCollectorConfiguration,
    collect_slurm_snapshot,
)
from .slurm_snapshot_normalizer import normalize_slurm_snapshot
from .storage.json_slurm_normalization import write_slurm_normalized_snapshot
from .storage.json_slurm_snapshot import read_slurm_snapshot_result


PRODUCTION_SLURM_ACTIVE_SCHEMA_V01 = "ambit.production-slurm-active/v0.1"
_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_MAX_FILE_BYTES = 64 * 1024 * 1024


class ProductionSlurmPreconditionError(ValueError):
    """Raised when the ready subject is not the live scheduled job/step."""


@dataclass(frozen=True)
class ProductionSlurmPreconditionActivation:
    """Pinned controls and command identity for one live Slurm observation."""

    live_relative_path: str
    configuration_relative_path: str
    implementation_manifest_relative_path: str
    scontrol_path: Path
    scontrol_sha256: str
    collector_host: str
    timeout_seconds: int

    def __post_init__(self) -> None:
        for field in (
            "live_relative_path",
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
                raise ProductionSlurmPreconditionError(f"{field} is invalid")
        if (
            not isinstance(self.scontrol_path, Path)
            or not self.scontrol_path.is_absolute()
        ):
            raise ProductionSlurmPreconditionError("scontrol path is invalid")
        if (
            not isinstance(self.scontrol_sha256, str)
            or _DIGEST.fullmatch(self.scontrol_sha256) is None
        ):
            raise ProductionSlurmPreconditionError("scontrol digest is invalid")
        if not isinstance(self.collector_host, str) or not self.collector_host:
            raise ProductionSlurmPreconditionError("collector host is invalid")
        if (
            isinstance(self.timeout_seconds, bool)
            or not isinstance(self.timeout_seconds, int)
            or self.timeout_seconds < 1
        ):
            raise ProductionSlurmPreconditionError("timeout is invalid")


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


def _stable_bytes(path: Path, label: str, *, allow_empty: bool = False) -> bytes:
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
        raise ProductionSlurmPreconditionError(
            f"{label} is unavailable or unsafe"
        ) from exc
    identity = lambda item: (
        item.st_dev,
        item.st_ino,
        item.st_size,
        item.st_mtime_ns,
        item.st_ctime_ns,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise ProductionSlurmPreconditionError(f"{label} changed while read")
    return payload


def _relative_file(root: Path, relative_path: str) -> Path:
    current = root
    parts = PurePosixPath(relative_path).parts
    for part in parts[:-1]:
        current /= part
        try:
            metadata = current.lstat()
        except OSError as exc:
            raise ProductionSlurmPreconditionError(
                "Slurm control path is unavailable"
            ) from exc
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
            raise ProductionSlurmPreconditionError("Slurm control path is unsafe")
    return root.joinpath(*parts)


def _create_private_directory(root: Path, relative_path: str) -> Path:
    current = root
    parts = PurePosixPath(relative_path).parts
    for index, part in enumerate(parts):
        current /= part
        final = index == len(parts) - 1
        try:
            metadata = current.lstat()
        except FileNotFoundError:
            try:
                current.mkdir(mode=0o700)
                metadata = current.lstat()
            except OSError as exc:
                raise ProductionSlurmPreconditionError(
                    "cannot create live Slurm evidence directory"
                ) from exc
        except OSError as exc:
            raise ProductionSlurmPreconditionError(
                "live Slurm evidence path is unavailable"
            ) from exc
        else:
            if final:
                raise ProductionSlurmPreconditionError(
                    "live Slurm evidence directory already exists"
                )
        if (
            stat.S_ISLNK(metadata.st_mode)
            or not stat.S_ISDIR(metadata.st_mode)
            or stat.S_IMODE(metadata.st_mode) != 0o700
        ):
            raise ProductionSlurmPreconditionError(
                "live Slurm evidence path is unsafe"
            )
    return current


def _implementation(payload: bytes, expected_sha256: str) -> None:
    if hashlib.sha256(payload).hexdigest() != expected_sha256:
        raise ProductionSlurmPreconditionError(
            "Slurm implementation disagrees with compatibility epoch"
        )
    try:
        document = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProductionSlurmPreconditionError("Slurm implementation is invalid") from exc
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
        or "reconciliation-runner" not in {item["role"] for item in components}
    ):
        raise ProductionSlurmPreconditionError("Slurm implementation is invalid")


def _default_runner(
    argv: tuple[str, ...], timeout_seconds: int
) -> SlurmCommandResult:
    try:
        completed = subprocess.run(
            argv,
            check=False,
            capture_output=True,
            timeout=timeout_seconds,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ProductionSlurmPreconditionError("scontrol execution failed") from exc
    return SlurmCommandResult(completed.returncode, completed.stdout, completed.stderr)


def _require_white_lion_job_step_cgroup(
    cgroup_path: str,
    *,
    job_id: int,
    step_component: str,
) -> None:
    try:
        parts = PurePosixPath(cgroup_path).parts
        job_index = parts.index(f"job_{job_id}")
    except (TypeError, ValueError) as exc:
        raise ProductionSlurmPreconditionError(
            "subject cgroup does not bind the live Slurm job and step"
        ) from exc
    if (
        not cgroup_path.startswith("/")
        or job_index + 1 >= len(parts)
        or parts[job_index + 1] != f"step_{step_component}"
    ):
        raise ProductionSlurmPreconditionError(
            "subject cgroup does not bind the live Slurm job and step"
        )


def _write_once(path: Path, payload: bytes) -> None:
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


def _files(root: Path, relative_root: str) -> tuple[tuple[str, bytes], ...]:
    result: list[tuple[str, bytes]] = []
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        metadata = path.lstat()
        if stat.S_ISLNK(metadata.st_mode):
            raise ProductionSlurmPreconditionError("Slurm evidence contains a symlink")
        if stat.S_ISDIR(metadata.st_mode):
            if stat.S_IMODE(metadata.st_mode) != 0o700:
                raise ProductionSlurmPreconditionError(
                    "Slurm evidence directory has an unsafe mode"
                )
            continue
        result.append(
            (f"{relative_root}/{relative}", _stable_bytes(path, "Slurm evidence", allow_empty=True))
        )
    if not result:
        raise ProductionSlurmPreconditionError("Slurm evidence is empty")
    return tuple(result)


@dataclass(frozen=True)
class ProductionSlurmPreconditionVerifier:
    """Collect and validate live Slurm state for the exact ready subject."""

    activation: ProductionSlurmPreconditionActivation
    implementation_sha256: str
    runner: SlurmCommandRunner = _default_runner
    clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)
    channel: SensorChannel = SensorChannel.SLURM

    def __post_init__(self) -> None:
        if (
            not isinstance(self.activation, ProductionSlurmPreconditionActivation)
            or not isinstance(self.implementation_sha256, str)
            or _DIGEST.fullmatch(self.implementation_sha256) is None
            or not callable(self.runner)
            or not callable(self.clock)
        ):
            raise ProductionSlurmPreconditionError("Slurm verifier is invalid")

    def verify(
        self, context: ProductionPreconditionVerificationContext
    ) -> ProductionChannelPreconditionReceipt:
        activation = self.activation
        admitted = context.compatibility_manifest.channel_by_name[self.channel]
        configuration_path = _relative_file(
            context.coordination_root, activation.configuration_relative_path
        )
        implementation_path = _relative_file(
            context.coordination_root,
            activation.implementation_manifest_relative_path,
        )
        configuration = _stable_bytes(configuration_path, "Slurm configuration")
        implementation = _stable_bytes(implementation_path, "Slurm implementation")
        expected_configuration = slurm_channel_configuration_v01()
        if (
            configuration != expected_configuration
            or hashlib.sha256(configuration).hexdigest()
            != admitted.configuration_sha256
        ):
            raise ProductionSlurmPreconditionError(
                "Slurm configuration disagrees with compatibility epoch"
            )
        _implementation(implementation, admitted.implementation_sha256)

        executable_before = _stable_bytes(activation.scontrol_path, "scontrol")
        if (
            stat.S_IMODE(activation.scontrol_path.lstat().st_mode) & 0o111 == 0
            or hashlib.sha256(executable_before).hexdigest()
            != activation.scontrol_sha256
        ):
            raise ProductionSlurmPreconditionError("scontrol identity disagrees")
        subject = context.ready.subject
        if activation.collector_host != subject.node_name:
            raise ProductionSlurmPreconditionError(
                "Slurm collector host disagrees with subject node"
            )
        step_component = subject.step_id[len(f"{subject.job_id}.") :]
        _require_white_lion_job_step_cgroup(
            subject.cgroup_path,
            job_id=subject.job_id,
            step_component=step_component,
        )
        live_path = _create_private_directory(
            context.coordination_root, activation.live_relative_path
        )
        collector = SlurmSnapshotCollectorConfiguration(
            scontrol_path=activation.scontrol_path,
            sacct_path=activation.scontrol_path,
            slurm_version=context.compatibility_manifest.slurm_version,
            collector_host=activation.collector_host,
            timeout_seconds=activation.timeout_seconds,
        )
        try:
            job_path = collect_slurm_snapshot(
                root=live_path,
                request=SlurmSnapshotRequest(
                    snapshot_id="live-job",
                    run_id=context.ready.run_id,
                    kind=SlurmSnapshotKind.LIVE_JOB,
                    cluster_name=subject.cluster_name,
                    job_id=subject.job_id,
                ),
                configuration=collector,
                runner=self.runner,
                clock=self.clock,
            )
            step_path = collect_slurm_snapshot(
                root=live_path,
                request=SlurmSnapshotRequest(
                    snapshot_id="live-step",
                    run_id=context.ready.run_id,
                    kind=SlurmSnapshotKind.LIVE_STEP,
                    cluster_name=subject.cluster_name,
                    job_id=subject.job_id,
                    step_id=step_component,
                ),
                configuration=collector,
                runner=self.runner,
                clock=self.clock,
            )
            normalized_at = self.clock()
            job = normalize_slurm_snapshot(job_path, normalized_at_utc=normalized_at)
            step = normalize_slurm_snapshot(step_path, normalized_at_utc=normalized_at)
            job_source = read_slurm_snapshot_result(job_path / "snapshot.json")
            step_source = read_slurm_snapshot_result(step_path / "snapshot.json")
        except Exception as exc:
            raise ProductionSlurmPreconditionError(
                "live Slurm collection or normalization failed"
            ) from exc
        if (
            job_source.started_at_utc < context.ready.created_at_utc
            or step_source.started_at_utc < context.ready.created_at_utc
            or job_source.finished_at_utc > normalized_at
            or step_source.finished_at_utc > normalized_at
        ):
            raise ProductionSlurmPreconditionError(
                "live Slurm source time is outside the release interval"
            )
        if (
            job.run_id != context.ready.run_id
            or job.job is None
            or job.job.identity.locator.cluster_name != subject.cluster_name
            or job.job.identity.locator.job_id != subject.job_id
            or "RUNNING" not in job.job.native_states
            or job.job.node_expression != subject.node_name
            or job.job.batch_host != subject.node_name
        ):
            raise ProductionSlurmPreconditionError(
                "live Slurm job identity, state, or node disagrees"
            )
        observed_step = step.steps[0]
        if (
            step.run_id != context.ready.run_id
            or observed_step.parent_job_locator.cluster_name != subject.cluster_name
            or observed_step.parent_job_locator.job_id != subject.job_id
            or observed_step.step_id != subject.step_id
            or observed_step.step_component != step_component
            or "RUNNING" not in observed_step.native_states
            or observed_step.node_expression != subject.node_name
            or (
                observed_step.reported_srun_locator is not None
                and observed_step.reported_srun_locator.host != subject.node_name
            )
        ):
            raise ProductionSlurmPreconditionError(
                "live Slurm step identity, state, or node disagrees"
            )
        executable_after = _stable_bytes(activation.scontrol_path, "scontrol")
        if executable_after != executable_before:
            raise ProductionSlurmPreconditionError("scontrol changed during observation")
        write_slurm_normalized_snapshot(live_path / "live-job-normalized.json", job)
        write_slurm_normalized_snapshot(live_path / "live-step-normalized.json", step)
        now = self.clock()
        if (
            not isinstance(now, datetime)
            or now.tzinfo is None
            or now.utcoffset() != timezone.utc.utcoffset(now)
            or normalized_at < context.ready.created_at_utc
            or normalized_at > now
        ):
            raise ProductionSlurmPreconditionError(
                "live Slurm observation is outside the release interval"
            )
        _write_once(
            live_path / "active-observation.json",
            _canonical(
                {
                    "schema_version": PRODUCTION_SLURM_ACTIVE_SCHEMA_V01,
                    "run_id": context.ready.run_id,
                    "cluster_name": subject.cluster_name,
                    "job_id": subject.job_id,
                    "step_id": subject.step_id,
                    "node_name": subject.node_name,
                    "subject_sha256": context.subject_sha256,
                    "scontrol_sha256": activation.scontrol_sha256,
                    "observed_at_utc": now.isoformat().replace("+00:00", "Z"),
                }
            ),
        )
        evidence = _files(live_path, activation.live_relative_path)
        artifacts = [
            ProductionChannelPreconditionArtifact(
                artifact_id=f"slurm-live-{index:02d}",
                relative_path=relative,
                size_bytes=len(payload),
                sha256=hashlib.sha256(payload).hexdigest(),
            )
            for index, (relative, payload) in enumerate(evidence, start=1)
        ]
        for artifact_id, relative, payload in (
            ("slurm-configuration", activation.configuration_relative_path, configuration),
            (
                "slurm-implementation",
                activation.implementation_manifest_relative_path,
                implementation,
            ),
        ):
            artifacts.append(
                ProductionChannelPreconditionArtifact(
                    artifact_id=artifact_id,
                    relative_path=relative,
                    size_bytes=len(payload),
                    sha256=hashlib.sha256(payload).hexdigest(),
                )
            )
        return ProductionChannelPreconditionReceipt(
            run_id=context.ready.run_id,
            created_at_utc=now,
            channel=self.channel,
            kind=ProductionChannelPreconditionKind.SCHEDULER_STEP_OBSERVED,
            subject_sha256=context.subject_sha256,
            compatibility_epoch_id=context.compatibility_manifest.compatibility_epoch_id,
            compatibility_manifest_sha256=context.compatibility_manifest_sha256,
            channel_implementation_sha256=admitted.implementation_sha256,
            channel_configuration_sha256=admitted.configuration_sha256,
            qualification_evidence_sha256=admitted.qualification_evidence_sha256,
            verifier_implementation_sha256=self.implementation_sha256,
            artifacts=tuple(artifacts),
        )
