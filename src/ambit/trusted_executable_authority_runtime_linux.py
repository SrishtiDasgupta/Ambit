"""Linux subprocess backend for paired executable authority producers."""

from __future__ import annotations

import os
import re
import select
import signal
import socket
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from .trusted_executable_authority_runtime import (
    TrustedExecutableAuthorityLaunchRequest,
    TrustedExecutableAuthorityRuntimeError,
)


_CGROUP_ID = re.compile(rb"ambit-cgroup-id-v0\.1 ([1-9][0-9]*)\n")
_HANDOFF_READY = b"ambit-trusted-executable-handoff-ready-v0.1\n"
_SUCCESS_READY = b"ready\n"


@dataclass(frozen=True)
class TrustedExecutableAuthorityLinuxSystemConfiguration:
    cgroup_probe: Path

    def __post_init__(self) -> None:
        if not isinstance(self.cgroup_probe, Path) or not self.cgroup_probe.is_absolute():
            raise TrustedExecutableAuthorityRuntimeError(
                "cgroup probe must be absolute"
            )


@dataclass
class TrustedExecutableAuthorityLinuxHandle:
    handoff: subprocess.Popen[bytes]
    successful_exec: subprocess.Popen[bytes]
    handoff_ready_fd: int | None
    successful_exec_ready_fd: int | None
    stop_requested: bool = False


def handoff_command(
    request: TrustedExecutableAuthorityLaunchRequest, ready_fd: int
) -> tuple[str, ...]:
    configuration = request.configuration
    command = [
        str(configuration.handoff_collector),
        "collect",
        "--run-id",
        configuration.run_id,
        "--source-host",
        configuration.source_host,
        "--boot-id",
        configuration.boot_id,
        "--producer-instance-id",
        request.producer_instance_id,
        "--target-cgroup",
        str(configuration.target_cgroup),
        "--scope",
        "target_and_descendants",
        "--mark-scope",
        configuration.mark_scope,
    ]
    for mount in configuration.watched_mounts:
        command.extend(("--watch-mount", str(mount)))
    command.extend(
        (
            "--trust-domain",
            configuration.trust_domain,
            "--partial-output",
            str(request.handoff_partial),
            "--final-output",
            str(request.handoff_final),
            "--ready-fd",
            str(ready_fd),
            "--poll-milliseconds",
            str(configuration.poll_milliseconds),
        )
    )
    return tuple(command)


def successful_exec_command(
    request: TrustedExecutableAuthorityLaunchRequest, ready_fd: int
) -> tuple[str, ...]:
    configuration = request.configuration
    return (
        str(configuration.successful_exec_collector),
        "--bpf-object",
        str(configuration.successful_exec_bpf),
        "--run-id",
        configuration.run_id,
        "--source-host",
        configuration.source_host,
        "--boot-id",
        configuration.boot_id,
        "--producer-instance-id",
        request.producer_instance_id,
        "--target-cgroup",
        str(configuration.target_cgroup),
        "--scope",
        "descendants",
        "--ring-capacity-bytes",
        str(configuration.ring_capacity_bytes),
        "--poll-ms",
        str(configuration.poll_milliseconds),
        "--ready-fd",
        str(ready_fd),
        "--output-directory",
        str(request.successful_exec_stderr.parent),
        "--partial-name",
        request.successful_exec_partial_name,
        "--final-name",
        request.successful_exec_final_name,
    )


def _ready(
    descriptor: int,
    expected: bytes,
    timeout_seconds: float,
    producer: str,
) -> None:
    deadline = time.monotonic() + timeout_seconds
    payload = bytearray()
    try:
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TrustedExecutableAuthorityRuntimeError(
                    f"{producer} collector readiness timed out"
                )
            readable, _, _ = select.select((descriptor,), (), (), remaining)
            if not readable:
                raise TrustedExecutableAuthorityRuntimeError(
                    f"{producer} collector readiness timed out"
                )
            block = os.read(descriptor, 4096)
            if not block:
                break
            payload.extend(block)
            if len(payload) > 4096:
                raise TrustedExecutableAuthorityRuntimeError(
                f"{producer} collector readiness response is oversized"
                )
    finally:
        os.close(descriptor)
    if bytes(payload) != expected:
        raise TrustedExecutableAuthorityRuntimeError(
            f"{producer} collector readiness token is invalid"
        )


