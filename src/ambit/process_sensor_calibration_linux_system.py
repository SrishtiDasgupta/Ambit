"""Deterministic command and output contracts for the real Linux backend."""

from __future__ import annotations

import json
import hashlib
import os
import re
import select
import signal
import socket
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .process_sensor_calibration_linux import (
    CollectorLaunchRequest,
    WorkloadLaunchRequest,
)
from .schemas.process_sensor_calibration import StressWorkloadProfile
from .schemas.process_sensor_records import ProcessSensorScopeMatch


_LAUNCH_STATUS_RE = re.compile(
    rb"ambit-calibration-launch-ready-v0\.1 cpu=([0-9]+)\n"
)
_CGROUP_ID_RE = re.compile(rb"ambit-cgroup-id-v0\.1 ([0-9]+)\n")
_PROGRAM_NAMES = {"on_process_fork", "on_process_exec", "on_process_exit"}
_COLLECTOR_EXIT_CLEAN = 0
_COLLECTOR_EXIT_FAILED_TRACE = 4
_COLLECTOR_FINALIZED_EXIT_CODES = frozenset(
    (_COLLECTOR_EXIT_CLEAN, _COLLECTOR_EXIT_FAILED_TRACE)
)


class LinuxCalibrationSystemError(RuntimeError):
    """Raised when a real Linux backend boundary violates its strict contract."""


@dataclass(frozen=True)
class SystemLinuxBackendConfiguration:
    """Trusted executable and host-file locations for the system backend."""

    launcher_executable: Path
    cgroup_probe_executable: Path
    bpftool_executable: Path
    boot_id_path: Path
    kernel_btf_path: Path
    launch_timeout_seconds: int

    def __post_init__(self) -> None:
        for field in (
            "launcher_executable",
            "cgroup_probe_executable",
            "bpftool_executable",
            "boot_id_path",
            "kernel_btf_path",
        ):
            value = getattr(self, field)
            if not isinstance(value, Path) or not value.is_absolute():
                raise LinuxCalibrationSystemError(
                    f"{field} must be an absolute Path"
                )
        if (
            not isinstance(self.launch_timeout_seconds, int)
            or isinstance(self.launch_timeout_seconds, bool)
            or self.launch_timeout_seconds < 1
        ):
            raise LinuxCalibrationSystemError(
                "launch_timeout_seconds must be a positive integer"
            )


@dataclass
class SystemCollectorHandle:
    """Owned collector process and its still-pending readiness descriptor."""

    process: subprocess.Popen[bytes]
    ready_read_fd: int
    actual_affinity: tuple[int, ...]


def _fd(value: int, field: str) -> str:
    if not isinstance(value, int) or isinstance(value, bool) or value < 3:
        raise LinuxCalibrationSystemError(f"{field} must be an inherited fd >= 3")
    return str(value)


def build_collector_command(
    request: CollectorLaunchRequest,
    *,
    launcher_executable: Path,
    launch_status_fd: int,
    collector_ready_fd: int,
) -> tuple[str, ...]:
    """Build the complete launcher and collector argv without a shell."""

    scope = (
        "exact"
        if request.scope_match is ProcessSensorScopeMatch.EXACT
        else "descendants"
    )
    partial_name = request.process_stream_path.with_suffix(".partial").name
    return (
        str(launcher_executable),
        "--cpu",
        str(request.cpu),
        "--status-fd",
        _fd(launch_status_fd, "launch_status_fd"),
        "--",
        str(request.executable),
        "--bpf-object",
        str(request.bpf_object),
        "--cluster",
        request.cluster_name,
        "--target-cgroup",
        str(request.target_cgroup),
        "--scope",
        scope,
        "--ring-capacity-bytes",
        str(request.ring_capacity_bytes),
        "--drain-interval-us",
        str(request.drain_interval_microseconds),
        "--ready-fd",
        _fd(collector_ready_fd, "collector_ready_fd"),
        "--output-directory",
        str(request.process_stream_path.parent),
        "--partial-name",
        partial_name,
        "--final-name",
        request.process_stream_path.name,
    )


