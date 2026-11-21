"""Linux backend for the qualified socket-subtree and dynamic DNS interfaces."""
from __future__ import annotations

import os
import select
import signal
import stat
import subprocess
import sys
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .controller_capture_linux import observe_controller_process
from .network_socket_record_decoder import SOCKET_PATH_CONTEXT_SENSOR_VERSION
from .production_native_run_evidence import _file
from .schemas.network_sensor_records import NetworkSensorContext, NetworkSensorScopeMatch, NetworkSensorScopeType


def collector_command(role: str, config: dict, directory: Path, ready_fd: int) -> tuple[str, ...]:
    """Closed native interfaces: no configured process subject or child list."""
    if type(ready_fd) is not int or ready_fd < 3:
        raise ValueError("dynamic network readiness descriptor is invalid")
    if role not in ("dns", "socket-connect-shutdown", "socket-lifecycle-transfer"):
        raise ValueError("dynamic network producer role is invalid")
    producer = config["producers"][role]
    prefix = (producer["collector"], producer["bpf_object"], config["target_cgroup"], str(config["target_cgroup_id"]))
    if role == "dns":
        prefix += ("target-and-descendants", str(config["dns_server_port"]))
    return prefix + (str(directory / "events.raw"), str(directory / "terminal.json"), str(ready_fd))


def collector_context(role: str, config: dict, *, pid: int, uid: int, node_name: str,
                      boot_id: str, kernel_release: str, btf_sha256: str, started: int) -> NetworkSensorContext:
    """Represent already established host/producer facts using the existing schema.

    This pure constructor does not establish process custody or platform truth.
    The native caller must independently verify those facts before using it.
    """
    if role not in ('dns', 'socket-connect-shutdown', 'socket-lifecycle-transfer'):
        raise ValueError('dynamic network producer role is invalid')
    version = SOCKET_PATH_CONTEXT_SENSOR_VERSION if config.get('unix_socket_path_context') and role != 'dns' else 'dynamic-v1'
    return NetworkSensorContext('dynamic-network:' + str(uuid.uuid4()), config['cluster_name'],
        node_name, pid, uid, boot_id, 'ambit-network-' + role, version,
        config['producers'][role]['collector_sha256'], kernel_release, btf_sha256,
        'ambit.network-capture/v0.2', NetworkSensorScopeType.CGROUP_V2,
        NetworkSensorScopeMatch.TARGET_AND_DESCENDANTS, 4194304,
        25000 if role == 'dns' else 100000, 253, 108, config['target_cgroup_id'],
        config['target_cgroup'], datetime.now(timezone.utc), started)


@dataclass
class Handle:
    role: str
    process: subprocess.Popen
    ready_fd: int | None
    expected_executable: str


class DynamicNetworkLinuxSystem:
    def __init__(self, *, cluster_name: str):
        if sys.platform != "linux" or os.geteuid() != 0:
            raise ValueError("dynamic network native lifecycle requires Linux root")
        self.cluster_name = cluster_name

    def now(self) -> int:
        return time.clock_gettime_ns(time.CLOCK_BOOTTIME)

    def _scope(self, path: Path) -> int:
        if not path.is_absolute() or not path.is_relative_to("/sys/fs/cgroup") or ".." in path.parts:
            raise ValueError("dynamic network cgroup path is invalid")
        for parent in (path, *path.parents):
            info = parent.lstat()
            if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
                raise ValueError("dynamic network cgroup custody is unsafe")
            if parent == Path("/sys/fs/cgroup"):
                break
        return os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)

    def scope_id(self, path: Path) -> int:
        descriptor = self._scope(path)
        try:
            return os.fstat(descriptor).st_ino
        finally:
            os.close(descriptor)

    def scope_empty(self, path: Path) -> bool:
        descriptor = self._scope(path)
        try:
            events = os.open("cgroup.events", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=descriptor)
            with os.fdopen(events, "rb") as stream:
                payload = stream.read(4097)
            lines = [line for line in payload.splitlines() if line.startswith(b"populated ")]
            if len(payload) > 4096 or len(lines) != 1 or lines[0] not in (b"populated 0", b"populated 1"):
                raise ValueError("dynamic network cgroup population is invalid")
            return lines[0] == b"populated 0"
        finally:
            os.close(descriptor)

    def start(self, role: str, config: dict, directory: Path) -> Handle:
        read_fd, write_fd = os.pipe()
        try:
            with (directory / "collector.stderr").open("xb", buffering=0) as stderr:
                os.chmod(directory / "collector.stderr", 0o400)
                process = subprocess.Popen(collector_command(role, config, directory, write_fd),
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=stderr,
                    pass_fds=(write_fd,), cwd="/", env={"PATH": "/usr/bin:/bin", "LANG": "C"})
            return Handle(role, process, read_fd, config["producers"][role]["collector_sha256"])
        except BaseException:
            os.close(read_fd)
            raise
        finally:
            os.close(write_fd)

    def ready(self, handle: Handle, timeout: int) -> None:
        if handle.ready_fd is None:
            raise ValueError("dynamic network readiness already consumed")
        try:
            if (not select.select((handle.ready_fd,), (), (), timeout)[0]
                    or os.read(handle.ready_fd, 2) != b"1" or handle.process.poll() is not None):
                raise ValueError(f"dynamic network {handle.role} readiness failed")
        finally:
            os.close(handle.ready_fd)
            handle.ready_fd = None

    def live(self, handle: Handle) -> bool:
        return handle.process.poll() is None

    def context(self, handle: Handle, config: dict, started: int) -> NetworkSensorContext:
        subject = observe_controller_process(pid=handle.process.pid)
        if subject.uid != 0 or subject.executable_sha256 != handle.expected_executable:
            raise ValueError("dynamic network collector executable or credential disagrees")
        return collector_context(handle.role, {**config, 'cluster_name':self.cluster_name},
            pid=subject.pid, uid=0, node_name=subject.source_host, boot_id=subject.boot_id,
            kernel_release=os.uname().release, btf_sha256=_file(Path('/sys/kernel/btf/vmlinux')), started=started)

    def request_stop(self, handle: Handle) -> None:
        if handle.process.poll() is None:
            handle.process.send_signal(signal.SIGTERM)

    def wait_stopped(self, handle: Handle, timeout: int) -> int:
        if handle.ready_fd is not None:
            os.close(handle.ready_fd)
            handle.ready_fd = None
        try:
            return handle.process.wait(timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            handle.process.kill()
            handle.process.wait()
            raise ValueError("dynamic network collector shutdown timed out") from exc
