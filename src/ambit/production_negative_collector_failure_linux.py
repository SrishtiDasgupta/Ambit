"""Native N07 fault injection for one owned network collector."""

from __future__ import annotations

import hashlib
import json
import os
import signal
import stat
from pathlib import Path

from .network_channel_capture import NetworkChannelComponentRole
from .network_channel_runtime_linux import NetworkChannelLinuxCollectorHandle
from .production_apptainer_launcher_linux import observe_process_start_ticks
from .production_event_stream_terminal_linux import (
    ProductionEventStreamTerminalConfiguration,
    ProductionEventStreamTerminalResult,
    finalize_production_event_streams,
)
from .production_seven_channel_lifecycle_linux import (
    ProductionSevenChannelReleasedWorkload,
)


PRODUCTION_NEGATIVE_COLLECTOR_FAILURE_INJECTION_SCHEMA_V01 = (
    "ambit.production-negative-collector-failure-injection/v0.1"
)
INJECTION_RELATIVE_PATH = "negative-collector-terminal-failure.json"


class ProductionNegativeCollectorFailureLinuxError(RuntimeError):
    """Raised when the exact native N07 fault cannot be injected."""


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


def _write_once(path: Path, payload: bytes) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0),
        0o400,
    )
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def inject_network_collector_terminal_failure(
    released: ProductionSevenChannelReleasedWorkload,
    destination: Path,
) -> str:
    """Kill exactly one owned collector and record the pre-kill identity."""

    if (
        not isinstance(released, ProductionSevenChannelReleasedWorkload)
        or not isinstance(destination, Path)
        or not destination.is_absolute()
        or destination == Path("/")
        or ".." in destination.parts
    ):
        raise ProductionNegativeCollectorFailureLinuxError(
            "N07 injection inputs are invalid"
        )
    role = NetworkChannelComponentRole.SOCKET_LIFECYCLE_TRANSFER
    matches = [
        handle
        for observed_role, handle in released.live.network_session.handles
        if observed_role is role
    ]
    if len(matches) != 1 or not isinstance(
        matches[0], NetworkChannelLinuxCollectorHandle
    ):
        raise ProductionNegativeCollectorFailureLinuxError(
            "N07 owned collector is unavailable"
        )
    handle = matches[0]
    if handle.process.poll() is not None or handle.stop_requested:
        raise ProductionNegativeCollectorFailureLinuxError(
            "N07 owned collector is already terminal"
        )
    pid = handle.process.pid
    start_ticks = observe_process_start_ticks(pid)
    payload = _canonical(
        {
            "schema_version": (
                PRODUCTION_NEGATIVE_COLLECTOR_FAILURE_INJECTION_SCHEMA_V01
            ),
            "run_id": released.release.run_id,
            "channel": "network-service",
            "collector_role": role.value,
            "collector_pid": pid,
            "collector_process_start_ticks": start_ticks,
            "signal": signal.SIGKILL,
        }
    )
    try:
        _write_once(destination, payload)
        handle.process.kill()
    except OSError as exc:
        raise ProductionNegativeCollectorFailureLinuxError(
            "N07 collector failure injection failed"
        ) from exc
    return hashlib.sha256(payload).hexdigest()


def finalize_with_network_collector_terminal_failure(
    *,
    configuration: ProductionEventStreamTerminalConfiguration,
    released: ProductionSevenChannelReleasedWorkload,
) -> ProductionEventStreamTerminalResult:
    """Inject N07 at terminal entry, then run the unchanged joint finalizer."""

    root = configuration.coordination_root
    metadata = root.lstat()
    if (
        stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or stat.S_IMODE(metadata.st_mode) != 0o700
    ):
        raise ProductionNegativeCollectorFailureLinuxError(
            "N07 coordination root is unsafe"
        )
    inject_network_collector_terminal_failure(
        released,
        root / INJECTION_RELATIVE_PATH,
    )
    return finalize_production_event_streams(
        configuration=configuration,
        released=released,
    )
