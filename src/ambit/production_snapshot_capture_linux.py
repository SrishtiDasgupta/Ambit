"""Capture live credential and accelerator snapshots for production release."""

from __future__ import annotations

import re
import stat
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Callable, Iterator

from .credential_context_capture_run import (
    CredentialContextCaptureRunError,
    materialize_credential_context_capture,
    verify_credential_context_capture,
)
from .credential_context_linux import (
    CredentialContextLinuxError,
    observe_credential_subject_identity,
)
from .device_accelerator_capture_run import (
    DeviceAcceleratorCaptureRunError,
    DeviceCommandResult,
    materialize_device_accelerator_capture,
    verify_device_accelerator_capture,
)
from .device_accelerator_linux import AcceleratorDeviceCandidate
from .production_snapshot_precondition import (
    ProductionSnapshotPreconditionActivation,
)
from .schemas.credential_context import CredentialSubjectIdentity
from .schemas.production_runtime_subject import ProductionRuntimeSubject
from .schemas.production_workload_barrier import ProductionWorkloadReady
from .schemas.sensor_bundle import SensorChannel


_DIGEST = re.compile(r"^[0-9a-f]{64}$")


class ProductionSnapshotCaptureLinuxError(RuntimeError):
    """Raised when live snapshot capture cannot bind the ready subject."""


def _relative(value: object, field: str) -> str:
    path = PurePosixPath(value) if isinstance(value, str) else None
    if (
        path is None
        or path.is_absolute()
        or not path.parts
        or ".." in path.parts
        or path.as_posix() != value
    ):
        raise ProductionSnapshotCaptureLinuxError(f"{field} is invalid")
    return value


def _absolute(value: object, field: str) -> Path:
    path = Path(value) if isinstance(value, (str, Path)) else None
    if (
        path is None
        or not path.is_absolute()
        or path == Path("/")
        or ".." in path.parts
        or str(path) != str(value)
    ):
        raise ProductionSnapshotCaptureLinuxError(f"{field} is invalid")
    return path


@dataclass(frozen=True)
class ProductionSnapshotCaptureConfiguration:
    """Frozen paths and runtime identity for both production snapshots."""

    coordination_root: Path
    credential_capture_relative_path: str
    credential_classification_relative_path: str
    credential_configuration_relative_path: str
    credential_implementation_relative_path: str
    device_capture_relative_path: str
    device_configuration_relative_path: str
    device_implementation_relative_path: str
    scontrol_path: Path
    scontrol_sha256: str
    credential_proc_root: Path = Path("/proc")
    device_timeout_seconds: int = 10

    def __post_init__(self) -> None:
        _absolute(self.coordination_root, "coordination root")
        _absolute(self.scontrol_path, "scontrol path")
        _absolute(self.credential_proc_root, "credential proc root")
        relative_values = tuple(
            _relative(getattr(self, field), field)
            for field in (
                "credential_capture_relative_path",
                "credential_classification_relative_path",
                "credential_configuration_relative_path",
                "credential_implementation_relative_path",
                "device_capture_relative_path",
                "device_configuration_relative_path",
                "device_implementation_relative_path",
            )
        )
        if self.credential_capture_relative_path == self.device_capture_relative_path:
            raise ProductionSnapshotCaptureLinuxError(
                "snapshot capture paths must be distinct"
            )
        if (
            not isinstance(self.scontrol_sha256, str)
            or _DIGEST.fullmatch(self.scontrol_sha256) is None
        ):
            raise ProductionSnapshotCaptureLinuxError(
                "scontrol digest is invalid"
            )
        if (
            isinstance(self.device_timeout_seconds, bool)
            or not isinstance(self.device_timeout_seconds, int)
            or not 1 <= self.device_timeout_seconds <= 3600
        ):
            raise ProductionSnapshotCaptureLinuxError(
                "device timeout is invalid"
            )
        del relative_values


@dataclass(frozen=True)
class ProductionSnapshotActivations:
    """Credential then device activations in frozen release order."""

    credential: ProductionSnapshotPreconditionActivation
    device: ProductionSnapshotPreconditionActivation

    def __iter__(self) -> Iterator[ProductionSnapshotPreconditionActivation]:
        return iter((self.credential, self.device))


