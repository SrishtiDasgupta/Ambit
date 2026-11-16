"""Linux process backend for the production process-lifecycle runtime."""

from __future__ import annotations

import os
import re
import select
import signal
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .process_channel_runtime import (
    ProcessChannelCollectorLaunchRequest,
    ProcessChannelRuntimeError,
)


_CGROUP_ID = re.compile(rb"ambit-cgroup-id-v0\.1 ([1-9][0-9]*)\n")
_READY_TOKEN = b"ambit-process-collector-ready-v0.1\n"


@dataclass(frozen=True)
class ProcessChannelLinuxSystemConfiguration:
    cgroup_probe: Path

    def __post_init__(self) -> None:
        if not isinstance(self.cgroup_probe, Path) or not self.cgroup_probe.is_absolute():
            raise ProcessChannelRuntimeError("cgroup probe must be an absolute path")


@dataclass
class ProcessChannelLinuxCollectorHandle:
    process: subprocess.Popen[bytes]
    ready_fd: int | None
    stop_requested: bool = False


def collector_command(
    request: ProcessChannelCollectorLaunchRequest,
    ready_fd: int,
) -> tuple[str, ...]:
    """Return the exact shell-free command for the admitted process producer."""

    if isinstance(ready_fd, bool) or not isinstance(ready_fd, int) or ready_fd < 3:
        raise ProcessChannelRuntimeError("readiness descriptor is invalid")
    if (
        request.partial_output.parent != request.final_output.parent
        or request.stderr_output.parent != request.final_output.parent
        or request.partial_output.name in {"", ".", ".."}
        or request.final_output.name in {"", ".", ".."}
        or "/" in request.partial_output.name
        or "/" in request.final_output.name
        or request.partial_output == request.final_output
    ):
        raise ProcessChannelRuntimeError("collector output layout is invalid")
    return (
        str(request.executable),
        "--bpf-object",
        str(request.bpf_object),
        "--cluster",
        request.cluster_name,
        "--target-cgroup",
        str(request.target_cgroup),
        "--scope",
        "descendants",
        "--ring-capacity-bytes",
        str(request.ring_capacity_bytes),
        "--drain-interval-us",
        str(request.drain_interval_microseconds),
        "--ready-fd",
        str(ready_fd),
        "--output-directory",
        str(request.final_output.parent),
        "--partial-name",
        request.partial_output.name,
        "--final-name",
        request.final_output.name,
    )


def _parse_cgroup_id(payload: bytes) -> int:
    matched = _CGROUP_ID.fullmatch(payload)
    if matched is None:
        raise ProcessChannelRuntimeError("cgroup probe response is invalid")
    value = int(matched.group(1))
    if value > (1 << 64) - 1:
        raise ProcessChannelRuntimeError("cgroup probe response is invalid")
    return value


def _read_ready(descriptor: int, timeout_seconds: int, *,
                progress_check: Callable[[], None] | None = None) -> bytes:
    deadline = time.monotonic() + timeout_seconds
    chunks: list[bytes] = []
    try:
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ProcessChannelRuntimeError("collector readiness timed out")
            if progress_check is not None:
                progress_check()
            readable, _, _ = select.select((descriptor,), (), (),
                                           min(remaining, 0.05) if progress_check is not None else remaining)
            if not readable:
                if progress_check is not None:
                    continue
                raise ProcessChannelRuntimeError("collector readiness timed out")
            chunk = os.read(descriptor, 4096)
            if not chunk:
                return b"".join(chunks)
            chunks.append(chunk)
            if sum(len(item) for item in chunks) > 4096:
                raise ProcessChannelRuntimeError(
                    "collector readiness response is oversized"
                )
    finally:
        os.close(descriptor)


class ProcessChannelLinuxSystem:
    """Start, verify, stop, and reap the real process collector."""

    def __init__(self, configuration: ProcessChannelLinuxSystemConfiguration) -> None:
        self._configuration = configuration

    def cgroup_id(self, path: Path) -> int:
        try:
            completed = subprocess.run(
                (
                    str(self._configuration.cgroup_probe),
                    "--cgroup",
                    str(path),
                ),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                check=False,
            )
        except OSError as exc:
            raise ProcessChannelRuntimeError("cannot execute cgroup probe") from exc
        if completed.returncode != 0 or completed.stderr:
            raise ProcessChannelRuntimeError(
                "cannot establish target cgroup identity"
            )
        return _parse_cgroup_id(completed.stdout)

    def start_collector(
        self, request: ProcessChannelCollectorLaunchRequest
    ) -> ProcessChannelLinuxCollectorHandle:
        read_fd, write_fd = os.pipe()
        try:
            stderr = request.stderr_output.open("xb", buffering=0)
        except OSError as exc:
            os.close(read_fd)
            os.close(write_fd)
            raise ProcessChannelRuntimeError("cannot create collector stderr") from exc
        process: subprocess.Popen[bytes] | None = None
        try:
            process = subprocess.Popen(
                collector_command(request, write_fd),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=stderr,
                pass_fds=(write_fd,),
                shell=False,
                close_fds=True,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            os.close(read_fd)
            raise ProcessChannelRuntimeError("cannot start process collector") from exc
        finally:
            stderr.close()
            os.close(write_fd)
        assert process is not None
        return ProcessChannelLinuxCollectorHandle(process, read_fd)

    def wait_ready(
        self,
        handle: ProcessChannelLinuxCollectorHandle,
        timeout_seconds: int,
    ) -> None:
        if handle.ready_fd is None:
            raise ProcessChannelRuntimeError(
                "collector readiness descriptor was already consumed"
            )
        descriptor = handle.ready_fd
        handle.ready_fd = None
        payload = _read_ready(descriptor, timeout_seconds)
        if payload != _READY_TOKEN or handle.process.poll() is not None:
            raise ProcessChannelRuntimeError(
                "process collector readiness token is invalid"
            )

    def require_live(self, handle: ProcessChannelLinuxCollectorHandle) -> None:
        if handle.stop_requested or handle.process.poll() is not None:
            raise ProcessChannelRuntimeError('process collector exited or was stopped before workload completion')

    def request_stop(self, handle: ProcessChannelLinuxCollectorHandle) -> None:
        if handle.stop_requested:
            return
        handle.stop_requested = True
        if handle.process.poll() is None:
            handle.process.send_signal(signal.SIGTERM)

    def wait_stopped(
        self,
        handle: ProcessChannelLinuxCollectorHandle,
        timeout_seconds: int,
    ) -> int:
        if handle.ready_fd is not None:
            os.close(handle.ready_fd)
            handle.ready_fd = None
        try:
            handle.process.communicate(timeout=timeout_seconds)
        except subprocess.TimeoutExpired as exc:
            handle.process.kill()
            handle.process.communicate()
            raise ProcessChannelRuntimeError(
                "process collector stop timed out"
            ) from exc
        if handle.process.returncode is None:
            raise ProcessChannelRuntimeError("process collector was not reaped")
        return handle.process.returncode