def build_workload_command(
    request: WorkloadLaunchRequest,
    *,
    launcher_executable: Path,
    launch_status_fd: int,
) -> tuple[str, ...]:
    """Build the complete launcher and deterministic-workload argv."""

    workload = request.workload
    arguments: tuple[str, ...]
    if workload.profile is StressWorkloadProfile.SEQUENTIAL:
        assert workload.operation_count is not None
        arguments = (
            "--profile",
            "sequential",
            "--operations",
            str(workload.operation_count),
        )
    elif workload.profile is StressWorkloadProfile.BURST:
        assert workload.operation_count is not None
        assert workload.burst_size is not None
        arguments = (
            "--profile",
            "burst",
            "--operations",
            str(workload.operation_count),
            "--burst-size",
            str(workload.burst_size),
        )
    else:
        assert workload.worker_count is not None
        assert workload.execs_per_worker is not None
        arguments = (
            "--profile",
            "exec-heavy",
            "--workers",
            str(workload.worker_count),
            "--execs-per-worker",
            str(workload.execs_per_worker),
        )
    return (
        str(launcher_executable),
        "--cpu",
        str(request.cpu),
        "--status-fd",
        _fd(launch_status_fd, "launch_status_fd"),
        "--",
        str(request.executable),
        "--cgroup",
        str(request.workload_cgroup),
        *arguments,
    )


def parse_launch_status(payload: bytes, *, requested_cpu: int) -> tuple[int, ...]:
    """Decode the launcher's exact, versioned affinity acknowledgement."""

    if not isinstance(payload, bytes):
        raise LinuxCalibrationSystemError("launch status must be bytes")
    matched = _LAUNCH_STATUS_RE.fullmatch(payload)
    if matched is None:
        raise LinuxCalibrationSystemError("invalid launch status token")
    actual = int(matched.group(1))
    if actual != requested_cpu:
        raise LinuxCalibrationSystemError(
            "verified launch affinity does not match the requested CPU"
        )
    return (actual,)


def parse_cgroup_identity(payload: bytes) -> int:
    """Decode one exact cgroup identity helper response."""

    if not isinstance(payload, bytes):
        raise LinuxCalibrationSystemError("cgroup identity must be bytes")
    matched = _CGROUP_ID_RE.fullmatch(payload)
    if matched is None:
        raise LinuxCalibrationSystemError("invalid cgroup identity response")
    identity = int(matched.group(1))
    if identity < 1 or identity > (1 << 64) - 1:
        raise LinuxCalibrationSystemError("cgroup identity is outside uint64")
    return identity


def _inventory_document(payload: bytes, kind: str) -> list[dict[str, Any]]:
    try:
        value = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LinuxCalibrationSystemError(f"invalid bpftool {kind} JSON") from exc
    if not isinstance(value, list):
        raise LinuxCalibrationSystemError(f"bpftool {kind} JSON must be an array")
    result: list[dict[str, Any]] = []
    for item in value:
        if not isinstance(item, dict):
            raise LinuxCalibrationSystemError(
                f"bpftool {kind} entry must be an object"
            )
        identifier = item.get("id")
        name = item.get("name")
        if (
            not isinstance(identifier, int)
            or isinstance(identifier, bool)
            or identifier < 1
        ):
            raise LinuxCalibrationSystemError(
                f"bpftool {kind} entry lacks a valid id"
            )
        if name is not None and not isinstance(name, str):
            raise LinuxCalibrationSystemError(
                f"bpftool {kind} entry has an invalid name"
            )
        normalized = dict(item)
        normalized["name"] = "" if name is None else name
        result.append(normalized)
    return result


