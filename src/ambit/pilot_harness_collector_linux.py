"""Linux command and active-prefix boundaries for the pilot process collector."""

from __future__ import annotations

import os
import select
import signal
import stat
import subprocess
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .pilot_harness_collector_activation import (
    PilotHarnessCollectorConfiguration,
    pilot_harness_cgroup_filesystem_path,
    pilot_harness_job_cgroup_name,
)
from .pilot_harness_deployment_plan import (
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
)
from .schemas.pilot_barrier import BarrierRecordType, PilotBarrierRecord
from .schemas.pilot_harness import PilotHarnessTransition
from .schemas.process_sensor_records import ProcessSensorContext, ProcessSensorHealth
from .storage.jsonl_process_sensor_records import (
    ProcessSensorRecordDecodeError,
    decode_process_sensor_record_line,
)
from .storage.pilot_harness_collector_active_store import (
    materialize_pilot_harness_collector_active,
    verify_pilot_harness_collector_active,
)
from .pilot_harness_job_release import (
    build_pilot_harness_job_release,
    publish_pilot_harness_job_release_as_uid,
)


class PilotHarnessCollectorLinuxError(RuntimeError):
    """Raised when Linux collector inputs or active bytes are unsafe."""


def _artifact(plan: PilotHarnessDeploymentPlan, role: PilotHarnessArtifactRole) -> Path:
    return next(binding.path for binding in plan.artifacts if binding.role is role)


def build_pilot_harness_collector_command(
    plan: PilotHarnessDeploymentPlan,
    ready: PilotBarrierRecord,
    configuration: PilotHarnessCollectorConfiguration,
    *,
    ready_fd: int,
) -> tuple[str, ...]:
    """Build the exact direct-exec collector command without a shell."""

    if not isinstance(plan, PilotHarnessDeploymentPlan):
        raise TypeError("plan must be a PilotHarnessDeploymentPlan")
    if (
        not isinstance(ready, PilotBarrierRecord)
        or ready.record_type is not BarrierRecordType.JOB_READY
        or ready.run_id != plan.run_id
        or ready.nonce != plan.nonce
    ):
        raise PilotHarnessCollectorLinuxError("job-ready record is not bound to plan")
    if not isinstance(configuration, PilotHarnessCollectorConfiguration):
        raise TypeError("configuration must be a PilotHarnessCollectorConfiguration")
    if isinstance(ready_fd, bool) or not isinstance(ready_fd, int) or ready_fd < 3:
        raise PilotHarnessCollectorLinuxError("ready_fd must be an inherited fd >= 3")
    partial_name = configuration.process_stream_path.with_suffix(".partial").name
    return (
        str(_artifact(plan, PilotHarnessArtifactRole.COLLECTOR)),
        "--bpf-object",
        str(_artifact(plan, PilotHarnessArtifactRole.BPF_OBJECT)),
        "--cluster",
        plan.cluster_name,
        "--target-cgroup",
        pilot_harness_cgroup_filesystem_path(
            pilot_harness_job_cgroup_name(
                ready.subject.cgroup_path,
                ready.subject.job_id,
            )
        ),
        "--scope",
        "descendants",
        "--ring-capacity-bytes",
        str(configuration.ring_capacity_bytes),
        "--drain-interval-us",
        str(configuration.drain_interval_microseconds),
        "--ready-fd",
        str(ready_fd),
        "--output-directory",
        str(configuration.process_stream_path.parent),
        "--partial-name",
        partial_name,
        "--final-name",
        configuration.process_stream_path.name,
    )


def read_pilot_harness_active_prefix(
    partial_path: Path,
    *,
    expected_owner_uid: int,
) -> tuple[ProcessSensorContext, ProcessSensorHealth, bytes, bytes]:
    """Read only the two fdatasync'd records preceding readiness announcement."""

    path = Path(partial_path)
    try:
        metadata = path.lstat()
    except OSError as exc:
        raise PilotHarnessCollectorLinuxError(
            "collector partial stream is missing"
        ) from exc
    if (
        stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISREG(metadata.st_mode)
        or stat.S_IMODE(metadata.st_mode) != 0o600
        or metadata.st_uid != expected_owner_uid
        or metadata.st_size <= 0
        or metadata.st_size > 16_777_216
    ):
        raise PilotHarnessCollectorLinuxError(
            "collector partial stream is unsafe"
        )
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
        with os.fdopen(descriptor, "rb") as handle:
            payload = handle.read(16_777_217)
    except OSError as exc:
        raise PilotHarnessCollectorLinuxError(
            "cannot read collector active prefix"
        ) from exc
    lines = payload.splitlines(keepends=True)
    if len(lines) < 2 or not lines[0].endswith(b"\n") or not lines[1].endswith(b"\n"):
        raise PilotHarnessCollectorLinuxError(
            "collector active prefix is incomplete"
        )
    try:
        context = decode_process_sensor_record_line(lines[0])
        started = decode_process_sensor_record_line(lines[1])
    except ProcessSensorRecordDecodeError as exc:
        raise PilotHarnessCollectorLinuxError(
            "collector active prefix is not canonical"
        ) from exc
    if not isinstance(context, ProcessSensorContext) or not isinstance(
        started, ProcessSensorHealth
    ):
        raise PilotHarnessCollectorLinuxError(
            "collector active prefix has wrong record kinds"
        )
    return context, started, lines[0], lines[1]


