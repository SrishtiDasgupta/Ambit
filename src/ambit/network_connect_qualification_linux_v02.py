"""Controlled Linux execution for deterministic v0.2 connect qualification cells."""

from __future__ import annotations

import hashlib
import json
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
    build_network_connect_qualification_v02_stream_from_files,
)
from .network_sensor_qualification_validator import validate_network_qualification_cell
from .schemas.network_sensor_qualification import (
    NetworkQualificationCell,
    NetworkQualificationDisposition,
    NetworkQualificationEvidenceSource,
    NetworkQualificationNamespace,
    NetworkQualificationProfile,
    NetworkQualificationTopologyEvidence,
)
from .schemas.network_sensor_records import (
    NetworkSensorContext,
    NetworkSensorScopeMatch,
    NetworkSensorScopeType,
)
from .storage.json_network_sensor_qualification import (
    read_network_qualification_workload,
    write_network_qualification_cell,
    write_network_qualification_result,
    write_network_qualification_topology,
)
from .storage.jsonl_network_sensor_records import write_network_sensor_stream


_SUPPORTED = frozenset({
    NetworkQualificationProfile.CONNECT_IPV4_TCP_SUCCESS,
    NetworkQualificationProfile.CONNECT_IPV4_TCP_REFUSED,
    NetworkQualificationProfile.CONNECT_IPV4_TCP_UNREACHABLE,
    NetworkQualificationProfile.PERMISSION_DENIED,
    NetworkQualificationProfile.CONNECT_IPV6_TCP_SUCCESS,
    NetworkQualificationProfile.CONNECT_IPV6_TCP_REFUSED,
    NetworkQualificationProfile.CONNECT_UNIX_PATHNAME_STREAM_SUCCESS,
    NetworkQualificationProfile.CONNECT_UNIX_ABSTRACT_STREAM_SUCCESS,
})
_SUCCESS = frozenset({
    NetworkQualificationProfile.CONNECT_IPV4_TCP_SUCCESS,
    NetworkQualificationProfile.CONNECT_IPV6_TCP_SUCCESS,
    NetworkQualificationProfile.CONNECT_UNIX_PATHNAME_STREAM_SUCCESS,
    NetworkQualificationProfile.CONNECT_UNIX_ABSTRACT_STREAM_SUCCESS,
})


class NetworkConnectQualificationLinuxV02Error(RuntimeError):
    """Raised when a controlled v0.2 connect observation cannot complete."""


@dataclass(frozen=True)
class NetworkConnectQualificationLinuxV02Configuration:
    collector: Path
    bpf_object: Path
    workload: Path
    cgroup_probe: Path
    denial_policy_loader: Path
    denial_policy_bpf_object: Path
    cgroup_parent: Path
    output_directory: Path
    cluster_name: str
    profile: NetworkQualificationProfile
    readiness_timeout_seconds: int = 10
    stop_timeout_seconds: int = 10

    def validate(self) -> None:
        if not isinstance(self.profile, NetworkQualificationProfile) or self.profile not in _SUPPORTED:
            raise NetworkConnectQualificationLinuxV02Error(
                "profile is not implemented by the deterministic v0.2 executor"
            )
        if not self.cluster_name or not self.cluster_name.isascii():
            raise NetworkConnectQualificationLinuxV02Error("cluster name is invalid")
        if self.readiness_timeout_seconds < 1 or self.stop_timeout_seconds < 1:
            raise NetworkConnectQualificationLinuxV02Error("timeout is invalid")


def collector_command(
    configuration: NetworkConnectQualificationLinuxV02Configuration,
    cgroup_id: int,
    raw: Path,
    terminal: Path,
    ready_fd: int,
) -> tuple[str, ...]:
    return (
        str(configuration.collector), str(configuration.bpf_object), str(cgroup_id),
        str(raw), str(terminal), str(ready_fd),
    )


def denial_policy_command(
    configuration: NetworkConnectQualificationLinuxV02Configuration,
    cgroup: Path,
    ready_fd: int,
    stop_fd: int,
) -> tuple[str, ...]:
    return (
        str(configuration.denial_policy_loader),
        str(configuration.denial_policy_bpf_object),
        str(cgroup),
        str(ready_fd),
        str(stop_fd),
    )


def workload_command(
    configuration: NetworkConnectQualificationLinuxV02Configuration,
    cgroup: Path,
    cgroup_id: int,
    endpoint: str,
    ready_fd: int,
    release_fd: int,
    truth: Path,
) -> tuple[str, ...]:
    return (
        "/bin/sh", "-c", 'printf "%s\\n" "$$" > "$1"; shift; exec "$@"', "sh",
        str(cgroup / "cgroup.procs"), str(configuration.workload),
        configuration.profile.value, str(cgroup_id), endpoint, str(ready_fd),
        str(release_fd), str(truth),
    )