def parse_bpf_inventory(
    program_payload: bytes, map_payload: bytes
) -> tuple[str, ...]:
    """Return the sorted AMBIT-only BPF program/map inventory."""

    selected: list[str] = []
    for kind, payload in (("prog", program_payload), ("map", map_payload)):
        for item in _inventory_document(payload, kind):
            name = item["name"]
            if name in _PROGRAM_NAMES or name.startswith("ambit_"):
                selected.append(f"{kind}:{item['id']}:{name}")
    return tuple(sorted(selected))


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _private_output(path: Path):
    try:
        descriptor = os.open(
            path,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL,
            0o600,
        )
    except OSError as exc:
        raise LinuxCalibrationSystemError(
            f"cannot create private output: {path}"
        ) from exc
    return os.fdopen(descriptor, "wb")


def _read_closed_pipe(descriptor: int, timeout_seconds: int) -> bytes:
    deadline = time.monotonic() + timeout_seconds
    chunks: list[bytes] = []
    try:
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise LinuxCalibrationSystemError("control descriptor timed out")
            readable, _, _ = select.select([descriptor], [], [], remaining)
            if not readable:
                raise LinuxCalibrationSystemError("control descriptor timed out")
            chunk = os.read(descriptor, 4096)
            if not chunk:
                return b"".join(chunks)
            chunks.append(chunk)
            if sum(len(item) for item in chunks) > 4096:
                raise LinuxCalibrationSystemError("control response is too large")
    finally:
        os.close(descriptor)


