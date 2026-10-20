"""Terminal ownership and sealing for released production event streams."""

from __future__ import annotations

import hashlib
import stat
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Callable, Protocol

from .filesystem_channel_capture_run import (
    FilesystemChannelCaptureRun,
    materialize_filesystem_channel_capture,
)
from .filesystem_channel_runtime import FilesystemChannelRuntimeResult
from .network_channel_capture_run import (
    NetworkChannelCaptureRun,
    materialize_network_channel_capture,
)
from .network_channel_runtime import NetworkChannelRuntimeResult
from .process_channel_capture_run import (
    ProcessChannelCaptureRun,
    materialize_process_channel_capture,
)
from .process_channel_runtime import ProcessChannelRuntimeResult
from .production_apptainer_launcher_linux import (
    terminate_production_apptainer_launch,
)
from .production_apptainer_capture_run import (
    ProductionApptainerCaptureRun,
    materialize_production_apptainer_capture,
)
from .production_seven_channel_lifecycle_linux import (
    ProductionSevenChannelReleasedWorkload,
)
from .production_slurm_terminal_handoff import (
    materialize_production_slurm_terminal_handoff,
)
from .schemas.production_slurm_terminal import ProductionSlurmTerminalHandoff
from .schemas.production_workload_execution import (
    ProductionWorkloadExecutionObservation,
    ProductionWorkloadTermination,
)
from .storage.json_production_workload_barrier import (
    encode_production_workload_release,
)
from .storage.json_production_workload_execution import (
    write_production_workload_execution_observation,
)


_MAX_FAILURE_DETAIL_CHARACTERS = 512


class ProductionEventStreamTerminalLinuxError(RuntimeError):
    """Raised after every possible terminal artifact has been retained."""

    def __init__(
        self,
        message: str,
        result: ProductionEventStreamTerminalResult,
    ) -> None:
        super().__init__(message)
        self.result = result


def _failure_detail(exc: Exception) -> str:
    """Return one bounded line suitable for trusted-launcher stderr."""

    detail = " ".join(str(exc).split()) or type(exc).__name__
    if len(detail) > _MAX_FAILURE_DETAIL_CHARACTERS:
        return detail[:_MAX_FAILURE_DETAIL_CHARACTERS] + "..."
    return detail


def _relative(value: object, field: str) -> str:
    path = PurePosixPath(value) if isinstance(value, str) else None
    if (
        path is None
        or path.is_absolute()
        or not path.parts
        or ".." in path.parts
        or path.as_posix() != value
    ):
        raise ValueError(f"{field} is invalid")
    return value


@dataclass(frozen=True)
class ProductionEventStreamTerminalConfiguration:
    """Run-relative terminal destinations and the bounded workload wait."""

    coordination_root: Path
    process_capture_relative_path: str
    filesystem_capture_relative_path: str
    network_capture_relative_path: str
    apptainer_capture_relative_path: str
    workload_observation_relative_path: str
    slurm_handoff_relative_path: str
    compatibility_manifest_path: Path
    workload_timeout_seconds: int

    def __post_init__(self) -> None:
        if (
            not isinstance(self.coordination_root, Path)
            or not self.coordination_root.is_absolute()
            or self.coordination_root == Path("/")
            or ".." in self.coordination_root.parts
        ):
            raise ValueError("coordination root is invalid")
        relatives = tuple(
            _relative(getattr(self, field), field)
            for field in (
                "process_capture_relative_path",
                "filesystem_capture_relative_path",
                "network_capture_relative_path",
                "apptainer_capture_relative_path",
                "workload_observation_relative_path",
                "slurm_handoff_relative_path",
            )
        )
        if len(set(relatives)) != len(relatives):
            raise ValueError("terminal destinations must be distinct")
        paths = tuple(PurePosixPath(value) for value in relatives)
        if any(
            left.parts == right.parts[: len(left.parts)]
            for left in paths
            for right in paths
            if left != right
        ):
            raise ValueError("terminal destinations must not overlap")
        if (
            not isinstance(self.compatibility_manifest_path, Path)
            or not self.compatibility_manifest_path.is_absolute()
            or self.compatibility_manifest_path == Path("/")
            or ".." in self.compatibility_manifest_path.parts
        ):
            raise ValueError("compatibility manifest path is invalid")
        if (
            isinstance(self.workload_timeout_seconds, bool)
            or not isinstance(self.workload_timeout_seconds, int)
            or not 1 <= self.workload_timeout_seconds <= 86_400
        ):
            raise ValueError("workload timeout is invalid")


