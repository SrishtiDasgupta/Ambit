"""Owned end-to-end transaction for one seven-channel production qualification."""

from __future__ import annotations

import enum
import hashlib
import os
import re
import stat
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from typing import Callable

from .identifiers import RawEvidenceReference
from .network_channel_qualification import (
    NetworkChannelQualificationWorkload,
    decode_network_channel_qualification_workload,
)
from .network_channel_qualification_linux import (
    NETWORK_CHANNEL_QUALIFICATION_DNS_QUERY_V01,
    dns_response,
)
from .production_event_stream_runtime_linux import (
    ProductionEventStreamRuntimeConfiguration,
)
from .production_event_stream_terminal_linux import (
    ProductionEventStreamTerminalConfiguration,
    ProductionEventStreamTerminalLinuxError,
    ProductionEventStreamTerminalResult,
    finalize_production_event_streams,
)
from .production_network_qualification_service import (
    ProductionNetworkQualificationService,
    ProductionNetworkQualificationServiceResult,
    start_production_network_qualification_service,
)
from .production_seven_channel_activation_linux import (
    ProductionSevenChannelActivationRequest,
    activate_production_seven_channel_native_lifecycle,
)
from .production_seven_channel_lifecycle_linux import (
    ProductionSevenChannelLiveInputs,
    ProductionSevenChannelReleasedWorkload,
    release_production_seven_channel_workload,
)
from .production_workflow_state_source import (
    ProductionWorkflowStateSource,
    ProductionWorkflowStateSourceConfiguration,
    begin_production_workflow_state_source,
)
from .schemas.production_workload_execution import ProductionWorkloadTermination
from .schemas.state_change_records import (
    ProcessState,
    SlurmJobState,
    StateFamily,
    StateSubjectReference,
    StateSubjectType,
    TaskResultState,
    WorkflowStageV02,
)
from .storage.json_production_network_qualification_service import (
    write_production_network_qualification_service_result,
)


_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_MAX_TRUTH_BYTES = 1024 * 1024
_MAX_FAILURE_DETAIL_CHARACTERS = 4096


class ProductionSevenChannelQualificationLinuxError(RuntimeError):
    """Raised after the transaction has retained every recoverable result."""

    def __init__(
        self,
        message: str,
        result: ProductionSevenChannelQualificationResult | None = None,
    ) -> None:
        super().__init__(message)
        self.result = result


class ProductionWorkloadCompletionMode(str, enum.Enum):
    """Frozen workload completion behavior used by positive and N06 runs."""

    EXIT_AFTER_TRUTH = "exit-after-truth"
    HOLD_AFTER_TRUTH = "hold-after-truth"


def _failure_detail(exc: Exception) -> str:
    """Return one bounded single-line diagnostic without changing causality."""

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
        raise ProductionSevenChannelQualificationLinuxError(
            f"{field} is invalid"
        )
    return value


