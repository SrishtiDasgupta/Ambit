"""Stable Linux capture of a stopped pilot process collector."""

from __future__ import annotations

import os
import stat
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from .pilot_harness_collector_activation import (
    PilotHarnessCollectorActiveCapture,
    PilotHarnessCollectorConfiguration,
)
from .pilot_harness_collector_linux import PilotHarnessLinuxCollectorHandle
from .pilot_harness_collector_linux import (
    DefaultPilotHarnessCollectorActivationOperations,
)
from .pilot_harness_collector_terminal import (
    PilotHarnessCollectorTerminalResult,
    evaluate_pilot_harness_collector_terminal,
)
from .pilot_harness_deployment_plan import PilotHarnessDeploymentPlan
from .schemas.pilot_harness import PilotHarnessTransition
from .storage.jsonl_process_sensor_records import (
    ProcessSensorRecord,
    decode_process_sensor_record_line,
)


_MAX_STREAM_BYTES = 268_435_456
_MAX_STDERR_BYTES = 16_777_216


class PilotHarnessCollectorTerminalLinuxError(RuntimeError):
    """Raised when stopped collector artifacts cannot be captured safely."""


@dataclass(frozen=True)
class PilotHarnessLinuxCollectorTerminalCapture:
    process_stream_path: Path
    collector_stderr_path: Path
    stream_bytes: bytes
    stderr_bytes: bytes
    records: tuple[ProcessSensorRecord, ...]
    collector_returncode: int
    result: PilotHarnessCollectorTerminalResult
    captured_at_utc: datetime


def _stable_private_file(
    path: Path,
    *,
    maximum_bytes: int,
    allow_empty: bool,
) -> bytes:
    try:
        before = path.lstat()
    except OSError as exc:
        raise PilotHarnessCollectorTerminalLinuxError(
            f"collector artifact is missing: {path}"
        ) from exc
    if (
        stat.S_ISLNK(before.st_mode)
        or not stat.S_ISREG(before.st_mode)
        or stat.S_IMODE(before.st_mode) != 0o600
        or before.st_uid != os.geteuid()
        or before.st_size > maximum_bytes
        or (before.st_size == 0 and not allow_empty)
    ):
        raise PilotHarnessCollectorTerminalLinuxError(
            f"collector artifact is unsafe: {path}"
        )
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
        with os.fdopen(descriptor, "rb") as handle:
            payload = handle.read(maximum_bytes + 1)
            after = os.fstat(handle.fileno())
    except OSError as exc:
        raise PilotHarnessCollectorTerminalLinuxError(
            f"cannot read collector artifact: {path}"
        ) from exc
    if (
        (before.st_dev, before.st_ino, before.st_size)
        != (after.st_dev, after.st_ino, after.st_size)
        or len(payload) != before.st_size
    ):
        raise PilotHarnessCollectorTerminalLinuxError(
            f"collector artifact changed while reading: {path}"
        )
    return payload


def _decode_stream(payload: bytes) -> tuple[ProcessSensorRecord, ...]:
    records: list[ProcessSensorRecord] = []
    try:
        lines = payload.splitlines()
        if not lines or any(not line.strip() for line in lines):
            raise ValueError("empty stream or record")
        for line in lines:
            records.append(decode_process_sensor_record_line(line))
    except ValueError as exc:
        raise PilotHarnessCollectorTerminalLinuxError(
            "collector stream cannot be decoded"
        ) from exc
    return tuple(records)