@dataclass(frozen=True)
class ProductionEventStreamTerminalResult:
    """Separate command termination from each trace finalization result."""

    workload: ProductionWorkloadExecutionObservation
    process: ProcessChannelCaptureRun | None
    filesystem: FilesystemChannelCaptureRun | None
    network: NetworkChannelCaptureRun | None
    apptainer: ProductionApptainerCaptureRun | None
    slurm_handoff: ProductionSlurmTerminalHandoff | None
    failure_codes: tuple[str, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.workload, ProductionWorkloadExecutionObservation):
            raise TypeError("workload observation is invalid")
        if self.process is not None and not isinstance(
            self.process, ProcessChannelCaptureRun
        ):
            raise TypeError("process capture result is invalid")
        if self.filesystem is not None and not isinstance(
            self.filesystem, FilesystemChannelCaptureRun
        ):
            raise TypeError("filesystem capture result is invalid")
        if self.network is not None and not isinstance(
            self.network, NetworkChannelCaptureRun
        ):
            raise TypeError("network capture result is invalid")
        if self.apptainer is not None and not isinstance(
            self.apptainer, ProductionApptainerCaptureRun
        ):
            raise TypeError("Apptainer capture result is invalid")
        if self.slurm_handoff is not None and not isinstance(
            self.slurm_handoff, ProductionSlurmTerminalHandoff
        ):
            raise TypeError("Slurm terminal handoff is invalid")
        if (
            not isinstance(self.failure_codes, tuple)
            or tuple(sorted(set(self.failure_codes))) != self.failure_codes
        ):
            raise TypeError("failure codes must be unique and ordered")


ProcessMaterializer = Callable[[Path, Path], ProcessChannelCaptureRun]
FilesystemMaterializer = Callable[[Path, Path], FilesystemChannelCaptureRun]
NetworkMaterializer = Callable[[Path, Path], NetworkChannelCaptureRun]
class ApptainerMaterializer(Protocol):
    def __call__(
        self,
        *,
        coordination_root: Path,
        compatibility_manifest_path: Path,
        workload_observation_relative_path: str,
        destination: Path,
    ) -> ProductionApptainerCaptureRun: ...


class SlurmHandoffMaterializer(Protocol):
    def __call__(
        self,
        *,
        coordination_root: Path,
        compatibility_manifest_path: Path,
        workload_observation_relative_path: str,
        destination: Path,
    ) -> ProductionSlurmTerminalHandoff: ...


def _private_root(path: Path) -> None:
    try:
        metadata = path.lstat()
    except OSError as exc:
        raise ValueError("coordination root is unavailable") from exc
    if (
        stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or stat.S_IMODE(metadata.st_mode) != 0o700
    ):
        raise ValueError("coordination root must be a private real directory")


def _destination(root: Path, relative: str) -> Path:
    parts = PurePosixPath(relative).parts
    current = root
    for part in parts[:-1]:
        current /= part
        try:
            metadata = current.lstat()
        except FileNotFoundError:
            current.mkdir(mode=0o700)
            metadata = current.lstat()
        except OSError as exc:
            raise ValueError("terminal destination parent is unavailable") from exc
        if (
            stat.S_ISLNK(metadata.st_mode)
            or not stat.S_ISDIR(metadata.st_mode)
            or stat.S_IMODE(metadata.st_mode) != 0o700
        ):
            raise ValueError("terminal destination parent is unsafe")
    destination = current / parts[-1]
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    return destination