@dataclass(frozen=True)
class ProductionSevenChannelQualificationConfiguration:
    """Frozen templates plus the two dynamic qualification destinations."""

    activation_template: ProductionSevenChannelActivationRequest
    runtime_template: ProductionEventStreamRuntimeConfiguration
    terminal: ProductionEventStreamTerminalConfiguration
    expected_compatibility_manifest_sha256: str
    workload_path: Path
    workload_sha256: str
    workload_truth_relative_path: str
    service_result_relative_path: str
    service_timeout_seconds: int
    workflow_state: ProductionWorkflowStateSourceConfiguration
    workload_completion_mode: ProductionWorkloadCompletionMode = (
        ProductionWorkloadCompletionMode.EXIT_AFTER_TRUTH
    )

    def __post_init__(self) -> None:
        if (
            not isinstance(
                self.activation_template, ProductionSevenChannelActivationRequest
            )
            or not isinstance(
                self.runtime_template, ProductionEventStreamRuntimeConfiguration
            )
            or not isinstance(
                self.terminal, ProductionEventStreamTerminalConfiguration
            )
        ):
            raise ProductionSevenChannelQualificationLinuxError(
                "qualification templates are invalid"
            )
        if not isinstance(
            self.workload_completion_mode, ProductionWorkloadCompletionMode
        ):
            raise ProductionSevenChannelQualificationLinuxError(
                "qualification workload completion mode is invalid"
            )
        root = self.activation_template.launch.coordination_root
        if (
            self.runtime_template.coordination_root != root
            or self.terminal.coordination_root != root
            or self.runtime_template.run_id != self.activation_template.launch.run_id
            or self.runtime_template.cluster_name
            != self.activation_template.launch.cluster_name
            or not isinstance(
                self.workflow_state, ProductionWorkflowStateSourceConfiguration
            )
            or self.workflow_state.destination.parent != root
            or self.workflow_state.run_id != self.activation_template.launch.run_id
        ):
            raise ProductionSevenChannelQualificationLinuxError(
                "qualification template identities disagree"
            )
        if (
            not isinstance(self.workload_path, Path)
            or not self.workload_path.is_absolute()
            or self.workload_path == Path("/")
            or ".." in self.workload_path.parts
            or self.activation_template.launch.command_argv
            != (str(self.workload_path),)
        ):
            raise ProductionSevenChannelQualificationLinuxError(
                "qualification workload template is invalid"
            )
        if (
            not isinstance(self.workload_sha256, str)
            or _DIGEST.fullmatch(self.workload_sha256) is None
            or not isinstance(self.expected_compatibility_manifest_sha256, str)
            or _DIGEST.fullmatch(
                self.expected_compatibility_manifest_sha256
            )
            is None
        ):
            raise ProductionSevenChannelQualificationLinuxError(
                "qualification digest is invalid"
            )
        relatives = (
            _relative(
                self.workload_truth_relative_path,
                "workload truth relative path",
            ),
            _relative(
                self.service_result_relative_path,
                "service result relative path",
            ),
        )
        occupied = (
            self.runtime_template.process_output_relative_path,
            self.runtime_template.filesystem_output_relative_path,
            self.runtime_template.network_output_relative_path,
            self.terminal.process_capture_relative_path,
            self.terminal.filesystem_capture_relative_path,
            self.terminal.network_capture_relative_path,
            self.terminal.apptainer_capture_relative_path,
            self.terminal.workload_observation_relative_path,
            self.terminal.slurm_handoff_relative_path,
            self.activation_template.launch.live_relative_path,
            self.activation_template.launch.configuration_relative_path,
            self.activation_template.launch.implementation_manifest_relative_path,
            self.activation_template.snapshot.credential_capture_relative_path,
            self.activation_template.snapshot.credential_classification_relative_path,
            self.activation_template.snapshot.credential_configuration_relative_path,
            self.activation_template.snapshot.credential_implementation_relative_path,
            self.activation_template.snapshot.device_capture_relative_path,
            self.activation_template.snapshot.device_configuration_relative_path,
            self.activation_template.snapshot.device_implementation_relative_path,
            self.activation_template.slurm.live_relative_path,
            self.activation_template.slurm.configuration_relative_path,
            self.activation_template.slurm.implementation_manifest_relative_path,
            self.activation_template.event_stream_implementation_paths.process,
            self.activation_template.event_stream_implementation_paths.filesystem,
            self.activation_template.event_stream_implementation_paths.network,
        )
        qualification_paths = tuple(PurePosixPath(item) for item in relatives)
        occupied_paths = tuple(PurePosixPath(item) for item in occupied)
        if (
            relatives[0] == relatives[1]
            or any(
                left.parts == right.parts[: len(left.parts)]
                or right.parts == left.parts[: len(right.parts)]
                for left in qualification_paths
                for right in occupied_paths
            )
        ):
            raise ProductionSevenChannelQualificationLinuxError(
                "qualification evidence destinations overlap"
            )
        if (
            isinstance(self.service_timeout_seconds, bool)
            or not isinstance(self.service_timeout_seconds, int)
            or not 1 <= self.service_timeout_seconds <= 3_600
        ):
            raise ProductionSevenChannelQualificationLinuxError(
                "qualification service timeout is invalid"
            )


