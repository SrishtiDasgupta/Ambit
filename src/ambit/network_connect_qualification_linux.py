"""Controlled Linux execution of the first network collector qualification cell."""

from __future__ import annotations

import hashlib
import os
import select
import signal
import socket
import subprocess
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .network_connect_qualification_capture import (
    build_network_connect_qualification_stream_from_files,
)
from .schemas.network_sensor_records import (
    NetworkSensorContext,
    NetworkSensorScopeMatch,
    NetworkSensorScopeType,
)
from .storage.jsonl_network_sensor_records import write_network_sensor_stream


class NetworkConnectQualificationLinuxError(RuntimeError):
    """Raised when the controlled successful-connect observation cannot complete."""


@dataclass(frozen=True)
class NetworkConnectQualificationLinuxConfiguration:
    collector: Path
    bpf_object: Path
    workload: Path
    cgroup_probe: Path
    cgroup_parent: Path
    output_directory: Path
    cluster_name: str
    readiness_timeout_seconds: int = 10
    stop_timeout_seconds: int = 10


def collector_command(
    configuration: NetworkConnectQualificationLinuxConfiguration,
    cgroup_id: int,
    raw: Path,
    terminal: Path,
    ready_fd: int,
) -> tuple[str, ...]:
    """Return the exact privileged collector command."""

    return (
        str(configuration.collector), str(configuration.bpf_object), str(cgroup_id),
        str(raw), str(terminal), str(ready_fd),
    )


def workload_command(
    configuration: NetworkConnectQualificationLinuxConfiguration,
    cgroup: Path,
    cgroup_id: int,
    port: int,
    ready_fd: int,
    release_fd: int,
    truth: Path,
) -> tuple[str, ...]:
    """Return the gate-before-connect workload command in the exact cgroup."""

    return (
        "/bin/sh", "-c", 'printf "%s\\n" "$$" > "$1"; shift; exec "$@"', "sh",
        str(cgroup / "cgroup.procs"), str(configuration.workload),
        "connect-ipv4-tcp-success", str(cgroup_id), str(port), str(ready_fd),
        str(release_fd), str(truth),
    )


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read_token(descriptor: int, timeout_seconds: int) -> bytes:
    try:
        ready, _, _ = select.select((descriptor,), (), (), timeout_seconds)
        if not ready:
            raise NetworkConnectQualificationLinuxError("readiness token timed out")
        value = os.read(descriptor, 2)
        if value != b"1":
            raise NetworkConnectQualificationLinuxError("readiness token is invalid")
        return value
    finally:
        os.close(descriptor)


def _cgroup_id(probe: Path, cgroup: Path) -> int:
    completed = subprocess.run(
        (str(probe), "--cgroup", str(cgroup)),
        check=False,
        capture_output=True,
    )
    prefix = b"ambit-cgroup-id-v0.1 "
    if completed.returncode != 0 or not completed.stdout.startswith(prefix):
        raise NetworkConnectQualificationLinuxError("cannot read cgroup identity")
    try:
        value = int(completed.stdout[len(prefix) :].strip())
    except ValueError as exc:
        raise NetworkConnectQualificationLinuxError("invalid cgroup identity") from exc
    if value < 1:
        raise NetworkConnectQualificationLinuxError("invalid cgroup identity")
    return value


def _stop(process: subprocess.Popen[bytes], timeout: int) -> None:
    if process.poll() is None:
        process.send_signal(signal.SIGTERM)
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        process.kill()
        process.wait()
        raise NetworkConnectQualificationLinuxError("collector stop timed out") from exc
    if process.returncode != 0:
        raise NetworkConnectQualificationLinuxError(
            f"collector returned {process.returncode}"
        )


def _collector_readiness(process: subprocess.Popen[bytes], descriptor: int, timeout: int) -> None:
    """Require readiness and retain libbpf diagnostics when startup already failed."""

    try:
        _read_token(descriptor, timeout)
    except NetworkConnectQualificationLinuxError as exc:
        if process.poll() is None:
            try:
                process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                raise exc
        stderr = process.stderr.read() if process.stderr is not None else b""
        detail = stderr.decode("utf-8", "replace").strip()
        suffix = f": {detail}" if detail else ""
        raise NetworkConnectQualificationLinuxError(
            f"collector stopped before readiness ({process.returncode}){suffix}"
        ) from exc


