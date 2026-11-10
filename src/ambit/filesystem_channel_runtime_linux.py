"""Linux backend for the production filesystem-channel runtime."""

from __future__ import annotations

import hashlib
import os
import re
import select
import signal
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from .filesystem_channel_runtime import (
    FilesystemChannelCollectorLaunchRequest,
    FilesystemChannelPlatformIdentity,
    FilesystemChannelRuntimeError,
)


_CGROUP_ID = re.compile(rb"ambit-cgroup-id-v0\.1 ([1-9][0-9]*)\n")


@dataclass(frozen=True)
class FilesystemChannelLinuxSystemConfiguration:
    cgroup_probe: Path

    def __post_init__(self) -> None:
        if not isinstance(self.cgroup_probe, Path) or not self.cgroup_probe.is_absolute():
            raise FilesystemChannelRuntimeError("cgroup probe must be absolute")


@dataclass
class FilesystemChannelLinuxCollectorHandle:
    process: subprocess.Popen[bytes]
    ready_fd: int | None
    stop_requested: bool = False


def collector_command(
    request: FilesystemChannelCollectorLaunchRequest,
    ready_fd: int,
) -> tuple[str, ...]:
    """Return the shell-free native filesystem producer command."""

    if isinstance(ready_fd, bool) or not isinstance(ready_fd, int) or ready_fd < 3:
        raise FilesystemChannelRuntimeError("readiness descriptor is invalid")
    return (
        str(request.executable),
        str(request.bpf_object),
        str(request.target_cgroup),
        str(request.target_cgroup_id),
        "target-and-descendants",
        str(request.ring_capacity_bytes),
        str(request.drain_interval_microseconds),
        str(request.raw_output),
        str(request.terminal_output),
        str(ready_fd),
    )


def _ready(descriptor: int, timeout: int) -> bytes:
    deadline = time.monotonic() + timeout
    chunks: list[bytes] = []
    try:
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise FilesystemChannelRuntimeError("collector readiness timed out")
            readable, _, _ = select.select((descriptor,), (), (), remaining)
            if not readable:
                raise FilesystemChannelRuntimeError("collector readiness timed out")
            block = os.read(descriptor, 16)
            if not block:
                return b"".join(chunks)
            chunks.append(block)
            if sum(len(item) for item in chunks) > 16:
                raise FilesystemChannelRuntimeError("collector readiness is oversized")
    finally:
        os.close(descriptor)


class FilesystemChannelLinuxSystem:
    """Start, verify, stop, and reap the native filesystem collector."""

    def collector_is_alive(self, handle: object) -> bool:
        """Check the owned child handle; a PID string alone is not liveness evidence."""
        return (isinstance(handle, FilesystemChannelLinuxCollectorHandle)
                and not handle.stop_requested and handle.process.poll() is None)

    def __init__(self, configuration: FilesystemChannelLinuxSystemConfiguration) -> None:
        self._configuration = configuration

    def cgroup_id(self, path: Path) -> int:
        try:
            completed = subprocess.run(
                (str(self._configuration.cgroup_probe), "--cgroup", str(path)),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                check=False,
            )
        except OSError as exc:
            raise FilesystemChannelRuntimeError("cannot execute cgroup probe") from exc
        matched = _CGROUP_ID.fullmatch(completed.stdout)
        if completed.returncode != 0 or completed.stderr or matched is None:
            raise FilesystemChannelRuntimeError("cannot establish cgroup identity")
        value = int(matched.group(1))
        if value > (1 << 64) - 1:
            raise FilesystemChannelRuntimeError("cgroup identity is invalid")
        return value

    def boot_time_ns(self) -> int:
        try:
            return time.clock_gettime_ns(time.CLOCK_BOOTTIME)
        except (AttributeError, OSError) as exc:
            raise FilesystemChannelRuntimeError(
                "cannot read the Linux boot-time clock"
            ) from exc

    def platform_identity(self) -> FilesystemChannelPlatformIdentity:
        boot_id_path = Path("/proc/sys/kernel/random/boot_id")
        btf_path = Path("/sys/kernel/btf/vmlinux")
        try:
            boot_id = boot_id_path.read_text(encoding="ascii").strip()
            digest = hashlib.sha256()
            with btf_path.open("rb") as stream:
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(block)
        except OSError as exc:
            raise FilesystemChannelRuntimeError(
                "cannot establish Linux platform identity"
            ) from exc
        return FilesystemChannelPlatformIdentity(
            node_name=os.uname().nodename,
            effective_user_id=os.geteuid(),
            boot_id=boot_id,
            kernel_release=os.uname().release,
            btf_sha256=digest.hexdigest(),
        )

    def start_collector(
        self, request: FilesystemChannelCollectorLaunchRequest
    ) -> FilesystemChannelLinuxCollectorHandle:
        read_fd, write_fd = os.pipe()
        try:
            stderr = request.stderr_output.open("xb", buffering=0)
        except OSError as exc:
            os.close(read_fd)
            os.close(write_fd)
            raise FilesystemChannelRuntimeError("cannot create collector stderr") from exc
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
            raise FilesystemChannelRuntimeError("cannot start filesystem collector") from exc
        finally:
            stderr.close()
            os.close(write_fd)
        return FilesystemChannelLinuxCollectorHandle(process, read_fd)

    def collector_pid(self, handle: FilesystemChannelLinuxCollectorHandle) -> int:
        return handle.process.pid

    def wait_ready(
        self,
        handle: FilesystemChannelLinuxCollectorHandle,
        timeout_seconds: int,
    ) -> None:
        if handle.ready_fd is None:
            raise FilesystemChannelRuntimeError("readiness was already consumed")
        descriptor = handle.ready_fd
        handle.ready_fd = None
        if (
            _ready(descriptor, timeout_seconds) != b"1"
            or handle.process.poll() is not None
        ):
            raise FilesystemChannelRuntimeError("collector readiness token is invalid")

    def request_stop(self, handle: FilesystemChannelLinuxCollectorHandle) -> None:
        if handle.stop_requested:
            return
        handle.stop_requested = True
        if handle.process.poll() is None:
            handle.process.send_signal(signal.SIGTERM)

    def wait_stopped(
        self,
        handle: FilesystemChannelLinuxCollectorHandle,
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
            raise FilesystemChannelRuntimeError(
                "filesystem collector stop timed out"
            ) from exc
        if handle.process.returncode is None:
            raise FilesystemChannelRuntimeError("filesystem collector was not reaped")
        return int(handle.process.returncode)