SubjectObserver = Callable[
    [ProductionRuntimeSubject], CredentialSubjectIdentity
]
CommandRunner = Callable[[tuple[str, ...], int], DeviceCommandResult]
CgroupPathObserver = Callable[[int, int], str]
CandidateObserver = Callable[[], tuple[AcceleratorDeviceCandidate, ...]]


def _default_subject_observer(
    subject: ProductionRuntimeSubject,
) -> CredentialSubjectIdentity:
    return observe_credential_subject_identity(
        pid=subject.pid,
        cgroup_id=subject.cgroup_id,
    )


def _private_root(path: Path) -> None:
    try:
        metadata = path.lstat()
    except OSError as exc:
        raise ProductionSnapshotCaptureLinuxError(
            "coordination root is unavailable"
        ) from exc
    if (
        stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or stat.S_IMODE(metadata.st_mode) != 0o700
    ):
        raise ProductionSnapshotCaptureLinuxError(
            "coordination root must be a private real directory"
        )


def _existing_relative(root: Path, relative: str, *, directory: bool) -> Path:
    current = root
    for index, part in enumerate(PurePosixPath(relative).parts):
        current /= part
        try:
            metadata = current.lstat()
        except OSError as exc:
            raise ProductionSnapshotCaptureLinuxError(
                "snapshot input path is unavailable"
            ) from exc
        final = index == len(PurePosixPath(relative).parts) - 1
        expected_directory = directory if final else True
        if stat.S_ISLNK(metadata.st_mode) or (
            expected_directory and not stat.S_ISDIR(metadata.st_mode)
        ) or (not expected_directory and not stat.S_ISREG(metadata.st_mode)):
            raise ProductionSnapshotCaptureLinuxError(
                "snapshot input path is unsafe"
            )
    return current


def _prepare_destination(root: Path, relative: str) -> Path:
    parts = PurePosixPath(relative).parts
    current = root
    for part in parts[:-1]:
        current /= part
        try:
            metadata = current.lstat()
        except FileNotFoundError:
            try:
                current.mkdir(mode=0o700)
                metadata = current.lstat()
            except OSError as exc:
                raise ProductionSnapshotCaptureLinuxError(
                    "snapshot parent cannot be created"
                ) from exc
        except OSError as exc:
            raise ProductionSnapshotCaptureLinuxError(
                "snapshot parent is unavailable"
            ) from exc
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
            raise ProductionSnapshotCaptureLinuxError(
                "snapshot parent is unsafe"
            )
    destination = current / parts[-1]
    if destination.exists() or destination.is_symlink():
        raise ProductionSnapshotCaptureLinuxError(
            "snapshot destination already exists"
        )
    partial = destination.with_name(f"{destination.name}.partial")
    if partial.exists() or partial.is_symlink():
        raise ProductionSnapshotCaptureLinuxError(
            "snapshot partial destination already exists"
        )
    return destination


def _subject_matches(
    observed: CredentialSubjectIdentity,
    expected: ProductionRuntimeSubject,
) -> bool:
    return (
        expected.pid == expected.tgid
        and observed.boot_id == expected.boot_id
        and observed.tgid == expected.tgid
        and observed.process_start_ticks == expected.process_start_ticks
        and observed.cgroup_id == expected.cgroup_id
        and observed.process_lifetime_identity
        == expected.process_lifetime_identity
    )


def _ready_subject_cgroup_path(
    *, ready: ProductionWorkloadReady, job_id: int, cgroup_id: int
) -> str:
    subject = ready.subject
    path = PurePosixPath(subject.cgroup_path)
    marker = f"job_{subject.job_id}"
    if (
        job_id != subject.job_id
        or cgroup_id != subject.cgroup_id
        or path.parts.count(marker) != 1
    ):
        raise ProductionSnapshotCaptureLinuxError(
            "device snapshot cgroup disagrees with ready subject"
        )
    return path.as_posix()