def qualification_cell(profile: NetworkQualificationProfile) -> NetworkQualificationCell:
    """Return the frozen one-repeat declaration for a deterministic v0.2 cell."""

    if profile not in _SUPPORTED:
        raise NetworkConnectQualificationLinuxV02Error(
            "profile is not implemented by the deterministic v0.2 executor"
        )
    return NetworkQualificationCell(
        cell_id=f"{profile.value}-r1",
        profile=profile,
        repeat=1,
        evidence_source=NetworkQualificationEvidenceSource.KERNEL_SOCKET,
        scope_match=NetworkSensorScopeMatch.EXACT,
        namespace=NetworkQualificationNamespace.HOST,
        expected_attempts=1,
        ring_capacity_bytes=262_144,
        drain_interval_microseconds=1_000,
    )


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read_token(descriptor: int, timeout_seconds: int) -> None:
    try:
        ready, _, _ = select.select((descriptor,), (), (), timeout_seconds)
        if not ready or os.read(descriptor, 2) != b"1":
            raise NetworkConnectQualificationLinuxV02Error("readiness token is invalid")
    finally:
        os.close(descriptor)


def _cgroup_id(probe: Path, cgroup: Path) -> int:
    completed = subprocess.run((str(probe), "--cgroup", str(cgroup)), check=False, capture_output=True)
    prefix = b"ambit-cgroup-id-v0.1 "
    if completed.returncode != 0 or not completed.stdout.startswith(prefix):
        raise NetworkConnectQualificationLinuxV02Error("cannot read cgroup identity")
    try:
        result = int(completed.stdout[len(prefix):].strip())
    except ValueError as exc:
        raise NetworkConnectQualificationLinuxV02Error("invalid cgroup identity") from exc
    if result < 1:
        raise NetworkConnectQualificationLinuxV02Error("invalid cgroup identity")
    return result


def _stop(process: subprocess.Popen[bytes], timeout: int) -> None:
    if process.poll() is None:
        process.send_signal(signal.SIGTERM)
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        process.kill()
        process.wait()
        raise NetworkConnectQualificationLinuxV02Error("collector stop timed out") from exc
    if process.returncode != 0:
        raise NetworkConnectQualificationLinuxV02Error(f"collector returned {process.returncode}")


def _collector_readiness(process: subprocess.Popen[bytes], descriptor: int, timeout: int) -> None:
    try:
        _read_token(descriptor, timeout)
    except NetworkConnectQualificationLinuxV02Error as exc:
        if process.poll() is None:
            try:
                process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                raise exc
        stderr = process.stderr.read() if process.stderr is not None else b""
        detail = stderr.decode("utf-8", "replace").strip()
        raise NetworkConnectQualificationLinuxV02Error(
            f"collector stopped before readiness ({process.returncode})" + (f": {detail}" if detail else "")
        ) from exc


def _policy_readiness(process: subprocess.Popen[bytes], descriptor: int, timeout: int) -> None:
    try:
        _read_token(descriptor, timeout)
    except NetworkConnectQualificationLinuxV02Error as exc:
        if process.poll() is None:
            try:
                process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                raise exc
        stderr = process.stderr.read() if process.stderr is not None else b""
        detail = stderr.decode("utf-8", "replace").strip()
        raise NetworkConnectQualificationLinuxV02Error(
            f"denial policy stopped before readiness ({process.returncode})"
            + (f": {detail}" if detail else "")
        ) from exc