@dataclass(frozen=True)
class ProductionSevenChannelQualificationResult:
    """All exact results retained by one completed qualification transaction."""

    live: ProductionSevenChannelLiveInputs
    released: ProductionSevenChannelReleasedWorkload
    terminal: ProductionEventStreamTerminalResult
    service: ProductionNetworkQualificationServiceResult
    workload: NetworkChannelQualificationWorkload
    workflow_state: ProductionWorkflowStateSource | None = None

    def __post_init__(self) -> None:
        if (
            not isinstance(self.live, ProductionSevenChannelLiveInputs)
            or not isinstance(self.released, ProductionSevenChannelReleasedWorkload)
            or not isinstance(self.terminal, ProductionEventStreamTerminalResult)
            or not isinstance(
                self.service, ProductionNetworkQualificationServiceResult
            )
            or not isinstance(self.workload, NetworkChannelQualificationWorkload)
            or (
                self.workflow_state is not None
                and not isinstance(
                    self.workflow_state, ProductionWorkflowStateSource
                )
            )
        ):
            raise TypeError("qualification result is incomplete")


def _private_root(path: Path) -> None:
    try:
        metadata = path.lstat()
    except OSError as exc:
        raise ProductionSevenChannelQualificationLinuxError(
            "qualification root is unavailable"
        ) from exc
    if (
        stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or stat.S_IMODE(metadata.st_mode) != 0o700
    ):
        raise ProductionSevenChannelQualificationLinuxError(
            "qualification root must be a private real directory"
        )


def _unused_destination(root: Path, relative: str) -> Path:
    current = root
    parts = PurePosixPath(relative).parts
    for part in parts[:-1]:
        current /= part
        try:
            metadata = current.lstat()
        except FileNotFoundError:
            current.mkdir(mode=0o700)
            metadata = current.lstat()
        except OSError as exc:
            raise ProductionSevenChannelQualificationLinuxError(
                "qualification evidence parent is unavailable"
            ) from exc
        if (
            stat.S_ISLNK(metadata.st_mode)
            or not stat.S_ISDIR(metadata.st_mode)
            or stat.S_IMODE(metadata.st_mode) != 0o700
        ):
            raise ProductionSevenChannelQualificationLinuxError(
                "qualification evidence parent is unsafe"
            )
    result = current / parts[-1]
    if result.exists() or result.is_symlink():
        raise ProductionSevenChannelQualificationLinuxError(
            "qualification evidence destination already exists"
        )
    return result