_READY_TOKEN = b"ambit-process-collector-ready-v0.1\n"


@dataclass
class PilotHarnessLinuxCollectorHandle:
    process: subprocess.Popen[bytes]
    ready_read_fd: int
    command_argv: tuple[str, ...]
    collector_cpu: int
    pid: int
    stop_timeout_seconds: int
    process_start_ticks: int = 0
    actual_affinity: tuple[int, ...] = ()


def _process_start_ticks(pid: int) -> int:
    try:
        payload = Path(f"/proc/{pid}/stat").read_bytes()
        text = payload.decode("ascii")
        close = text.rfind(")")
        value = int(text[close + 1 :].split()[19])
    except (OSError, UnicodeError, ValueError, IndexError) as exc:
        raise PilotHarnessCollectorLinuxError(
            "cannot establish collector process start time"
        ) from exc
    if value <= 0:
        raise PilotHarnessCollectorLinuxError(
            "collector process start time is invalid"
        )
    return value


def _read_cgroup_directory_id(path: str) -> int:
    """Independently resolve the live cgroup-v2 directory identity."""

    try:
        metadata = os.stat(path, follow_symlinks=False)
    except OSError as exc:
        raise PilotHarnessCollectorLinuxError(
            "cannot independently inspect collector target cgroup"
        ) from exc
    if (
        not stat.S_ISDIR(metadata.st_mode)
        or metadata.st_uid != 0
        or metadata.st_ino <= 0
    ):
        raise PilotHarnessCollectorLinuxError(
            "collector target cgroup is not a root-owned directory"
        )
    return metadata.st_ino


def _read_ready(descriptor: int, timeout_seconds: int) -> bytes:
    deadline = time.monotonic() + timeout_seconds
    chunks: list[bytes] = []
    try:
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise PilotHarnessCollectorLinuxError(
                    "collector readiness timed out"
                )
            readable, _, _ = select.select((descriptor,), (), (), remaining)
            if not readable:
                raise PilotHarnessCollectorLinuxError(
                    "collector readiness timed out"
                )
            chunk = os.read(descriptor, 4096)
            if not chunk:
                return b"".join(chunks)
            chunks.append(chunk)
            if sum(len(value) for value in chunks) > 4096:
                raise PilotHarnessCollectorLinuxError(
                    "collector readiness response is oversized"
                )
    finally:
        os.close(descriptor)