class TrustedExecutableAuthorityLinuxSystem:
    def host_identity(self) -> tuple[str, str]:
        return socket.gethostname(), Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip()

    def boot_time_ns(self) -> int:
        from .host_clock import HostClockSource, read_host_clock_ns
        return read_host_clock_ns(HostClockSource.BOOTTIME)

    def collectors_are_alive(self, handle: object) -> bool:
        return (isinstance(handle, TrustedExecutableAuthorityLinuxHandle) and not handle.stop_requested
                and handle.handoff.poll() is None and handle.successful_exec.poll() is None)

    def __init__(
        self, configuration: TrustedExecutableAuthorityLinuxSystemConfiguration
    ) -> None:
        self.configuration = configuration

    def cgroup_id(self, path: Path) -> int:
        try:
            result = subprocess.run(
                (str(self.configuration.cgroup_probe), "--cgroup", str(path)),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                check=False,
            )
        except OSError as exc:
            raise TrustedExecutableAuthorityRuntimeError(
                "cannot execute cgroup probe"
            ) from exc
        matched = _CGROUP_ID.fullmatch(result.stdout)
        if result.returncode != 0 or result.stderr or matched is None:
            raise TrustedExecutableAuthorityRuntimeError(
                "cannot establish target cgroup identity"
            )
        value = int(matched.group(1))
        if value > (1 << 64) - 1:
            raise TrustedExecutableAuthorityRuntimeError(
                "target cgroup identity is invalid"
            )
        return value

    def start(
        self, request: TrustedExecutableAuthorityLaunchRequest
    ) -> TrustedExecutableAuthorityLinuxHandle:
        handoff_read, handoff_write = os.pipe()
        success_read, success_write = os.pipe()
        handoff_process: subprocess.Popen[bytes] | None = None
        success_process: subprocess.Popen[bytes] | None = None
        try:
            with request.handoff_stderr.open("xb", buffering=0) as handoff_stderr:
                handoff_process = subprocess.Popen(
                    handoff_command(request, handoff_write),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=handoff_stderr,
                    pass_fds=(handoff_write,),
                    shell=False,
                    close_fds=True,
                )
            with request.successful_exec_stderr.open(
                "xb", buffering=0
            ) as success_stderr:
                success_process = subprocess.Popen(
                    successful_exec_command(request, success_write),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=success_stderr,
                    pass_fds=(success_write,),
                    shell=False,
                    close_fds=True,
                )
        except (OSError, subprocess.SubprocessError) as exc:
            for process in (success_process, handoff_process):
                if process is not None and process.poll() is None:
                    process.kill()
                    process.communicate()
            os.close(handoff_read)
            os.close(success_read)
            raise TrustedExecutableAuthorityRuntimeError(
                "cannot start executable authority collectors"
            ) from exc
        finally:
            os.close(handoff_write)
            os.close(success_write)
        assert handoff_process is not None and success_process is not None
        return TrustedExecutableAuthorityLinuxHandle(
            handoff_process,
            success_process,
            handoff_read,
            success_read,
        )

    def wait_ready(
        self,
        handle: TrustedExecutableAuthorityLinuxHandle,
        timeout_seconds: int,
    ) -> None:
        if handle.handoff_ready_fd is None or handle.successful_exec_ready_fd is None:
            raise TrustedExecutableAuthorityRuntimeError(
                "collector readiness was already consumed"
            )
        handoff_fd = handle.handoff_ready_fd
        handle.handoff_ready_fd = None
        deadline = time.monotonic() + timeout_seconds
        _ready(
            handoff_fd,
            _HANDOFF_READY,
            max(0.001, deadline - time.monotonic()),
            "handoff",
        )
        success_fd = handle.successful_exec_ready_fd
        assert success_fd is not None
        handle.successful_exec_ready_fd = None
        _ready(
            success_fd,
            _SUCCESS_READY,
            max(0.001, deadline - time.monotonic()),
            "successful-exec",
        )
        if handle.handoff.poll() is not None or handle.successful_exec.poll() is not None:
            raise TrustedExecutableAuthorityRuntimeError(
                "collector exited before activation completed"
            )

    def request_stop(self, handle: TrustedExecutableAuthorityLinuxHandle) -> None:
        if handle.stop_requested:
            return
        handle.stop_requested = True
        # Stop permission admission first, then drain post-success observations.
        if handle.handoff.poll() is None:
            handle.handoff.send_signal(signal.SIGTERM)

    def wait_stopped(
        self,
        handle: TrustedExecutableAuthorityLinuxHandle,
        timeout_seconds: int,
    ) -> tuple[int, int]:
        for name in ("handoff_ready_fd", "successful_exec_ready_fd"):
            descriptor = getattr(handle, name)
            if descriptor is not None:
                os.close(descriptor)
                setattr(handle, name, None)
        deadline = time.monotonic() + timeout_seconds
        try:
            handoff_status = handle.handoff.wait(
                timeout=max(0.001, deadline - time.monotonic())
            )
            if handle.successful_exec.poll() is None:
                handle.successful_exec.send_signal(signal.SIGTERM)
            success_status = handle.successful_exec.wait(
                timeout=max(0.001, deadline - time.monotonic())
            )
        except subprocess.TimeoutExpired as exc:
            for process in (handle.handoff, handle.successful_exec):
                if process.poll() is None:
                    process.kill()
                process.communicate()
            raise TrustedExecutableAuthorityRuntimeError(
                "collector stop timed out"
            ) from exc
        return handoff_status, success_status
