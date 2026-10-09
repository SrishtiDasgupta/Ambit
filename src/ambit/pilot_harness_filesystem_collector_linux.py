"""Linux activation and durable readiness evidence for the pilot filesystem sensor."""

from __future__ import annotations

import hashlib
import json
import os
import select
import signal
import stat
import subprocess
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .filesystem_sensor_abi import FILESYSTEM_SENSOR_PATH_CAPACITY_V01
from .pilot_filesystem_channel_plan import (
    PilotFilesystemChannelPlan,
    pilot_filesystem_channel_plan_sha256,
)
from .pilot_harness_collector_activation import (
    pilot_harness_cgroup_filesystem_path,
    pilot_harness_job_cgroup_name,
)
from .pilot_harness_deployment_plan import (
    PilotHarnessDeploymentPlan,
    pilot_harness_deployment_plan_sha256,
)
from .schemas.filesystem_sensor_records import (
    FilesystemSensorContext,
    FilesystemSensorHealth,
    FilesystemSensorScopeMatch,
    FilesystemSensorScopeType,
    FilesystemSensorStatus,
)
from .schemas.pilot_barrier import BarrierRecordType, PilotBarrierRecord
from .storage.jsonl_filesystem_sensor_records import (
    decode_filesystem_sensor_record,
    encode_filesystem_sensor_record,
)


class PilotHarnessFilesystemCollectorError(RuntimeError):
    """Raised when filesystem collection cannot safely become release-ready."""


_READY_TOKEN = b"1"
_ACTIVE_CONTEXT = "active-context.jsonl"
_ACTIVE_MANIFEST = "active-context-manifest.json"


def _sha256(path: Path, field: str) -> str:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise PilotHarnessFilesystemCollectorError(f"cannot read {field}") from exc
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_size <= 0:
            raise PilotHarnessFilesystemCollectorError(f"{field} is not a regular file")
        digest = hashlib.sha256()
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    identity = lambda value: (
        value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns, value.st_ctime_ns
    )
    if identity(before) != identity(after):
        raise PilotHarnessFilesystemCollectorError(f"{field} changed while read")
    return digest.hexdigest()


def _write_once(path: Path, payload: bytes) -> None:
    flags = (
        os.O_WRONLY | os.O_CREAT | os.O_EXCL |
        getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    )
    try:
        descriptor = os.open(path, flags, 0o600)
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        directory = os.open(
            path.parent,
            os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_CLOEXEC", 0),
        )
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    except OSError as exc:
        raise PilotHarnessFilesystemCollectorError(
            f"cannot seal filesystem collector evidence: {path.name}"
        ) from exc


def _job_target(ready: PilotBarrierRecord) -> Path:
    return Path(
        pilot_harness_cgroup_filesystem_path(
            pilot_harness_job_cgroup_name(
                ready.subject.cgroup_path,
                ready.subject.job_id,
            )
        )
    )


def _target_id(path: Path) -> int:
    try:
        metadata = path.stat(follow_symlinks=False)
    except OSError as exc:
        raise PilotHarnessFilesystemCollectorError(
            "cannot inspect filesystem collector target cgroup"
        ) from exc
    if not stat.S_ISDIR(metadata.st_mode) or metadata.st_uid != 0 or metadata.st_ino <= 0:
        raise PilotHarnessFilesystemCollectorError(
            "filesystem collector target is not a root-owned cgroup directory"
        )
    return metadata.st_ino