class DefaultPilotHarnessCollectorActivationOperations:
    """Own one pinned Linux collector until the next workflow slice consumes it."""

    def start(
        self,
        plan: PilotHarnessDeploymentPlan,
        ready: PilotBarrierRecord,
        configuration: PilotHarnessCollectorConfiguration,
    ) -> PilotHarnessLinuxCollectorHandle:
        if os.geteuid() != 0:
            raise PilotHarnessCollectorLinuxError(
                "collector activation requires root"
            )
        directory = configuration.process_stream_path.parent
        try:
            directory.relative_to(plan.evidence_root)
            configuration.collector_stderr_path.relative_to(directory)
        except ValueError as exc:
            raise PilotHarnessCollectorLinuxError(
                "collector outputs must remain below the protected evidence root"
            ) from exc
        try:
            directory.mkdir(mode=0o700)
            os.chmod(directory, 0o700)
        except OSError as exc:
            raise PilotHarnessCollectorLinuxError(
                "collector output directory already exists or cannot be created"
            ) from exc
        ready_read, ready_write = os.pipe()
        stderr_flags = (
            os.O_WRONLY
            | os.O_CREAT
            | os.O_EXCL
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0)
        )
        try:
            stderr_fd = os.open(
                configuration.collector_stderr_path,
                stderr_flags,
                0o600,
            )
            os.fchmod(stderr_fd, 0o600)
        except OSError as exc:
            os.close(ready_read)
            os.close(ready_write)
            raise PilotHarnessCollectorLinuxError(
                "cannot create collector stderr evidence"
            ) from exc
        command = build_pilot_harness_collector_command(
            plan,
            ready,
            configuration,
            ready_fd=ready_write,
        )

        def pin_collector() -> None:
            os.sched_setaffinity(0, {configuration.collector_cpu})

        try:
            process = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=stderr_fd,
                pass_fds=(ready_write,),
                preexec_fn=pin_collector,
                shell=False,
                close_fds=True,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            os.close(ready_read)
            raise PilotHarnessCollectorLinuxError("cannot start collector") from exc
        finally:
            os.close(stderr_fd)
            os.close(ready_write)
        return PilotHarnessLinuxCollectorHandle(
            process=process,
            ready_read_fd=ready_read,
            command_argv=command,
            collector_cpu=configuration.collector_cpu,
            pid=process.pid,
            stop_timeout_seconds=configuration.stop_timeout_seconds,
        )

    def wait_ready(
        self,
        handle: PilotHarnessLinuxCollectorHandle,
        timeout_seconds: int,
    ) -> None:
        if handle.ready_read_fd < 0:
            raise PilotHarnessCollectorLinuxError(
                "collector readiness descriptor was already consumed"
            )
        descriptor = handle.ready_read_fd
        handle.ready_read_fd = -1
        payload = _read_ready(descriptor, timeout_seconds)
        if payload != _READY_TOKEN or handle.process.poll() is not None:
            raise PilotHarnessCollectorLinuxError(
                "collector did not enter the active state"
            )
        try:
            affinity = tuple(sorted(os.sched_getaffinity(handle.pid)))
        except OSError as exc:
            raise PilotHarnessCollectorLinuxError(
                "cannot verify collector affinity"
            ) from exc
        if affinity != (handle.collector_cpu,):
            raise PilotHarnessCollectorLinuxError(
                "collector affinity is not the requested singleton CPU"
            )
        handle.actual_affinity = affinity
        handle.process_start_ticks = _process_start_ticks(handle.pid)

    def capture(
        self,
        plan: PilotHarnessDeploymentPlan,
        ready: PilotBarrierRecord,
        configuration: PilotHarnessCollectorConfiguration,
        handle: PilotHarnessLinuxCollectorHandle,
    ):
        from .pilot_harness_collector_activation import (
            PilotHarnessCollectorActiveCapture,
        )
        from .pilot_harness_deployment_plan import (
            pilot_harness_deployment_plan_sha256,
        )

        partial = configuration.process_stream_path.with_suffix(".partial")
        context, started, context_bytes, started_bytes = (
            read_pilot_harness_active_prefix(partial, expected_owner_uid=0)
        )
        expected_target_path = pilot_harness_cgroup_filesystem_path(
            pilot_harness_job_cgroup_name(
                ready.subject.cgroup_path,
                ready.subject.job_id,
            )
        )
        if (
            context.target_cgroup_path != expected_target_path
            or context.target_cgroup_id
            != _read_cgroup_directory_id(expected_target_path)
        ):
            raise PilotHarnessCollectorLinuxError(
                "collector context does not match independent cgroup identity"
            )
        return PilotHarnessCollectorActiveCapture(
            run_id=plan.run_id,
            nonce=plan.nonce,
            plan_sha256=pilot_harness_deployment_plan_sha256(plan),
            job_id=ready.subject.job_id,
            node_name=ready.subject.node_name,
            collector_pid=handle.pid,
            collector_start_ticks=handle.process_start_ticks,
            actual_affinity=handle.actual_affinity,
            command_argv=handle.command_argv,
            process_stream_partial_path=partial,
            context_record=context,
            started_record=started,
            context_record_bytes=context_bytes,
            started_record_bytes=started_bytes,
            captured_at_utc=self.clock(),
        )

    def seal(self, plan, ready, capture) -> str:
        materialize_pilot_harness_collector_active(plan, ready, capture)
        verified = verify_pilot_harness_collector_active(plan, ready)
        if verified.capture != capture:
            raise PilotHarnessCollectorLinuxError(
                "sealed collector-active evidence did not reload exactly"
            )
        return verified.durable_context_sha256

    def publish_release(
        self,
        plan: PilotHarnessDeploymentPlan,
        ready: PilotBarrierRecord,
        capture,
        digest: str,
        identity: PilotHarnessTransition,
        uid: int,
    ) -> PilotBarrierRecord:
        record = build_pilot_harness_job_release(
            plan,
            ready,
            identity,
            sensor_instance_id=capture.context_record.sensor_instance_id,
            durable_context_sha256=digest,
            created_at_utc=self.clock(),
        )
        publish_pilot_harness_job_release_as_uid(
            plan.coordination_root,
            record,
            uid,
        )
        return record

    def ensure_alive(self, handle: PilotHarnessLinuxCollectorHandle) -> None:
        if (
            handle.process.poll() is not None
            or handle.process.pid != handle.pid
            or _process_start_ticks(handle.pid) != handle.process_start_ticks
            or tuple(sorted(os.sched_getaffinity(handle.pid)))
            != handle.actual_affinity
        ):
            raise PilotHarnessCollectorLinuxError(
                "process collector identity or liveness changed"
            )

    def stop(self, handle: PilotHarnessLinuxCollectorHandle) -> None:
        if handle.ready_read_fd >= 0:
            os.close(handle.ready_read_fd)
            handle.ready_read_fd = -1
        if handle.process.poll() is None:
            handle.process.send_signal(signal.SIGTERM)
        try:
            handle.process.communicate(timeout=handle.stop_timeout_seconds)
        except subprocess.TimeoutExpired as exc:
            handle.process.kill()
            handle.process.communicate()
            raise PilotHarnessCollectorLinuxError(
                "collector did not stop before timeout"
            ) from exc
        if handle.process.returncode not in (0, 4):
            raise PilotHarnessCollectorLinuxError(
                "collector did not seal a terminal stream"
            )

    def clock(self) -> datetime:
        return datetime.now(timezone.utc)