def capture_production_snapshot_activations(
    *,
    configuration: ProductionSnapshotCaptureConfiguration,
    ready: ProductionWorkloadReady,
    subject_observer: SubjectObserver = _default_subject_observer,
    command_runner: CommandRunner | None = None,
    cgroup_path_observer: CgroupPathObserver | None = None,
    candidate_observer: CandidateObserver | None = None,
) -> ProductionSnapshotActivations:
    """Capture, replay, and bind both live snapshots before release."""

    if (
        not isinstance(configuration, ProductionSnapshotCaptureConfiguration)
        or not isinstance(ready, ProductionWorkloadReady)
        or not callable(subject_observer)
        or (command_runner is not None and not callable(command_runner))
        or (cgroup_path_observer is not None and not callable(cgroup_path_observer))
        or (candidate_observer is not None and not callable(candidate_observer))
    ):
        raise ProductionSnapshotCaptureLinuxError(
            "snapshot capture inputs are invalid"
        )
    root = configuration.coordination_root
    _private_root(root)
    classification = _existing_relative(
        root,
        configuration.credential_classification_relative_path,
        directory=False,
    )
    try:
        observed_subject = subject_observer(ready.subject)
    except (CredentialContextLinuxError, OSError, ValueError) as exc:
        raise ProductionSnapshotCaptureLinuxError(
            "ready subject observation failed"
        ) from exc
    if (
        not isinstance(observed_subject, CredentialSubjectIdentity)
        or not _subject_matches(observed_subject, ready.subject)
    ):
        raise ProductionSnapshotCaptureLinuxError(
            "reobserved subject disagrees with workload readiness"
        )
    credential_destination = _prepare_destination(
        root, configuration.credential_capture_relative_path
    )
    device_destination = _prepare_destination(
        root, configuration.device_capture_relative_path
    )
    try:
        materialize_credential_context_capture(
            run_id=ready.run_id,
            cluster_name=ready.subject.cluster_name,
            node_name=ready.subject.node_name,
            snapshot_sequence=1,
            subject=observed_subject,
            classification_manifest_path=classification,
            destination=credential_destination,
            proc_root=configuration.credential_proc_root,
        )
        verify_credential_context_capture(credential_destination)
    except (
        CredentialContextCaptureRunError,
        CredentialContextLinuxError,
        FileExistsError,
    ) as exc:
        raise ProductionSnapshotCaptureLinuxError(
            "credential snapshot capture failed"
        ) from exc
    device_arguments: dict[str, object] = {
        "run_id": ready.run_id,
        "cluster_name": ready.subject.cluster_name,
        "node_name": ready.subject.node_name,
        "job_id": ready.subject.job_id,
        "destination": device_destination,
        "scontrol_path": configuration.scontrol_path,
        "scontrol_sha256": configuration.scontrol_sha256,
        "subject_observer": lambda: observed_subject,
        "cgroup_path_observer": (
            cgroup_path_observer
            if cgroup_path_observer is not None
            else lambda job_id, cgroup_id: _ready_subject_cgroup_path(
                ready=ready,
                job_id=job_id,
                cgroup_id=cgroup_id,
            )
        ),
        "timeout_seconds": configuration.device_timeout_seconds,
    }
    if command_runner is not None:
        device_arguments["command_runner"] = command_runner
    if candidate_observer is not None:
        device_arguments["candidate_observer"] = candidate_observer
    try:
        materialize_device_accelerator_capture(**device_arguments)
        verify_device_accelerator_capture(device_destination)
    except (DeviceAcceleratorCaptureRunError, FileExistsError) as exc:
        raise ProductionSnapshotCaptureLinuxError(
            "device snapshot capture failed"
        ) from exc
    try:
        after_subject = subject_observer(ready.subject)
    except (CredentialContextLinuxError, OSError, ValueError) as exc:
        raise ProductionSnapshotCaptureLinuxError(
            "ready subject reobservation failed after snapshot capture"
        ) from exc
    if after_subject != observed_subject:
        raise ProductionSnapshotCaptureLinuxError(
            "ready subject changed during snapshot capture"
        )
    return ProductionSnapshotActivations(
        credential=ProductionSnapshotPreconditionActivation(
            channel=SensorChannel.CREDENTIAL_CONTEXT,
            capture_relative_path=(
                configuration.credential_capture_relative_path
            ),
            configuration_relative_path=(
                configuration.credential_configuration_relative_path
            ),
            implementation_manifest_relative_path=(
                configuration.credential_implementation_relative_path
            ),
        ),
        device=ProductionSnapshotPreconditionActivation(
            channel=SensorChannel.DEVICE_ACCELERATOR,
            capture_relative_path=configuration.device_capture_relative_path,
            configuration_relative_path=(
                configuration.device_configuration_relative_path
            ),
            implementation_manifest_relative_path=(
                configuration.device_implementation_relative_path
            ),
        ),
    )