def collect_pilot_harness_linux_collector_terminal(
    plan: PilotHarnessDeploymentPlan,
    active: PilotHarnessCollectorActiveCapture,
    workload_finished: PilotHarnessTransition,
    handle: PilotHarnessLinuxCollectorHandle,
    configuration: PilotHarnessCollectorConfiguration,
    *,
    clock: Callable[[], datetime],
) -> PilotHarnessLinuxCollectorTerminalCapture:
    """Read exact final artifacts after the owned collector has stopped."""

    if not isinstance(plan, PilotHarnessDeploymentPlan):
        raise TypeError("plan must be a PilotHarnessDeploymentPlan")
    if not isinstance(active, PilotHarnessCollectorActiveCapture):
        raise TypeError("active must be a PilotHarnessCollectorActiveCapture")
    if not isinstance(handle, PilotHarnessLinuxCollectorHandle):
        raise TypeError("handle must be a PilotHarnessLinuxCollectorHandle")
    if not isinstance(configuration, PilotHarnessCollectorConfiguration):
        raise TypeError("configuration must be a PilotHarnessCollectorConfiguration")
    try:
        configuration.process_stream_path.relative_to(plan.evidence_root)
        configuration.collector_stderr_path.relative_to(plan.evidence_root)
    except ValueError as exc:
        raise PilotHarnessCollectorTerminalLinuxError(
            "collector artifacts leave the protected evidence root"
        ) from exc
    if (
        active.process_stream_partial_path
        != configuration.process_stream_path.with_suffix(".partial")
        or handle.pid != active.collector_pid
        or handle.process_start_ticks != active.collector_start_ticks
        or handle.actual_affinity != active.actual_affinity
        or handle.process.pid != handle.pid
    ):
        raise PilotHarnessCollectorTerminalLinuxError(
            "stopped collector identity differs from active evidence"
        )
    returncode = handle.process.poll()
    if isinstance(returncode, bool) or not isinstance(returncode, int):
        raise PilotHarnessCollectorTerminalLinuxError(
            "collector has not reached a terminal process state"
        )
    partial = active.process_stream_partial_path
    if partial.exists() or partial.is_symlink():
        raise PilotHarnessCollectorTerminalLinuxError(
            "collector partial stream remains after shutdown"
        )
    stream_bytes = _stable_private_file(
        configuration.process_stream_path,
        maximum_bytes=_MAX_STREAM_BYTES,
        allow_empty=False,
    )
    stderr_bytes = _stable_private_file(
        configuration.collector_stderr_path,
        maximum_bytes=_MAX_STDERR_BYTES,
        allow_empty=True,
    )
    records = _decode_stream(stream_bytes)
    result = evaluate_pilot_harness_collector_terminal(
        plan,
        active,
        workload_finished,
        records,
        stream_bytes,
        collector_returncode=returncode,
    )
    return PilotHarnessLinuxCollectorTerminalCapture(
        configuration.process_stream_path,
        configuration.collector_stderr_path,
        stream_bytes,
        stderr_bytes,
        records,
        returncode,
        result,
        clock(),
    )


class DefaultPilotHarnessCollectorTerminalOperations:
    """Compose collector stop, stable capture, and independently verified storage."""

    def __init__(
        self,
        configuration: PilotHarnessCollectorConfiguration,
        *,
        collector_operations=None,
    ) -> None:
        if not isinstance(configuration, PilotHarnessCollectorConfiguration):
            raise TypeError("configuration must be a PilotHarnessCollectorConfiguration")
        self._configuration = configuration
        self._collector_operations = (
            collector_operations
            if collector_operations is not None
            else DefaultPilotHarnessCollectorActivationOperations()
        )

    def stop_collector(self, handle: PilotHarnessLinuxCollectorHandle) -> None:
        self._collector_operations.stop(handle)

    def capture(
        self,
        plan: PilotHarnessDeploymentPlan,
        active: PilotHarnessCollectorActiveCapture,
        workload_finished: PilotHarnessTransition,
        handle: PilotHarnessLinuxCollectorHandle,
    ) -> PilotHarnessLinuxCollectorTerminalCapture:
        return collect_pilot_harness_linux_collector_terminal(
            plan,
            active,
            workload_finished,
            handle,
            self._configuration,
            clock=self.clock,
        )

    def seal(
        self,
        plan: PilotHarnessDeploymentPlan,
        active: PilotHarnessCollectorActiveCapture,
        workload_finished: PilotHarnessTransition,
        capture: PilotHarnessLinuxCollectorTerminalCapture,
    ) -> str:
        from .storage.pilot_harness_collector_terminal_evidence_store import (
            materialize_pilot_harness_collector_terminal_evidence,
            verify_pilot_harness_collector_terminal_evidence,
        )

        digest = materialize_pilot_harness_collector_terminal_evidence(
            plan,
            active,
            workload_finished,
            capture,
        )
        verified = verify_pilot_harness_collector_terminal_evidence(
            plan,
            active,
            workload_finished,
        )
        if (
            verified.manifest_sha256 != digest
            or verified.stream_bytes != capture.stream_bytes
            or verified.stderr_bytes != capture.stderr_bytes
            or verified.result != capture.result
        ):
            raise PilotHarnessCollectorTerminalLinuxError(
                "sealed terminal evidence did not reload exactly"
            )
        return digest

    def clock(self) -> datetime:
        return datetime.now(timezone.utc)
