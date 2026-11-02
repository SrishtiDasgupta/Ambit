"""Root-owned systemd lifecycle for a distributed node supervisor."""

from __future__ import annotations

import hashlib
import os
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .production_distributed_node_service_linux import (
    ProductionDistributedNodeServiceLinuxError,
    _stable_bytes,
)
from .production_distributed_node_supervisor_linux import (
    ProductionDistributedNodeSupervisorLinuxError,
    ProductionDistributedNodeSupervisorUnavailableError,
    probe_production_distributed_node_supervisor,
    request_production_distributed_node_supervisor,
)
from .production_fs_event_linux import wait_for_production_path_event
from .schemas.production_distributed_capture import (
    ProductionNodeCaptureTerminal,
)
from .schemas.production_distributed_node_service import (
    ProductionDistributedNodeServiceConfiguration,
)


class ProductionDistributedNodeServiceSystemdLinuxError(RuntimeError):
    """Raised when systemd cannot own the exact node supervisor lifecycle."""


@dataclass(frozen=True)
class ProductionDistributedNodeSystemdLaunch:
    """Authenticated waiting service created for one exact Slurm step."""

    unit_name: str
    run_id: str
    job_id: int
    step_number: int
    node_name: str


CommandRunner = Callable[..., subprocess.CompletedProcess[str]]
Clock = Callable[[], float]
ProbeRetryWaiter = Callable[[float], None]
_PROBE_RETRY_INTERVAL_SECONDS = 0.05


def _unit(configuration: ProductionDistributedNodeServiceConfiguration) -> str:
    return (
        f"ambit-distributed-job-{configuration.job_id}"
        f"-step-{configuration.step_number}"
    )


def _identity(
    configuration: ProductionDistributedNodeServiceConfiguration,
    effective_uid: int | None,
) -> None:
    uid = os.geteuid() if effective_uid is None else effective_uid
    if (
        not isinstance(configuration, ProductionDistributedNodeServiceConfiguration)
        or uid != 0
        or os.uname().nodename != configuration.node_name
    ):
        raise ProductionDistributedNodeServiceSystemdLinuxError(
            "node systemd service identity is invalid"
        )


def _exact_executable(path: Path, digest: str, label: str) -> None:
    try:
        payload = _stable_bytes(
            path, 0, label, require_executable=True
        )
    except ProductionDistributedNodeServiceLinuxError as exc:
        raise ProductionDistributedNodeServiceSystemdLinuxError(
            f"{label} is unavailable or unsafe"
        ) from exc
    if hashlib.sha256(payload).hexdigest() != digest:
        raise ProductionDistributedNodeServiceSystemdLinuxError(
            f"{label} digest disagrees"
        )


def _stop_unready_service(
    configuration: ProductionDistributedNodeServiceConfiguration,
    unit_name: str,
    command_runner: CommandRunner,
) -> None:
    try:
        command_runner(
            (str(configuration.systemctl), "stop", unit_name),
            capture_output=True,
            check=False,
            env={},
            text=True,
            timeout=configuration.request_timeout_seconds,
        )
    except (OSError, subprocess.TimeoutExpired):
        pass