def _validate_plan(
    deployment: PilotHarnessDeploymentPlan,
    channel: PilotFilesystemChannelPlan,
    ready: PilotBarrierRecord,
) -> None:
    if not isinstance(deployment, PilotHarnessDeploymentPlan):
        raise TypeError("deployment must be PilotHarnessDeploymentPlan")
    if not isinstance(channel, PilotFilesystemChannelPlan):
        raise TypeError("channel must be PilotFilesystemChannelPlan")
    if (
        not isinstance(ready, PilotBarrierRecord)
        or ready.record_type is not BarrierRecordType.JOB_READY
        or ready.run_id != deployment.run_id
        or ready.nonce != deployment.nonce
        or channel.run_id != deployment.run_id
        or channel.nonce != deployment.nonce
        or channel.deployment_plan_sha256
        != pilot_harness_deployment_plan_sha256(deployment)
    ):
        raise PilotHarnessFilesystemCollectorError(
            "filesystem channel is not bound to the verified pilot job"
        )
    for path in (
        channel.raw_path,
        channel.terminal_path,
        channel.jsonl_path,
        channel.stderr_path,
    ):
        try:
            path.relative_to(deployment.evidence_root)
        except ValueError as exc:
            raise PilotHarnessFilesystemCollectorError(
                "filesystem evidence escapes the protected run root"
            ) from exc
    if (
        _sha256(channel.collector_path, "filesystem collector")
        != channel.collector_sha256
        or _sha256(channel.bpf_object_path, "filesystem BPF object")
        != channel.bpf_object_sha256
    ):
        raise PilotHarnessFilesystemCollectorError(
            "filesystem runtime bytes disagree with the admitted channel"
        )


def build_pilot_filesystem_collector_command(
    deployment: PilotHarnessDeploymentPlan,
    channel: PilotFilesystemChannelPlan,
    ready: PilotBarrierRecord,
    *,
    target_cgroup_id: int,
    ready_fd: int,
) -> tuple[str, ...]:
    """Build the exact direct-exec command for the admitted filesystem collector."""

    _validate_plan(deployment, channel, ready)
    if (
        isinstance(target_cgroup_id, bool)
        or not isinstance(target_cgroup_id, int)
        or target_cgroup_id <= 0
        or isinstance(ready_fd, bool)
        or not isinstance(ready_fd, int)
        or ready_fd < 3
    ):
        raise PilotHarnessFilesystemCollectorError("collector identity inputs are invalid")
    return (
        str(channel.collector_path),
        str(channel.bpf_object_path),
        str(_job_target(ready)),
        str(target_cgroup_id),
        channel.scope_match,
        str(channel.ring_capacity_bytes),
        str(channel.drain_interval_microseconds),
        str(channel.raw_path),
        str(channel.terminal_path),
        str(ready_fd),
    )


@dataclass
class PilotFilesystemCollectorHandle:
    process: subprocess.Popen[bytes]
    ready_read_fd: int
    command_argv: tuple[str, ...]
    target_cgroup_path: Path
    target_cgroup_id: int
    sensor_instance_id: str
    started_at_utc: datetime
    started_boot_ns: int
    stop_timeout_seconds: int
    process_start_ticks: int = 0

    @property
    def pid(self) -> int:
        return self.process.pid


@dataclass(frozen=True)
class PilotFilesystemCollectorActiveCapture:
    run_id: str
    nonce: str
    deployment_plan_sha256: str
    channel_plan_sha256: str
    job_id: int
    node_name: str
    collector_pid: int
    collector_start_ticks: int
    command_argv: tuple[str, ...]
    context_record: FilesystemSensorContext
    started_record: FilesystemSensorHealth
    context_record_bytes: bytes
    started_record_bytes: bytes


def _start_ticks(pid: int) -> int:
    try:
        text = Path(f"/proc/{pid}/stat").read_text(encoding="ascii")
        close = text.rfind(")")
        value = int(text[close + 1:].split()[19])
    except (OSError, UnicodeError, ValueError, IndexError) as exc:
        raise PilotHarnessFilesystemCollectorError(
            "cannot establish filesystem collector process start time"
        ) from exc
    if value <= 0:
        raise PilotHarnessFilesystemCollectorError("collector start time is invalid")
    return value


def _read_ready(descriptor: int, timeout_seconds: int) -> bytes:
    try:
        readable, _, _ = select.select((descriptor,), (), (), timeout_seconds)
        if not readable:
            raise PilotHarnessFilesystemCollectorError(
                "filesystem collector readiness timed out"
            )
        return os.read(descriptor, 2)
    finally:
        os.close(descriptor)