def _capture_agrees(
    value: object,
    expected_type: type,
    *,
    run_id: str,
    destination: Path,
) -> bool:
    return (
        isinstance(value, expected_type)
        and value.run_id == run_id
        and value.output_directory == destination
    )


def finalize_production_event_streams(
    *,
    configuration: ProductionEventStreamTerminalConfiguration,
    released: ProductionSevenChannelReleasedWorkload,
    process_materializer: ProcessMaterializer = materialize_process_channel_capture,
    filesystem_materializer: FilesystemMaterializer = (
        materialize_filesystem_channel_capture
    ),
    network_materializer: NetworkMaterializer = materialize_network_channel_capture,
    apptainer_materializer: ApptainerMaterializer = (
        materialize_production_apptainer_capture
    ),
    slurm_handoff_materializer: SlurmHandoffMaterializer = (
        materialize_production_slurm_terminal_handoff
    ),
    clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
) -> ProductionEventStreamTerminalResult:
    """Wait once, drain all event streams, and retain every possible package."""

    if (
        not isinstance(configuration, ProductionEventStreamTerminalConfiguration)
        or not isinstance(released, ProductionSevenChannelReleasedWorkload)
        or not callable(process_materializer)
        or not callable(filesystem_materializer)
        or not callable(network_materializer)
        or not callable(apptainer_materializer)
        or not callable(slurm_handoff_materializer)
        or not callable(clock)
    ):
        raise ValueError("terminal inputs are invalid")
    _private_root(configuration.coordination_root)
    live = released.live
    sessions = (
        ("network", live.network_session),
        ("filesystem", live.filesystem_session),
        ("process", live.process_session),
    )
    if any(not session.is_active for _, session in sessions):
        raise ValueError("an owned event-stream session is already terminal")
    destinations = {
        "process": _destination(
            configuration.coordination_root,
            configuration.process_capture_relative_path,
        ),
        "filesystem": _destination(
            configuration.coordination_root,
            configuration.filesystem_capture_relative_path,
        ),
        "network": _destination(
            configuration.coordination_root,
            configuration.network_capture_relative_path,
        ),
        "apptainer": _destination(
            configuration.coordination_root,
            configuration.apptainer_capture_relative_path,
        ),
        "workload": _destination(
            configuration.coordination_root,
            configuration.workload_observation_relative_path,
        ),
        "slurm-handoff": _destination(
            configuration.coordination_root,
            configuration.slurm_handoff_relative_path,
        ),
    }
    release_sha256 = hashlib.sha256(
        encode_production_workload_release(released.release)
    ).hexdigest()
    failures: list[str] = []
    failure_details: list[str] = []
    try:
        exit_code = live.apptainer_launch.process.wait(
            timeout=configuration.workload_timeout_seconds
        )
        termination = ProductionWorkloadTermination.EXITED
        reason_code = None
    except subprocess.TimeoutExpired:
        exit_code = None
        termination = ProductionWorkloadTermination.TIMED_OUT
        reason_code = "workload-timeout"
        try:
            terminate_production_apptainer_launch(live.apptainer_launch)
        except Exception:
            failures.append("workload-termination-unconfirmed")
    except Exception:
        exit_code = None
        termination = ProductionWorkloadTermination.OBSERVATION_FAILED
        reason_code = "workload-wait-failed"
        try:
            terminate_production_apptainer_launch(live.apptainer_launch)
        except Exception:
            failures.append("workload-termination-unconfirmed")
    native: dict[str, object] = {}
    for label, session in sessions:
        try:
            native[label] = session.stop()
        except Exception as exc:
            code = f"{label}-collector-finalization-failed"
            failures.append(code)
            failure_details.append(f"{code}={_failure_detail(exc)}")

    workload = ProductionWorkloadExecutionObservation(
        run_id=released.release.run_id,
        workload_release_sha256=release_sha256,
        observed_at_utc=clock(),
        termination=termination,
        exit_code=exit_code,
        reason_code=reason_code,
    )
    try:
        write_production_workload_execution_observation(
            destinations["workload"], workload
        )
    except Exception as exc:
        code = "workload-observation-publication-failed"
        failures.append(code)
        failure_details.append(f"{code}={_failure_detail(exc)}")

    capture: dict[str, object] = {}
    materializers: tuple[tuple[str, Callable[[Path, Path], object], type], ...] = (
        ("network", network_materializer, NetworkChannelRuntimeResult),
        ("filesystem", filesystem_materializer, FilesystemChannelRuntimeResult),
        ("process", process_materializer, ProcessChannelRuntimeResult),
    )
    capture_types = {
        "network": NetworkChannelCaptureRun,
        "filesystem": FilesystemChannelCaptureRun,
        "process": ProcessChannelCaptureRun,
    }
    for label, materializer, runtime_type in materializers:
        runtime = native.get(label)
        if not isinstance(runtime, runtime_type):
            continue
        try:
            value = materializer(runtime.output_directory, destinations[label])
            if not _capture_agrees(
                value,
                capture_types[label],
                run_id=released.release.run_id,
                destination=destinations[label],
            ):
                raise ValueError("capture result disagrees")
            capture[label] = value
        except Exception as exc:
            code = f"{label}-channel-materialization-failed"
            failures.append(code)
            failure_details.append(f"{code}={_failure_detail(exc)}")

    try:
        apptainer = apptainer_materializer(
            coordination_root=configuration.coordination_root,
            compatibility_manifest_path=configuration.compatibility_manifest_path,
            workload_observation_relative_path=(
                configuration.workload_observation_relative_path
            ),
            destination=destinations["apptainer"],
        )
        if (
            not isinstance(apptainer, ProductionApptainerCaptureRun)
            or apptainer.run_id != released.release.run_id
            or apptainer.directory != destinations["apptainer"]
            or apptainer.workload_termination is not workload.termination
        ):
            raise ValueError("Apptainer capture result disagrees")
        capture["apptainer"] = apptainer
    except Exception as exc:
        code = "apptainer-channel-materialization-failed"
        failures.append(code)
        failure_details.append(f"{code}={_failure_detail(exc)}")

    try:
        slurm_handoff = slurm_handoff_materializer(
            coordination_root=configuration.coordination_root,
            compatibility_manifest_path=configuration.compatibility_manifest_path,
            workload_observation_relative_path=(
                configuration.workload_observation_relative_path
            ),
            destination=destinations["slurm-handoff"],
        )
        if (
            not isinstance(slurm_handoff, ProductionSlurmTerminalHandoff)
            or slurm_handoff.run_id != released.release.run_id
            or slurm_handoff.workload_release_sha256 != release_sha256
            or slurm_handoff.subject_sha256 != released.release.subject_sha256
        ):
            raise ValueError("Slurm terminal handoff disagrees")
        capture["slurm-handoff"] = slurm_handoff
    except Exception as exc:
        code = "slurm-terminal-handoff-publication-failed"
        failures.append(code)
        failure_details.append(f"{code}={_failure_detail(exc)}")

    result = ProductionEventStreamTerminalResult(
        workload=workload,
        process=capture.get("process"),
        filesystem=capture.get("filesystem"),
        network=capture.get("network"),
        apptainer=capture.get("apptainer"),
        slurm_handoff=capture.get("slurm-handoff"),
        failure_codes=tuple(sorted(set(failures))),
    )
    if result.failure_codes:
        suffix = "; ".join(sorted(failure_details))
        raise ProductionEventStreamTerminalLinuxError(
            "one or more terminal event-stream operations failed"
            + (f": {suffix}" if suffix else ""),
            result,
        )
    return result