def execute_network_connect_qualification_cell(
    configuration: NetworkConnectQualificationLinuxConfiguration,
) -> Path:
    """Run exactly one gated IPv4/TCP successful-connect observation as root."""

    if os.geteuid() != 0:
        raise NetworkConnectQualificationLinuxError("executor requires root")
    if any(not path.is_absolute() or path.is_symlink() or not path.is_file() for path in (
        configuration.collector, configuration.bpf_object, configuration.workload,
        configuration.cgroup_probe,
    )):
        raise NetworkConnectQualificationLinuxError("executable input is unsafe")
    if not configuration.output_directory.is_absolute() or configuration.output_directory.exists():
        raise NetworkConnectQualificationLinuxError("output directory is unsafe")
    configuration.output_directory.mkdir(mode=0o700)
    cgroup = configuration.cgroup_parent / f"ambit-netqual-{uuid.uuid4().hex}"
    raw = configuration.output_directory / "network.raw"
    terminal = configuration.output_directory / "collector-terminal.json"
    truth = configuration.output_directory / "workload.json"
    stream = configuration.output_directory / "network.jsonl"
    collector: subprocess.Popen[bytes] | None = None
    workload: subprocess.Popen[bytes] | None = None
    server: socket.socket | None = None
    started_at = datetime.now(timezone.utc)
    started_boot_ns = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
    collector_pid = 0
    try:
        cgroup.mkdir(mode=0o755)
        cgroup_id = _cgroup_id(configuration.cgroup_probe, cgroup)
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        port = server.getsockname()[1]
        collector_read, collector_write = os.pipe()
        collector = subprocess.Popen(
            collector_command(configuration, cgroup_id, raw, terminal, collector_write),
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            pass_fds=(collector_write,),
        )
        collector_pid = collector.pid
        os.close(collector_write)
        _collector_readiness(collector, collector_read, configuration.readiness_timeout_seconds)
        ready_read, ready_write = os.pipe()
        release_read, release_write = os.pipe()
        command = workload_command(
            configuration, cgroup, cgroup_id, port, ready_write, release_read, truth
        )
        workload = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, pass_fds=(ready_write, release_read))
        os.close(ready_write); os.close(release_read)
        _read_token(ready_read, configuration.readiness_timeout_seconds)
        if os.write(release_write, b"R") != 1:
            raise NetworkConnectQualificationLinuxError("cannot release workload")
        os.close(release_write)
        accepted, _ = server.accept(); accepted.close()
        if workload.wait(timeout=configuration.readiness_timeout_seconds) != 0:
            raise NetworkConnectQualificationLinuxError("workload failed")
        _stop(collector, configuration.stop_timeout_seconds)
        collector = None
        context = NetworkSensorContext(
            sensor_instance_id=f"network-sensor:{uuid.uuid4()}", cluster_name=configuration.cluster_name,
            node_name=socket.gethostname(), collector_pid=collector_pid, collector_euid=0,
            boot_id=Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
            sensor_name="ambit-network-connect-qualification", sensor_version="0.1",
            sensor_binary_sha256=_digest(configuration.collector), kernel_release=os.uname().release,
            btf_sha256=_digest(Path("/sys/kernel/btf/vmlinux")), capture_contract="ambit.network-capture/v0.2",
            scope_type=NetworkSensorScopeType.CGROUP_V2, scope_match=NetworkSensorScopeMatch.EXACT,
            ring_buffer_capacity_bytes=262144, drain_interval_microseconds=100000,
            maximum_name_bytes=253, maximum_unix_address_bytes=108, target_cgroup_id=cgroup_id,
            target_cgroup_path=str(cgroup), started_at_utc=started_at,
            started_boot_ns=started_boot_ns,
        )
        write_network_sensor_stream(stream, build_network_connect_qualification_stream_from_files(context, raw, terminal))
        return stream
    finally:
        if workload is not None and workload.poll() is None:
            workload.kill(); workload.wait()
        if collector is not None:
            try: _stop(collector, configuration.stop_timeout_seconds)
            except NetworkConnectQualificationLinuxError: pass
        if server is not None: server.close()
        try: cgroup.rmdir()
        except OSError: pass