def _stop_policy(process: subprocess.Popen[bytes], descriptor: int, timeout: int) -> None:
    try:
        if os.write(descriptor, b"S") != 1:
            raise NetworkConnectQualificationLinuxV02Error("cannot stop denial policy")
    finally:
        os.close(descriptor)
    try:
        returncode = process.wait(timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        process.kill()
        process.wait()
        raise NetworkConnectQualificationLinuxV02Error("denial policy stop timed out") from exc
    if returncode != 0:
        detail = process.stderr.read().decode("utf-8", "replace") if process.stderr else ""
        raise NetworkConnectQualificationLinuxV02Error(
            f"denial policy returned {returncode}" + (f": {detail.strip()}" if detail else "")
        )


def _write_policy_evidence(
    path: Path,
    configuration: NetworkConnectQualificationLinuxV02Configuration,
    cgroup: Path,
    cgroup_id: int,
) -> None:
    value = {
        "cgroup_id": cgroup_id,
        "cgroup_path": str(cgroup),
        "disposition": "attached-and-removed",
        "effect": "deny-ipv4-loopback-connect",
        "expected_errno": "EPERM",
        "policy_bpf_object_sha256": _digest(configuration.denial_policy_bpf_object),
        "policy_loader_sha256": _digest(configuration.denial_policy_loader),
        "schema_version": "ambit.network-connect-denial-policy/v0.1",
    }
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        payload = (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()
        offset = 0
        while offset < len(payload):
            written = os.write(descriptor, payload[offset:])
            if written < 1:
                raise NetworkConnectQualificationLinuxV02Error(
                    "cannot write denial policy evidence"
                )
            offset += written
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _listener(profile: NetworkQualificationProfile, _output: Path) -> tuple[socket.socket, str, Path | None]:
    cleanup: Path | None = None
    if profile in {
        NetworkQualificationProfile.CONNECT_IPV4_TCP_SUCCESS,
        NetworkQualificationProfile.CONNECT_IPV4_TCP_REFUSED,
        NetworkQualificationProfile.CONNECT_IPV4_TCP_UNREACHABLE,
        NetworkQualificationProfile.PERMISSION_DENIED,
    }:
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.bind(("127.0.0.1", 0))
        endpoint = str(server.getsockname()[1])
    elif profile in {NetworkQualificationProfile.CONNECT_IPV6_TCP_SUCCESS, NetworkQualificationProfile.CONNECT_IPV6_TCP_REFUSED}:
        server = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
        server.bind(("::1", 0))
        endpoint = str(server.getsockname()[1])
    elif profile is NetworkQualificationProfile.CONNECT_UNIX_PATHNAME_STREAM_SUCCESS:
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        # AF_UNIX pathname capacity is only 108 bytes. Evidence roots can be much
        # longer, so use a unique short host-local rendezvous and always remove it.
        cleanup = Path("/var/tmp") / f"ambit-nq-{uuid.uuid4().hex[:16]}.sock"
        endpoint = str(cleanup)
        server.bind(endpoint)
    else:
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        endpoint = f"ambit-netqual-{uuid.uuid4().hex}"
        server.bind("\0" + endpoint)
    if profile in _SUCCESS:
        server.listen(1)
    return server, endpoint, cleanup


def execute_network_connect_qualification_v02_cell(
    configuration: NetworkConnectQualificationLinuxV02Configuration,
) -> Path:
    """Run one gated deterministic v0.2 connect cell and seal canonical JSONL."""

    configuration.validate()
    if os.geteuid() != 0:
        raise NetworkConnectQualificationLinuxV02Error("executor requires root")
    inputs = (
        configuration.collector,
        configuration.bpf_object,
        configuration.workload,
        configuration.cgroup_probe,
        configuration.denial_policy_loader,
        configuration.denial_policy_bpf_object,
    )
    if any(not path.is_absolute() or path.is_symlink() or not path.is_file() for path in inputs):
        raise NetworkConnectQualificationLinuxV02Error("executable input is unsafe")
    if not configuration.cgroup_parent.is_absolute() or not configuration.cgroup_parent.is_dir():
        raise NetworkConnectQualificationLinuxV02Error("cgroup parent is unsafe")
    if not configuration.output_directory.is_absolute() or configuration.output_directory.exists():
        raise NetworkConnectQualificationLinuxV02Error("output directory is unsafe")
    configuration.output_directory.mkdir(mode=0o700)
    cgroup = configuration.cgroup_parent / f"ambit-netqual-v02-{uuid.uuid4().hex}"
    raw = configuration.output_directory / "network.raw"
    terminal = configuration.output_directory / "collector-terminal.json"
    truth = configuration.output_directory / "workload.json"
    stream = configuration.output_directory / "network.jsonl"
    collector: subprocess.Popen[bytes] | None = None
    denial_policy: subprocess.Popen[bytes] | None = None
    denial_policy_stop_write: int | None = None
    workload: subprocess.Popen[bytes] | None = None
    server: socket.socket | None = None
    socket_path: Path | None = None
    started_at = datetime.now(timezone.utc)
    started_boot_ns = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
    collector_pid = 0
    try:
        cgroup.mkdir(mode=0o755)
        cgroup_id = _cgroup_id(configuration.cgroup_probe, cgroup)
        server, endpoint, socket_path = _listener(configuration.profile, configuration.output_directory)
        server.settimeout(configuration.readiness_timeout_seconds)
        collector_read, collector_write = os.pipe()
        collector = subprocess.Popen(
            collector_command(configuration, cgroup_id, raw, terminal, collector_write),
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            pass_fds=(collector_write,),
        )
        collector_pid = collector.pid
        os.close(collector_write)
        _collector_readiness(collector, collector_read, configuration.readiness_timeout_seconds)
        if configuration.profile is NetworkQualificationProfile.PERMISSION_DENIED:
            policy_ready_read, policy_ready_write = os.pipe()
            policy_stop_read, denial_policy_stop_write = os.pipe()
            denial_policy = subprocess.Popen(
                denial_policy_command(
                    configuration, cgroup, policy_ready_write, policy_stop_read
                ),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                pass_fds=(policy_ready_write, policy_stop_read),
            )
            os.close(policy_ready_write)
            os.close(policy_stop_read)
            _policy_readiness(
                denial_policy, policy_ready_read, configuration.readiness_timeout_seconds
            )
        ready_read, ready_write = os.pipe()
        release_read, release_write = os.pipe()
        workload = subprocess.Popen(
            workload_command(configuration, cgroup, cgroup_id, endpoint, ready_write, release_read, truth),
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            pass_fds=(ready_write, release_read),
        )
        os.close(ready_write)
        os.close(release_read)
        _read_token(ready_read, configuration.readiness_timeout_seconds)
        if os.write(release_write, b"R") != 1:
            raise NetworkConnectQualificationLinuxV02Error("cannot release workload")
        os.close(release_write)
        if configuration.profile in _SUCCESS:
            accepted, _ = server.accept()
            accepted.close()
        if workload.wait(timeout=configuration.readiness_timeout_seconds) != 0:
            detail = workload.stderr.read().decode("utf-8", "replace") if workload.stderr else ""
            raise NetworkConnectQualificationLinuxV02Error(f"workload failed: {detail.strip()}")
        if denial_policy is not None and denial_policy_stop_write is not None:
            _stop_policy(
                denial_policy,
                denial_policy_stop_write,
                configuration.stop_timeout_seconds,
            )
            denial_policy = None
            denial_policy_stop_write = None
            _write_policy_evidence(
                configuration.output_directory / "denial-policy.json",
                configuration,
                cgroup,
                cgroup_id,
            )
        observed_truth = read_network_qualification_workload(truth)
        if observed_truth.profile is not configuration.profile:
            raise NetworkConnectQualificationLinuxV02Error("workload profile disagrees")
        _stop(collector, configuration.stop_timeout_seconds)
        collector = None
        context = NetworkSensorContext(
            sensor_instance_id=f"network-sensor:{uuid.uuid4()}", cluster_name=configuration.cluster_name,
            node_name=socket.gethostname(), collector_pid=collector_pid, collector_euid=0,
            boot_id=Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
            sensor_name="ambit-network-connect-qualification", sensor_version="0.2",
            sensor_binary_sha256=_digest(configuration.collector), kernel_release=os.uname().release,
            btf_sha256=_digest(Path("/sys/kernel/btf/vmlinux")), capture_contract="ambit.network-capture/v0.2",
            scope_type=NetworkSensorScopeType.CGROUP_V2, scope_match=NetworkSensorScopeMatch.EXACT,
            ring_buffer_capacity_bytes=262144, drain_interval_microseconds=1000,
            maximum_name_bytes=253, maximum_unix_address_bytes=108, target_cgroup_id=cgroup_id,
            target_cgroup_path=str(cgroup), started_at_utc=started_at, started_boot_ns=started_boot_ns,
        )
        write_network_sensor_stream(
            stream,
            records := build_network_connect_qualification_v02_stream_from_files(context, raw, terminal),
        )
        cell = qualification_cell(configuration.profile)
        topology = NetworkQualificationTopologyEvidence(
            cell_id=cell.cell_id,
            profile=cell.profile,
            target_cgroup_id=cgroup_id,
            target_cgroup_path=str(cgroup),
            workload_cgroup_id=cgroup_id,
            workload_cgroup_path=str(cgroup),
            host_network_namespace_inode=observed_truth.socket_truth[0].network_namespace_inode,
            workload_network_namespace_inode=observed_truth.socket_truth[0].network_namespace_inode,
        )
        result = validate_network_qualification_cell(cell, records, observed_truth, topology)
        write_network_qualification_cell(configuration.output_directory / "cell.json", cell)
        write_network_qualification_topology(configuration.output_directory / "topology.json", topology)
        write_network_qualification_result(configuration.output_directory / "qualification-result.json", result)
        if result.disposition is not NetworkQualificationDisposition.PASS:
            raise NetworkConnectQualificationLinuxV02Error(
                "independent qualification rejected the cell: " + ",".join(result.failures)
            )
        return stream
    finally:
        if workload is not None and workload.poll() is None:
            workload.kill()
            workload.wait()
        if denial_policy is not None:
            if denial_policy_stop_write is not None:
                try:
                    _stop_policy(
                        denial_policy,
                        denial_policy_stop_write,
                        configuration.stop_timeout_seconds,
                    )
                except (NetworkConnectQualificationLinuxV02Error, OSError):
                    pass
            elif denial_policy.poll() is None:
                denial_policy.kill()
                denial_policy.wait()
        if collector is not None:
            try:
                _stop(collector, configuration.stop_timeout_seconds)
            except NetworkConnectQualificationLinuxV02Error:
                pass
        if server is not None:
            server.close()
        if socket_path is not None:
            try:
                socket_path.unlink()
            except FileNotFoundError:
                pass
        try:
            cgroup.rmdir()
        except OSError:
            pass
