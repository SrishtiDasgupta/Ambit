"""Concrete Linux process backend for the production network channel runtime."""

from __future__ import annotations

import os
import re
import select
import signal
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .network_channel_capture import NetworkChannelComponentRole
from .network_channel_runtime import (
    NetworkChannelCollectorLaunchRequest,
    NetworkChannelDnsSubject,
    NetworkChannelRuntimeError,
)


_CGROUP_ID = re.compile(rb"ambit-cgroup-id-v0\.1 ([1-9][0-9]*)\n")


@dataclass(frozen=True)
class NetworkChannelLinuxSystemConfiguration:
    cgroup_probe: Path

    def __post_init__(self) -> None:
        if not isinstance(self.cgroup_probe, Path) or not self.cgroup_probe.is_absolute():
            raise NetworkChannelRuntimeError("cgroup probe must be an absolute path")


@dataclass
class NetworkChannelLinuxCollectorHandle:
    role: NetworkChannelComponentRole
    process: subprocess.Popen[bytes]
    ready_fd: int | None
    stop_requested: bool = False


def collector_command(
    request: NetworkChannelCollectorLaunchRequest,
    ready_fd: int | None,
) -> tuple[str, ...]:
    """Return the exact argv for one admitted native producer role."""

    if request.role is NetworkChannelComponentRole.DNS:
        subject = request.dns_subject
        if subject is None or ready_fd is not None:
            raise NetworkChannelRuntimeError("DNS launch request is incomplete")
        return (
            str(request.executable),
            str(request.bpf_object),
            str(request.target_cgroup),
            str(request.raw_output),
            str(request.terminal_output),
            str(subject.server_port),
            str(subject.pid),
            str(subject.tgid),
            str(subject.uid),
            str(subject.gid),
            subject.comm,
            str(request.target_cgroup_id),
            str(subject.network_namespace_inode),
        )
    if request.dns_subject is not None or ready_fd is None or ready_fd < 3:
        raise NetworkChannelRuntimeError("socket launch request is incomplete")
    return (
        str(request.executable),
        str(request.bpf_object),
        str(request.target_cgroup_id),
        str(request.raw_output),
        str(request.terminal_output),
        str(ready_fd),
    )


def _parse_cgroup_id(payload: bytes) -> int:
    matched = _CGROUP_ID.fullmatch(payload)
    if matched is None:
        raise NetworkChannelRuntimeError("cgroup probe response is invalid")
    value = int(matched.group(1))
    if value > (1 << 64) - 1:
        raise NetworkChannelRuntimeError("cgroup probe response is invalid")
    return value


def _process_start_ticks(pid: int) -> int:
    try:
        value = Path(f"/proc/{pid}/stat").read_text(encoding="ascii")
        fields = value[value.rindex(") ") + 2 :].split()
        result = int(fields[19])
    except (OSError, ValueError, IndexError) as exc:
        raise NetworkChannelRuntimeError("DNS subject identity is unavailable") from exc
    if result < 1:
        raise NetworkChannelRuntimeError("DNS subject identity is invalid")
    return result


def _unified_cgroup(pid: int) -> str:
    try:
        lines = Path(f"/proc/{pid}/cgroup").read_text(encoding="ascii").splitlines()
    except OSError as exc:
        raise NetworkChannelRuntimeError("DNS subject cgroup is unavailable") from exc
    matches = [line[3:] for line in lines if line.startswith("0::")]
    if len(matches) != 1 or not matches[0].startswith("/"):
        raise NetworkChannelRuntimeError("DNS subject cgroup is invalid")
    return matches[0]