class DefaultPilotFilesystemCollectorOperations:
    """Own one admitted filesystem collector from start through terminal stop."""

    def start(
        self,
        deployment: PilotHarnessDeploymentPlan,
        channel: PilotFilesystemChannelPlan,
        ready: PilotBarrierRecord,
        *,
        readiness_timeout_seconds: int,
        stop_timeout_seconds: int,
    ) -> PilotFilesystemCollectorHandle:
        if os.geteuid() != 0:
            raise PilotHarnessFilesystemCollectorError(
                "filesystem collector activation requires root"
            )
        if readiness_timeout_seconds <= 0 or stop_timeout_seconds <= 0:
            raise PilotHarnessFilesystemCollectorError("collector timeout is invalid")
        _validate_plan(deployment, channel, ready)
        directory = channel.raw_path.parent
        if directory.exists() or directory.is_symlink():
            raise PilotHarnessFilesystemCollectorError(
                "filesystem collector evidence directory already exists"
            )
        directory.mkdir(mode=0o700)
        os.chmod(directory, 0o700)
        target = _job_target(ready)
        target_id = _target_id(target)
        sensor_instance_id = f"filesystem-sensor:{uuid.uuid4()}"
        started_at_utc = datetime.now(timezone.utc)
        started_boot_ns = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
        ready_read, ready_write = os.pipe()
        stderr_fd = -1
        try:
            stderr_fd = os.open(
                channel.stderr_path,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL |
                getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0),
                0o600,
            )
            command = build_pilot_filesystem_collector_command(
                deployment,
                channel,
                ready,
                target_cgroup_id=target_id,
                ready_fd=ready_write,
            )
            handle = PilotFilesystemCollectorHandle(
                process=subprocess.Popen(
                    command,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=stderr_fd,
                    pass_fds=(ready_write,),
                    close_fds=True,
                    shell=False,
                ),
                ready_read_fd=ready_read,
                command_argv=command,
                target_cgroup_path=target,
                target_cgroup_id=target_id,
                sensor_instance_id=sensor_instance_id,
                started_at_utc=started_at_utc,
                started_boot_ns=started_boot_ns,
                stop_timeout_seconds=stop_timeout_seconds,
            )
        except Exception:
            os.close(ready_read)
            raise
        finally:
            if stderr_fd >= 0:
                os.close(stderr_fd)
            os.close(ready_write)
        try:
            token = _read_ready(handle.ready_read_fd, readiness_timeout_seconds)
            handle.ready_read_fd = -1
            if token != _READY_TOKEN or handle.process.poll() is not None:
                raise PilotHarnessFilesystemCollectorError(
                    "filesystem collector did not enter the active state"
                )
            handle.process_start_ticks = _start_ticks(handle.pid)
        except Exception:
            handle.ready_read_fd = -1
            try:
                self.stop(handle)
            except Exception:
                pass
            raise
        return handle

    def capture(
        self,
        deployment: PilotHarnessDeploymentPlan,
        channel: PilotFilesystemChannelPlan,
        ready: PilotBarrierRecord,
        handle: PilotFilesystemCollectorHandle,
    ) -> PilotFilesystemCollectorActiveCapture:
        _validate_plan(deployment, channel, ready)
        if handle.process.poll() is not None:
            raise PilotHarnessFilesystemCollectorError("filesystem collector exited")
        raw = channel.raw_path.lstat()
        if (
            not stat.S_ISREG(raw.st_mode)
            or stat.S_IMODE(raw.st_mode) != 0o600
            or raw.st_uid != 0
        ):
            raise PilotHarnessFilesystemCollectorError("filesystem raw stream is unsafe")
        context = FilesystemSensorContext(
            sensor_instance_id=handle.sensor_instance_id,
            cluster_name=deployment.cluster_name,
            node_name=ready.subject.node_name,
            collector_pid=handle.pid,
            collector_euid=0,
            boot_id=ready.subject.boot_id,
            sensor_name="ambit-filesystem-collector",
            sensor_version="0.1",
            sensor_binary_sha256=channel.collector_sha256,
            kernel_release=os.uname().release,
            btf_sha256=_sha256(Path("/sys/kernel/btf/vmlinux"), "kernel BTF"),
            capture_contract="ambit.filesystem-capture/v0.1",
            scope_type=FilesystemSensorScopeType.CGROUP_V2,
            scope_match=FilesystemSensorScopeMatch.TARGET_AND_DESCENDANTS,
            ring_buffer_capacity_bytes=channel.ring_capacity_bytes,
            drain_interval_microseconds=channel.drain_interval_microseconds,
            maximum_path_bytes=FILESYSTEM_SENSOR_PATH_CAPACITY_V01,
            target_cgroup_id=handle.target_cgroup_id,
            target_cgroup_path=str(handle.target_cgroup_path),
            started_at_utc=handle.started_at_utc,
            started_boot_ns=handle.started_boot_ns,
        )
        started = FilesystemSensorHealth(
            sensor_instance_id=context.sensor_instance_id,
            status=FilesystemSensorStatus.STARTED,
            boot_ns=context.started_boot_ns,
            syscall_entries_observed=0,
            objects_enriched=0,
            syscall_exits_observed=0,
            kernel_operations_observed=0,
            ring_events_submitted=0,
            ring_reservation_failures=0,
            userspace_events_received=0,
            abi_records_rejected=0,
            events_written=0,
            userspace_write_failures=0,
            pending_misses=0,
            pending_update_failures=0,
            error_code=None,
        )
        return PilotFilesystemCollectorActiveCapture(
            run_id=deployment.run_id,
            nonce=deployment.nonce,
            deployment_plan_sha256=pilot_harness_deployment_plan_sha256(deployment),
            channel_plan_sha256=pilot_filesystem_channel_plan_sha256(channel),
            job_id=ready.subject.job_id,
            node_name=ready.subject.node_name,
            collector_pid=handle.pid,
            collector_start_ticks=handle.process_start_ticks,
            command_argv=handle.command_argv,
            context_record=context,
            started_record=started,
            context_record_bytes=encode_filesystem_sensor_record(context),
            started_record_bytes=encode_filesystem_sensor_record(started),
        )

    def seal(
        self,
        deployment: PilotHarnessDeploymentPlan,
        channel: PilotFilesystemChannelPlan,
        ready: PilotBarrierRecord,
        capture: PilotFilesystemCollectorActiveCapture,
    ) -> str:
        _validate_plan(deployment, channel, ready)
        context = decode_filesystem_sensor_record(capture.context_record_bytes)
        started = decode_filesystem_sensor_record(capture.started_record_bytes)
        expected_target = _job_target(ready)
        command = capture.command_argv
        if (
            context != capture.context_record
            or started != capture.started_record
            or capture.run_id != deployment.run_id
            or capture.nonce != deployment.nonce
            or capture.deployment_plan_sha256
            != pilot_harness_deployment_plan_sha256(deployment)
            or capture.channel_plan_sha256
            != pilot_filesystem_channel_plan_sha256(channel)
            or capture.job_id != ready.subject.job_id
            or capture.node_name != ready.subject.node_name
            or capture.collector_pid != context.collector_pid
            or capture.collector_start_ticks <= 0
            or len(command) != 10
            or command[0] != str(channel.collector_path)
            or command[1] != str(channel.bpf_object_path)
            or command[2] != str(expected_target)
            or command[3] != str(context.target_cgroup_id)
            or command[4] != channel.scope_match
            or command[5] != str(channel.ring_capacity_bytes)
            or command[6] != str(channel.drain_interval_microseconds)
            or command[7] != str(channel.raw_path)
            or command[8] != str(channel.terminal_path)
            or context.cluster_name != deployment.cluster_name
            or context.node_name != ready.subject.node_name
            or context.boot_id != ready.subject.boot_id
            or context.collector_euid != 0
            or context.sensor_name != "ambit-filesystem-collector"
            or context.sensor_version != "0.1"
            or context.sensor_binary_sha256 != channel.collector_sha256
            or context.scope_type is not FilesystemSensorScopeType.CGROUP_V2
            or context.scope_match
            is not FilesystemSensorScopeMatch.TARGET_AND_DESCENDANTS
            or context.ring_buffer_capacity_bytes != channel.ring_capacity_bytes
            or context.drain_interval_microseconds
            != channel.drain_interval_microseconds
            or context.maximum_path_bytes != FILESYSTEM_SENSOR_PATH_CAPACITY_V01
            or context.target_cgroup_id <= 0
            or context.target_cgroup_path != str(expected_target)
            or started.sensor_instance_id != context.sensor_instance_id
            or started.status is not FilesystemSensorStatus.STARTED
            or started.boot_ns < context.started_boot_ns
            or started.error_code is not None
        ):
            raise PilotHarnessFilesystemCollectorError(
                "filesystem active capture is not bound to the verified job"
            )
        active_path = channel.raw_path.parent / _ACTIVE_CONTEXT
        manifest_path = channel.raw_path.parent / _ACTIVE_MANIFEST
        payload = capture.context_record_bytes + capture.started_record_bytes
        _write_once(active_path, payload)
        digest = hashlib.sha256(capture.context_record_bytes).hexdigest()
        manifest = {
            "active_context_sha256": hashlib.sha256(payload).hexdigest(),
            "active_context_size_bytes": len(payload),
            "channel_plan_sha256": capture.channel_plan_sha256,
            "context_record_sha256": digest,
            "deployment_plan_sha256": capture.deployment_plan_sha256,
            "job_id": capture.job_id,
            "nonce": capture.nonce,
            "run_id": capture.run_id,
            "schema_version": "ambit.pilot-filesystem-collector-active/v0.1",
        }
        _write_once(
            manifest_path,
            (json.dumps(manifest, sort_keys=True, separators=(",", ":")) + "\n").encode(),
        )
        if active_path.read_bytes() != payload:
            raise PilotHarnessFilesystemCollectorError(
                "sealed filesystem active evidence did not reload exactly"
            )
        return digest

    def ensure_alive(self, handle: PilotFilesystemCollectorHandle) -> None:
        if handle.process.poll() is not None:
            raise PilotHarnessFilesystemCollectorError(
                "filesystem collector is no longer active"
            )

    def stop(self, handle: PilotFilesystemCollectorHandle) -> None:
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
            raise PilotHarnessFilesystemCollectorError(
                "filesystem collector did not stop before timeout"
            ) from exc
        if handle.process.returncode not in (0, 1):
            raise PilotHarnessFilesystemCollectorError(
                "filesystem collector did not produce a terminal result"
            )

    def capture_terminal(
        self,
        deployment: PilotHarnessDeploymentPlan,
        channel: PilotFilesystemChannelPlan,
        active: PilotFilesystemCollectorActiveCapture,
        workload_finished,
        handle: PilotFilesystemCollectorHandle,
    ):
        """Reconstruct the final canonical stream after the owned stop."""

        from .pilot_harness_filesystem_collector_terminal import (
            collect_pilot_harness_filesystem_collector_terminal,
        )

        return collect_pilot_harness_filesystem_collector_terminal(
            deployment,
            channel,
            active,
            workload_finished,
            handle,
        )

    def seal_terminal(
        self,
        deployment: PilotHarnessDeploymentPlan,
        channel: PilotFilesystemChannelPlan,
        active: PilotFilesystemCollectorActiveCapture,
        workload_finished,
        capture,
    ) -> str:
        """Seal and independently reload the filesystem terminal package."""

        from .pilot_harness_filesystem_collector_terminal import (
            materialize_pilot_harness_filesystem_collector_terminal,
        )

        return materialize_pilot_harness_filesystem_collector_terminal(
            deployment,
            channel,
            active,
            workload_finished,
            capture,
        )