def start_production_distributed_node_systemd_service(
    *,
    configuration: ProductionDistributedNodeServiceConfiguration,
    configuration_path: Path,
    configuration_sha256: str,
    effective_uid: int | None = None,
    command_runner: CommandRunner = subprocess.run,
    clock: Clock = time.monotonic,
    event_waiter: Callable[..., bool] = wait_for_production_path_event,
    probe_retry_waiter: ProbeRetryWaiter = time.sleep,
) -> ProductionDistributedNodeSystemdLaunch:
    """Start one transient service and wait only for its authenticated socket."""

    _identity(configuration, effective_uid)
    if (
        not isinstance(configuration_path, Path)
        or not configuration_path.is_absolute()
        or configuration_path == Path("/")
        or ".." in configuration_path.parts
        or not isinstance(configuration_sha256, str)
        or len(configuration_sha256) != 64
        or any(
            character not in "0123456789abcdef"
            for character in configuration_sha256
        )
        or not callable(command_runner)
        or not callable(clock)
        or not callable(event_waiter)
        or not callable(probe_retry_waiter)
    ):
        raise ProductionDistributedNodeServiceSystemdLinuxError(
            "node systemd service inputs are invalid"
        )
    _exact_executable(
        configuration.service_executable,
        configuration.service_executable_sha256,
        "node service executable",
    )
    _exact_executable(
        configuration.systemd_run,
        configuration.systemd_run_sha256,
        "systemd-run executable",
    )
    _exact_executable(
        configuration.systemctl,
        configuration.systemctl_sha256,
        "systemctl executable",
    )
    unit_name = _unit(configuration)
    command = (
        str(configuration.systemd_run),
        "--quiet",
        "--collect",
        f"--unit={unit_name}",
        "--service-type=exec",
        "--property=User=root",
        "--property=Group=root",
        "--property=UMask=0077",
        "--property=KillMode=mixed",
        "--property=NoNewPrivileges=yes",
        "--",
        str(configuration.service_executable),
        "supervisor-serve",
        "--configuration",
        str(configuration_path),
        "--configuration-sha256",
        configuration_sha256,
    )
    try:
        completed = command_runner(
            command,
            capture_output=True,
            check=False,
            env={},
            text=True,
            timeout=configuration.request_timeout_seconds,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ProductionDistributedNodeServiceSystemdLinuxError(
            "systemd could not start the node supervisor"
        ) from exc
    if completed.returncode != 0:
        raise ProductionDistributedNodeServiceSystemdLinuxError(
            "systemd rejected the node supervisor service"
        )
    socket_path = (
        configuration.coordination_root
        / f"job_{configuration.job_id}"
        / f"step_{configuration.step_number}"
        / "supervisor.sock"
    )
    readiness_deadline = clock() + float(
        configuration.request_timeout_seconds
    )
    if not event_waiter(
        target=socket_path,
        timeout_seconds=configuration.request_timeout_seconds,
    ):
        _stop_unready_service(configuration, unit_name, command_runner)
        raise ProductionDistributedNodeServiceSystemdLinuxError(
            "node supervisor did not become ready"
        )
    while True:
        remaining = readiness_deadline - clock()
        if remaining <= 0:
            _stop_unready_service(configuration, unit_name, command_runner)
            raise ProductionDistributedNodeServiceSystemdLinuxError(
                "node supervisor transient request deadline expired"
            )
        try:
            status = probe_production_distributed_node_supervisor(
                socket_path=socket_path,
                expected_run_id=configuration.run_id,
                expected_job_id=configuration.job_id,
                expected_node_name=configuration.node_name,
                timeout_seconds=remaining,
            )
            break
        except ProductionDistributedNodeSupervisorUnavailableError as exc:
            remaining = readiness_deadline - clock()
            if remaining <= 0:
                _stop_unready_service(configuration, unit_name, command_runner)
                raise ProductionDistributedNodeServiceSystemdLinuxError(
                    "node supervisor transient request deadline expired: "
                    f"{exc}"
                ) from exc
            probe_retry_waiter(
                min(_PROBE_RETRY_INTERVAL_SECONDS, remaining)
            )
        except ProductionDistributedNodeSupervisorLinuxError as exc:
            _stop_unready_service(configuration, unit_name, command_runner)
            raise ProductionDistributedNodeServiceSystemdLinuxError(
                "node supervisor authenticated probe is invalid: "
                f"{exc}"
            ) from exc
    if status.state != "waiting":
        _stop_unready_service(configuration, unit_name, command_runner)
        raise ProductionDistributedNodeServiceSystemdLinuxError(
            "new node supervisor is not waiting"
        )
    return ProductionDistributedNodeSystemdLaunch(
        unit_name=unit_name,
        run_id=configuration.run_id,
        job_id=configuration.job_id,
        step_number=configuration.step_number,
        node_name=configuration.node_name,
    )


def finalize_production_distributed_node_systemd_service(
    *,
    configuration: ProductionDistributedNodeServiceConfiguration,
    effective_uid: int | None = None,
) -> ProductionNodeCaptureTerminal:
    """Ask the exact live service to seal evidence and terminate itself."""

    _identity(configuration, effective_uid)
    socket_path = (
        configuration.coordination_root
        / f"job_{configuration.job_id}"
        / f"step_{configuration.step_number}"
        / "supervisor.sock"
    )
    result = request_production_distributed_node_supervisor(
        socket_path=socket_path,
        action="finalize",
        expected_run_id=configuration.run_id,
        expected_job_id=configuration.job_id,
        expected_node_name=configuration.node_name,
        timeout_seconds=configuration.request_timeout_seconds,
    )
    if not isinstance(result, ProductionNodeCaptureTerminal):
        raise ProductionDistributedNodeServiceSystemdLinuxError(
            "node supervisor returned a nonterminal result"
        )
    return result