class NetworkChannelLinuxSystem:
    """Start, verify, stop, and reap the three real Linux collectors."""

    def __init__(self, configuration: NetworkChannelLinuxSystemConfiguration) -> None:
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
            raise NetworkChannelRuntimeError("cannot execute cgroup probe") from exc
        if completed.returncode != 0 or completed.stderr:
            raise NetworkChannelRuntimeError("cannot establish target cgroup identity")
        return _parse_cgroup_id(completed.stdout)

    def verify_dns_subject(
        self, subject: NetworkChannelDnsSubject, target_cgroup: Path
    ) -> None:
        before = _process_start_ticks(subject.pid)
        try:
            status = {}
            for line in Path(f"/proc/{subject.pid}/status").read_text(
                encoding="ascii"
            ).splitlines():
                if ":" in line:
                    key, value = line.split(":", 1)
                    status[key] = value.strip()
            tgid = int(status["Tgid"])
            uids = tuple(int(item) for item in status["Uid"].split())
            gids = tuple(int(item) for item in status["Gid"].split())
            comm = Path(f"/proc/{subject.pid}/comm").read_text(
                encoding="ascii"
            ).removesuffix("\n")
            namespace_inode = Path(f"/proc/{subject.pid}/ns/net").stat().st_ino
            relative_cgroup = _unified_cgroup(subject.pid)
            observed_cgroup = (
                Path("/sys/fs/cgroup") / relative_cgroup.lstrip("/")
            ).resolve(strict=True)
            expected_cgroup = target_cgroup.resolve(strict=True)
        except (KeyError, OSError, UnicodeError, ValueError) as exc:
            raise NetworkChannelRuntimeError(
                "cannot verify DNS subject identity"
            ) from exc
        if (
            before != subject.process_start_ticks
            or tgid != subject.tgid
            or len(uids) != 4
            or len(set(uids)) != 1
            or uids[0] != subject.uid
            or len(gids) != 4
            or len(set(gids)) != 1
            or gids[0] != subject.gid
            or comm != subject.comm
            or namespace_inode != subject.network_namespace_inode
            or observed_cgroup != expected_cgroup
            or _process_start_ticks(subject.pid) != before
        ):
            raise NetworkChannelRuntimeError("DNS subject identity disagrees")

    def start_collector(
        self, request: NetworkChannelCollectorLaunchRequest
    ) -> NetworkChannelLinuxCollectorHandle:
        read_fd: int | None = None
        write_fd: int | None = None
        if request.role is not NetworkChannelComponentRole.DNS:
            read_fd, write_fd = os.pipe()
        try:
            stderr = request.stderr_output.open("xb", buffering=0)
        except OSError as exc:
            if read_fd is not None:
                os.close(read_fd)
            if write_fd is not None:
                os.close(write_fd)
            raise NetworkChannelRuntimeError("cannot create collector stderr") from exc
        process: subprocess.Popen[bytes] | None = None
        try:
            command = collector_command(request, write_fd)
            process = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=(
                    subprocess.PIPE
                    if request.role is NetworkChannelComponentRole.DNS
                    else subprocess.DEVNULL
                ),
                stderr=stderr,
                pass_fds=(() if write_fd is None else (write_fd,)),
            )
        except OSError as exc:
            if read_fd is not None:
                os.close(read_fd)
            raise NetworkChannelRuntimeError(
                f"cannot start {request.role.value} collector"
            ) from exc
        finally:
            stderr.close()
            if write_fd is not None:
                os.close(write_fd)
        assert process is not None
        return NetworkChannelLinuxCollectorHandle(request.role, process, read_fd)

    def wait_ready(
        self, handle: NetworkChannelLinuxCollectorHandle, timeout_seconds: int
    ) -> None:
        if handle.role is NetworkChannelComponentRole.DNS:
            if handle.process.stdout is None:
                raise NetworkChannelRuntimeError("DNS readiness channel is missing")
            descriptor = handle.process.stdout.fileno()
            expected = b'{"ready":true}\n'
            reader = handle.process.stdout.readline
        else:
            if handle.ready_fd is None:
                raise NetworkChannelRuntimeError("collector readiness was already consumed")
            descriptor = handle.ready_fd
            expected = b"1"
            reader = lambda: os.read(descriptor, 2)
        ready, _, _ = select.select((descriptor,), (), (), timeout_seconds)
        if not ready:
            raise NetworkChannelRuntimeError(
                f"{handle.role.value} collector readiness timed out"
            )
        payload = reader()
        if handle.ready_fd is not None:
            os.close(handle.ready_fd)
            handle.ready_fd = None
        if payload != expected or handle.process.poll() is not None:
            raise NetworkChannelRuntimeError(
                f"{handle.role.value} collector readiness token is invalid"
            )

    def request_stop(self, handle: NetworkChannelLinuxCollectorHandle) -> None:
        if handle.stop_requested:
            return
        handle.stop_requested = True
        if handle.process.poll() is None:
            handle.process.send_signal(signal.SIGTERM)

    def wait_stopped(
        self, handle: NetworkChannelLinuxCollectorHandle, timeout_seconds: int
    ) -> int:
        if handle.ready_fd is not None:
            os.close(handle.ready_fd)
            handle.ready_fd = None
        try:
            handle.process.communicate(timeout=timeout_seconds)
        except subprocess.TimeoutExpired as exc:
            handle.process.kill()
            handle.process.communicate()
            raise NetworkChannelRuntimeError(
                f"{handle.role.value} collector stop timed out"
            ) from exc
        if handle.process.returncode is None:
            raise NetworkChannelRuntimeError("collector was not reaped")
        return handle.process.returncode