def _terminate_and_reap(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        process.communicate()
        return
    process.terminate()
    try:
        process.communicate(timeout=2)
    except subprocess.TimeoutExpired:
        process.kill()
        process.communicate()


class SystemLinuxCalibrationBackend:
    """Concrete subprocess/filesystem backend for a direct privileged Linux run."""

    def __init__(self, configuration: SystemLinuxBackendConfiguration) -> None:
        if not isinstance(configuration, SystemLinuxBackendConfiguration):
            raise TypeError(
                "configuration must be a SystemLinuxBackendConfiguration"
            )
        self._configuration = configuration

    def _run(self, command: tuple[str, ...]) -> bytes:
        try:
            result = subprocess.run(
                command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=False,
                timeout=self._configuration.launch_timeout_seconds,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise LinuxCalibrationSystemError(
                f"command failed to execute: {command[0]}"
            ) from exc
        if result.returncode != 0 or result.stderr:
            raise LinuxCalibrationSystemError(
                f"command failed: {command[0]}: "
                f"{result.stderr.decode('utf-8', errors='replace').strip()}"
            )
        return result.stdout

    def bpf_inventory(self) -> tuple[str, ...]:
        executable = str(self._configuration.bpftool_executable)
        programs = self._run((executable, "-j", "prog", "show"))
        maps = self._run((executable, "-j", "map", "show"))
        return parse_bpf_inventory(programs, maps)

    def host_identity(self):
        from .process_sensor_calibration_linux import LinuxHostIdentity

        try:
            boot_id = self._configuration.boot_id_path.read_text(
                encoding="ascii"
            ).strip()
            kernel_release = os.uname().release
            btf_sha256 = _sha256(self._configuration.kernel_btf_path)
        except (OSError, UnicodeDecodeError) as exc:
            raise LinuxCalibrationSystemError(
                "cannot capture Linux host identity"
            ) from exc
        return LinuxHostIdentity(
            node_name=socket.gethostname(),
            boot_id=boot_id,
            kernel_release=kernel_release,
            kernel_btf_sha256=btf_sha256,
        )

    def create_cgroup(self, path: Path) -> None:
        try:
            path.mkdir(mode=0o755)
        except OSError as exc:
            raise LinuxCalibrationSystemError(f"cannot create cgroup: {path}") from exc

    def cgroup_id(self, path: Path) -> int:
        payload = self._run(
            (
                str(self._configuration.cgroup_probe_executable),
                "--cgroup",
                str(path),
            )
        )
        return parse_cgroup_identity(payload)

    def start_collector(
        self, request: CollectorLaunchRequest
    ) -> SystemCollectorHandle:
        launch_read, launch_write = os.pipe()
        ready_read, ready_write = os.pipe()
        stderr = _private_output(request.stderr_path)
        process: subprocess.Popen[bytes] | None = None
        try:
            command = build_collector_command(
                request,
                launcher_executable=self._configuration.launcher_executable,
                launch_status_fd=launch_write,
                collector_ready_fd=ready_write,
            )
            process = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=stderr,
                pass_fds=(launch_write, ready_write),
            )
        except OSError as exc:
            os.close(launch_read)
            os.close(ready_read)
            raise LinuxCalibrationSystemError("cannot start collector") from exc
        finally:
            stderr.close()
            os.close(launch_write)
            os.close(ready_write)
        try:
            affinity = parse_launch_status(
                _read_closed_pipe(
                    launch_read, self._configuration.launch_timeout_seconds
                ),
                requested_cpu=request.cpu,
            )
        except Exception:
            os.close(ready_read)
            if process is not None:
                _terminate_and_reap(process)
            raise
        assert process is not None
        return SystemCollectorHandle(
            process=process,
            ready_read_fd=ready_read,
            actual_affinity=affinity,
        )

    def wait_collector_ready(
        self, handle: SystemCollectorHandle, timeout_seconds: int
    ) -> None:
        if handle.ready_read_fd < 0:
            raise LinuxCalibrationSystemError(
                "collector readiness descriptor is already consumed"
            )
        payload = _read_closed_pipe(handle.ready_read_fd, timeout_seconds)
        handle.ready_read_fd = -1
        if payload != b"ambit-process-collector-ready-v0.1\n":
            raise LinuxCalibrationSystemError("invalid collector readiness token")

    def run_workload(self, request: WorkloadLaunchRequest) -> tuple[int, ...]:
        launch_read, launch_write = os.pipe()
        stdout = _private_output(request.stdout_path)
        try:
            stderr = _private_output(request.stderr_path)
        except Exception:
            stdout.close()
            os.close(launch_read)
            os.close(launch_write)
            raise
        process: subprocess.Popen[bytes] | None = None
        try:
            command = build_workload_command(
                request,
                launcher_executable=self._configuration.launcher_executable,
                launch_status_fd=launch_write,
            )
            process = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=stdout,
                stderr=stderr,
                pass_fds=(launch_write,),
            )
        except OSError as exc:
            os.close(launch_read)
            raise LinuxCalibrationSystemError("cannot start workload") from exc
        finally:
            stdout.close()
            stderr.close()
            os.close(launch_write)
        try:
            affinity = parse_launch_status(
                _read_closed_pipe(
                    launch_read, self._configuration.launch_timeout_seconds
                ),
                requested_cpu=request.cpu,
            )
            assert process is not None
            process.wait(timeout=request.timeout_seconds)
        except subprocess.TimeoutExpired as exc:
            assert process is not None
            process.kill()
            process.wait()
            raise LinuxCalibrationSystemError("workload timed out") from exc
        except Exception:
            if process is not None:
                _terminate_and_reap(process)
            raise
        return affinity

    def stop_collector(
        self, handle: SystemCollectorHandle, timeout_seconds: int
    ) -> bool:
        """Stop the process and report whether it finalized a trace artifact."""

        if handle.ready_read_fd >= 0:
            os.close(handle.ready_read_fd)
            handle.ready_read_fd = -1
        process = handle.process
        if process.poll() is None:
            process.send_signal(signal.SIGTERM)
        try:
            stdout, _ = process.communicate(timeout=timeout_seconds)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
            return False
        return (
            process.returncode in _COLLECTOR_FINALIZED_EXIT_CODES
            and stdout == b""
        )

    def remove_cgroup(self, path: Path) -> bool:
        try:
            path.rmdir()
        except OSError:
            return False
        return True