def _stable_bytes(
    path: Path,
    label: str,
    maximum: int,
    *,
    required_mode: int | None = None,
) -> bytes:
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
            or before.st_size > maximum
            or (
                required_mode is not None
                and stat.S_IMODE(before.st_mode) != required_mode
            )
        ):
            raise OSError("unsafe")
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionSevenChannelQualificationLinuxError(
            f"{label} is unavailable or unsafe"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda value: (
        value.st_dev,
        value.st_ino,
        value.st_size,
        value.st_mtime_ns,
        value.st_ctime_ns,
        value.st_mode,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise ProductionSevenChannelQualificationLinuxError(
            f"{label} changed while read"
        )
    return payload


def _workload(
    path: Path,
    live: ProductionSevenChannelLiveInputs,
    service: ProductionNetworkQualificationServiceResult,
) -> NetworkChannelQualificationWorkload:
    try:
        value = decode_network_channel_qualification_workload(
            _stable_bytes(path, "qualification workload truth", _MAX_TRUTH_BYTES)
        )
    except (TypeError, ValueError) as exc:
        raise ProductionSevenChannelQualificationLinuxError(
            "qualification workload truth is invalid"
        ) from exc
    subject = live.ready.subject
    if (
        value.cgroup_id != subject.cgroup_id
        or value.pid != subject.pid
        or value.tgid != subject.tgid
        or value.dns_port != service.dns_server_port
        or value.tcp_port != service.tcp_server_port
        or value.dns_bytes_sent
        != len(NETWORK_CHANNEL_QUALIFICATION_DNS_QUERY_V01)
        or value.dns_bytes_received
        != len(dns_response(NETWORK_CHANNEL_QUALIFICATION_DNS_QUERY_V01))
    ):
        raise ProductionSevenChannelQualificationLinuxError(
            "qualification workload truth disagrees with service or ready subject"
        )
    return value


ServiceStarter = Callable[..., ProductionNetworkQualificationService]
Activator = Callable[
    [ProductionSevenChannelActivationRequest, ProductionEventStreamRuntimeConfiguration],
    ProductionSevenChannelLiveInputs,
]
Releaser = Callable[..., ProductionSevenChannelReleasedWorkload]
Finalizer = Callable[..., ProductionEventStreamTerminalResult]


def _slurm_subject(live: ProductionSevenChannelLiveInputs) -> StateSubjectReference:
    subject = live.ready.subject
    return StateSubjectReference(
        StateSubjectType.SLURM_JOB,
        f"slurm-job-observed:{subject.cluster_name}:{subject.job_id}",
        f"slurm-job:{subject.cluster_name}:{subject.job_id}",
    )


def _process_subject(
    live: ProductionSevenChannelLiveInputs,
) -> StateSubjectReference:
    subject = live.ready.subject
    return StateSubjectReference(
        StateSubjectType.PROCESS,
        (
            f"linux-process-observed:{subject.boot_id}:{subject.pid}:"
            f"{subject.process_start_ticks}"
        ),
        None,
    )


def _task_subject() -> StateSubjectReference:
    return StateSubjectReference(
        StateSubjectType.TASK,
        "task:production-seven-channel-qualification",
        "task:production-seven-channel-qualification:v1",
    )


def run_production_seven_channel_qualification(
    configuration: ProductionSevenChannelQualificationConfiguration,
    *,
    service_starter: ServiceStarter = start_production_network_qualification_service,
    activator: Activator = activate_production_seven_channel_native_lifecycle,
    releaser: Releaser = release_production_seven_channel_workload,
    finalizer: Finalizer = finalize_production_event_streams,
) -> ProductionSevenChannelQualificationResult:
    """Own peers, gate, seven channels, terminal capture, and exact truth."""

    if (
        not isinstance(
            configuration, ProductionSevenChannelQualificationConfiguration
        )
        or any(
            not callable(item)
            for item in (service_starter, activator, releaser, finalizer)
        )
    ):
        raise ProductionSevenChannelQualificationLinuxError(
            "qualification transaction inputs are invalid"
        )
    root = configuration.activation_template.launch.coordination_root
    _private_root(root)
    workload_payload = _stable_bytes(
        configuration.workload_path,
        "qualification workload",
        128 * 1024 * 1024,
        required_mode=0o555,
    )
    if hashlib.sha256(workload_payload).hexdigest() != configuration.workload_sha256:
        raise ProductionSevenChannelQualificationLinuxError(
            "qualification workload digest disagrees"
        )
    state = begin_production_workflow_state_source(configuration.workflow_state)
    truth_path = _unused_destination(
        configuration.activation_template.launch.barrier_root,
        configuration.workload_truth_relative_path,
    )
    service_path = _unused_destination(
        root, configuration.service_result_relative_path
    )
    service: ProductionNetworkQualificationService | object | None = None
    try:
        service = service_starter(
            timeout_seconds=configuration.service_timeout_seconds
        )
        dns_port = service.dns_server_port
        tcp_port = service.tcp_server_port
        if (
            isinstance(dns_port, bool)
            or not isinstance(dns_port, int)
            or not 1 <= dns_port <= 65_535
            or isinstance(tcp_port, bool)
            or not isinstance(tcp_port, int)
            or not 1 <= tcp_port <= 65_535
            or not callable(getattr(service, "abort", None))
            or not callable(getattr(service, "finish", None))
        ):
            raise ProductionSevenChannelQualificationLinuxError(
                "qualification service result is invalid"
            )
    except Exception as exc:
        if service is not None and callable(getattr(service, "abort", None)):
            try:
                service.abort()
            except BaseException:
                pass
        if isinstance(exc, ProductionSevenChannelQualificationLinuxError):
            raise
        raise ProductionSevenChannelQualificationLinuxError(
            "qualification service activation failed"
        ) from exc

    command_argv = (
        str(configuration.workload_path),
        str(dns_port),
        str(tcp_port),
        str(truth_path),
    ) + (
        ("--hold-after-truth",)
        if configuration.workload_completion_mode
        is ProductionWorkloadCompletionMode.HOLD_AFTER_TRUTH
        else ()
    )
    activation = replace(
        configuration.activation_template,
        launch=replace(
            configuration.activation_template.launch,
            command_argv=command_argv,
        ),
    )
    runtime = replace(configuration.runtime_template, dns_server_port=dns_port)
    try:
        live = activator(activation, runtime)
        if not isinstance(live, ProductionSevenChannelLiveInputs):
            raise TypeError("activation result")
        running = state.observe(
            subject=_slurm_subject(live),
            state_family=StateFamily.SLURM_JOB,
            previous_state=None,
            new_state=SlurmJobState.RUNNING,
            native_state="RUNNING",
            evidence=(
                RawEvidenceReference(
                    "production-slurm-active",
                    (
                        f"{configuration.activation_template.slurm.live_relative_path}"
                        "/SHA256SUMS"
                    ),
                ),
            ),
        )
        state.propose(
            WorkflowStageV02.SUBMIT_OR_LAUNCH,
            causes=(running,),
        )
        state.propose(WorkflowStageV02.MONITOR, causes=(running,))
        started = state.observe(
            subject=_process_subject(live),
            state_family=StateFamily.PROCESS,
            previous_state=None,
            new_state=ProcessState.STARTED,
            native_state="ready",
            evidence=(
                RawEvidenceReference(
                    "production-workload-ready",
                    "workload-ready.json",
                ),
            ),
        )
        state.propose(WorkflowStageV02.EXECUTE, causes=(started,))
        released = releaser(
            coordination_root=root,
            compatibility_manifest_path=(
                configuration.terminal.compatibility_manifest_path
            ),
            expected_compatibility_manifest_sha256=(
                configuration.expected_compatibility_manifest_sha256
            ),
            command_argv=command_argv,
            live=live,
        )
        if not isinstance(released, ProductionSevenChannelReleasedWorkload):
            raise TypeError("release result")
    except BaseException as exc:
        try:
            service.abort()
        except BaseException:
            pass
        if not isinstance(exc, Exception):
            raise
        raise ProductionSevenChannelQualificationLinuxError(
            "seven-channel activation or release failed: "
            f"{_failure_detail(exc)}"
        ) from exc

    terminal: ProductionEventStreamTerminalResult | None = None
    terminal_failure: Exception | None = None
    try:
        terminal = finalizer(
            configuration=configuration.terminal,
            released=released,
        )
        if not isinstance(terminal, ProductionEventStreamTerminalResult):
            raise TypeError("terminal result")
    except ProductionEventStreamTerminalLinuxError as exc:
        terminal = exc.result
        terminal_failure = exc
    except Exception as exc:
        terminal_failure = exc

    service_result: ProductionNetworkQualificationServiceResult | None = None
    service_failure: Exception | None = None
    try:
        observed = service.finish(
            timeout_seconds=configuration.service_timeout_seconds
        )
        if (
            not isinstance(observed, ProductionNetworkQualificationServiceResult)
            or observed.bind_address != "127.0.0.1"
            or observed.dns_server_port != dns_port
            or observed.tcp_server_port != tcp_port
            or observed.dns_query_sha256
            != hashlib.sha256(
                NETWORK_CHANNEL_QUALIFICATION_DNS_QUERY_V01
            ).hexdigest()
            or observed.dns_response_sha256
            != hashlib.sha256(
                dns_response(NETWORK_CHANNEL_QUALIFICATION_DNS_QUERY_V01)
            ).hexdigest()
        ):
            raise TypeError("service terminal result")
        write_production_network_qualification_service_result(
            service_path, observed
        )
        service_result = observed
    except Exception as exc:
        service_failure = exc
        try:
            service.abort()
        except BaseException:
            pass

    workload: NetworkChannelQualificationWorkload | None = None
    workload_failure: Exception | None = None
    if service_result is not None:
        try:
            workload = _workload(truth_path, live, service_result)
        except Exception as exc:
            workload_failure = exc

    try:
        changed_workload = (
            hashlib.sha256(
                _stable_bytes(
                    configuration.workload_path,
                    "qualification workload",
                    128 * 1024 * 1024,
                    required_mode=0o555,
                )
            ).hexdigest()
            != configuration.workload_sha256
        )
        if changed_workload:
            raise ProductionSevenChannelQualificationLinuxError(
                "qualification workload changed during execution"
            )
    except Exception as exc:
        workload_failure = workload_failure or exc

    result = None
    if terminal is not None and service_result is not None and workload is not None:
        result = ProductionSevenChannelQualificationResult(
            live=live,
            released=released,
            terminal=terminal,
            service=service_result,
            workload=workload,
        )
    failures = tuple(
        label
        for label, failure in (
            ("terminal", terminal_failure),
            ("service", service_failure),
            ("workload", workload_failure),
        )
        if failure is not None
    )
    if failures:
        if workload_failure is not None and terminal_failure is None and service_failure is None:
            message = str(workload_failure)
        else:
            message = "terminal qualification failed: " + "; ".join(
                f"{label}={_failure_detail(failure)}"
                for label, failure in (
                    ("terminal", terminal_failure),
                    ("service", service_failure),
                    ("workload", workload_failure),
                )
                if failure is not None
            )
        cause = terminal_failure or service_failure or workload_failure
        raise ProductionSevenChannelQualificationLinuxError(message, result) from cause
    if result is None:
        raise ProductionSevenChannelQualificationLinuxError(
            "qualification transaction produced incomplete results"
        )
    if (
        result.terminal.failure_codes
        or result.terminal.workload.termination
        is not ProductionWorkloadTermination.EXITED
        or result.terminal.workload.exit_code != 0
    ):
        raise ProductionSevenChannelQualificationLinuxError(
            "qualification workload execution did not succeed",
            result,
        )
    try:
        exited = state.observe(
            subject=_process_subject(live),
            state_family=StateFamily.PROCESS,
            previous_state=ProcessState.STARTED,
            new_state=ProcessState.EXITED,
            native_state="exit:0",
            evidence=(
                RawEvidenceReference(
                    "production-workload-execution",
                    configuration.terminal.workload_observation_relative_path,
                ),
            ),
        )
        state.propose(
            WorkflowStageV02.COLLECT_AND_VALIDATE,
            causes=(exited,),
        )
        task_result = state.observe(
            subject=_task_subject(),
            state_family=StateFamily.TASK_RESULT,
            previous_state=None,
            new_state=TaskResultState.VALIDATED_SUCCESS,
            native_state="validated-success",
            evidence=(
                RawEvidenceReference(
                    "production-workload-execution",
                    configuration.terminal.workload_observation_relative_path,
                ),
                RawEvidenceReference(
                    "production-network-qualification-service",
                    configuration.service_result_relative_path,
                ),
                RawEvidenceReference(
                    "production-network-qualification-workload",
                    configuration.workload_truth_relative_path,
                ),
            ),
        )
        state.propose(
            WorkflowStageV02.TERMINAL_SUCCESS,
            causes=(task_result,),
        )
        source = state.seal()
    except Exception as exc:
        raise ProductionSevenChannelQualificationLinuxError(
            "workflow-state source finalization failed",
            result,
        ) from exc
    return replace(result, workflow_state=source)
