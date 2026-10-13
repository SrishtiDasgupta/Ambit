"""Controlled Linux execution for deterministic DNS calibration cells."""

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

from .network_dns_calibration_capture import build_dns_calibration_stream_from_files_v01
from .network_dns_calibration_workload_v01 import build_query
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


_PROFILES = {
    NetworkQualificationProfile.DNS_SUCCESS: (b"success.ambit.test", 0, b"\xc0\x00\x02\x0a"),
    NetworkQualificationProfile.DNS_NO_ANSWER: (b"empty.ambit.test", 0, None),
    NetworkQualificationProfile.DNS_FAILURE: (b"failure.ambit.test", 3, None),
}


class NetworkDnsCalibrationLinuxError(RuntimeError):
    """Raised when controlled DNS calibration cannot be sealed."""


@dataclass(frozen=True)
class NetworkDnsCalibrationLinuxConfiguration:
    python: Path
    collector: Path
    bpf_object: Path
    cgroup_probe: Path
    repository_root: Path
    cgroup_parent: Path
    output_directory: Path
    cluster_name: str
    profile: NetworkQualificationProfile
    timeout_seconds: int = 10

    def validate(self) -> None:
        if self.profile not in _PROFILES:
            raise NetworkDnsCalibrationLinuxError("DNS profile is unsupported")
        if not self.cluster_name or not self.cluster_name.isascii():
            raise NetworkDnsCalibrationLinuxError("cluster name is invalid")
        if self.timeout_seconds < 1:
            raise NetworkDnsCalibrationLinuxError("timeout is invalid")


def qualification_cell(profile: NetworkQualificationProfile) -> NetworkQualificationCell:
    return NetworkQualificationCell(
        f"{profile.value}-r1", profile, 1,
        NetworkQualificationEvidenceSource.TRUSTED_DNS,
        NetworkSensorScopeMatch.EXACT, NetworkQualificationNamespace.HOST,
        1, 262_144, 1_000,
    )


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _cgroup_id(probe: Path, cgroup: Path) -> int:
    completed = subprocess.run(
        (str(probe), "--cgroup", str(cgroup)), check=False, capture_output=True
    )
    prefix = b"ambit-cgroup-id-v0.1 "
    if completed.returncode or not completed.stdout.startswith(prefix):
        raise NetworkDnsCalibrationLinuxError("cannot establish cgroup identity")
    value = int(completed.stdout[len(prefix):].strip())
    if value < 1:
        raise NetworkDnsCalibrationLinuxError("cgroup identity is invalid")
    return value


def _token(descriptor: int, timeout: int) -> None:
    try:
        ready, _, _ = select.select((descriptor,), (), (), timeout)
        if not ready or os.read(descriptor, 1) != b"1":
            raise NetworkDnsCalibrationLinuxError("workload readiness is invalid")
    finally:
        os.close(descriptor)


def _workload_identity(process: subprocess.Popen[bytes], cgroup: Path) -> tuple[int, int, str]:
    """Bind the one blocked workload process to trusted procfs identity."""

    try:
        members = tuple(
            int(item) for item in (cgroup / "cgroup.procs").read_text().splitlines()
        )
        status = Path(f"/proc/{process.pid}/status").read_text().splitlines()
        comm = Path(f"/proc/{process.pid}/comm").read_text().rstrip("\n")
    except (OSError, ValueError) as exc:
        raise NetworkDnsCalibrationLinuxError(
            "cannot bind the blocked workload identity"
        ) from exc
    fields = {
        line.split(":", 1)[0]: line.split(":", 1)[1].split()
        for line in status if ":" in line
    }
    try:
        uids = tuple(int(item) for item in fields["Uid"])
        gids = tuple(int(item) for item in fields["Gid"])
    except (KeyError, ValueError) as exc:
        raise NetworkDnsCalibrationLinuxError("workload credentials are invalid") from exc
    if (
        members != (process.pid,)
        or len(uids) != 4 or len(set(uids)) != 1
        or len(gids) != 4 or len(set(gids)) != 1
        or not comm or len(comm.encode("utf-8")) > 16 or "\0" in comm
    ):
        raise NetworkDnsCalibrationLinuxError("workload identity is ambiguous")
    try:
        comm.encode("ascii")
    except UnicodeEncodeError as exc:
        raise NetworkDnsCalibrationLinuxError("workload comm is non-ASCII") from exc
    return uids[0], gids[0], comm


def _response(profile: NetworkQualificationProfile, query: bytes) -> bytes:
    name, resolver_code, address = _PROFILES[profile]
    transaction = 0xA101 + tuple(_PROFILES).index(profile)
    if query != build_query(transaction, name):
        raise NetworkDnsCalibrationLinuxError("server received an unexpected query")
    answer = b"" if address is None else (
        b"\xc0\x0c\x00\x01\x00\x01\x00\x00\x00\x3c\x00\x04" + address
    )
    return (
        transaction.to_bytes(2, "big")
        + (0x8180 | resolver_code).to_bytes(2, "big")
        + b"\x00\x01"
        + (1 if address is not None else 0).to_bytes(2, "big")
        + b"\x00\x00\x00\x00" + query[12:] + answer
    )


def _stop(process: subprocess.Popen[bytes], timeout: int) -> None:
    if process.poll() is None:
        process.send_signal(signal.SIGTERM)
    try:
        result = process.wait(timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        process.kill()
        process.wait()
        raise NetworkDnsCalibrationLinuxError("collector stop timed out") from exc
    if result:
        detail = process.stderr.read().decode("utf-8", "replace") if process.stderr else ""
        raise NetworkDnsCalibrationLinuxError(f"collector returned {result}: {detail.strip()}")


def execute_network_dns_calibration_cell_v01(
    configuration: NetworkDnsCalibrationLinuxConfiguration,
) -> Path:
    """Execute, independently compare, and seal one DNS profile."""

    configuration.validate()
    if os.geteuid() != 0:
        raise NetworkDnsCalibrationLinuxError("executor requires root")
    inputs = (
        configuration.python, configuration.collector, configuration.bpf_object,
        configuration.cgroup_probe,
    )
    if any(not path.is_absolute() or path.is_symlink() or not path.is_file() for path in inputs):
        raise NetworkDnsCalibrationLinuxError("calibration input is unsafe")
    if not configuration.repository_root.is_absolute() or not configuration.repository_root.is_dir():
        raise NetworkDnsCalibrationLinuxError("repository root is unsafe")
    if not configuration.output_directory.is_absolute() or configuration.output_directory.exists():
        raise NetworkDnsCalibrationLinuxError("output directory is unsafe")
    configuration.output_directory.mkdir(mode=0o700)
    cgroup = configuration.cgroup_parent / f"ambit-dns-cal-{uuid.uuid4().hex}"
    raw = configuration.output_directory / "network.raw"
    terminal = configuration.output_directory / "collector-terminal.json"
    truth_path = configuration.output_directory / "workload.json"
    stream_path = configuration.output_directory / "network.jsonl"
    collector: subprocess.Popen[bytes] | None = None
    workload: subprocess.Popen[bytes] | None = None
    server: socket.socket | None = None
    started_at = datetime.now(timezone.utc)
    started_boot_ns = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
    try:
        cgroup.mkdir(mode=0o755)
        cgroup_id = _cgroup_id(configuration.cgroup_probe, cgroup)
        server = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        server.bind(("127.0.0.1", 0))
        server.settimeout(configuration.timeout_seconds)
        port = int(server.getsockname()[1])
        ready_read, ready_write = os.pipe()
        release_read, release_write = os.pipe()
        command = (
            "/bin/sh", "-c", 'printf "%s\\n" "$$" > "$1"; shift; exec "$@"',
            "sh", str(cgroup / "cgroup.procs"), str(configuration.python), "-m",
            "src.ambit.network_dns_calibration_workload_v01",
            configuration.profile.value, str(cgroup_id), str(port),
            str(ready_write), str(release_read), str(truth_path),
        )
        workload = subprocess.Popen(
            command, cwd=configuration.repository_root, stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            pass_fds=(ready_write, release_read),
        )
        os.close(ready_write)
        os.close(release_read)
        _token(ready_read, configuration.timeout_seconds)
        workload_uid, workload_gid, workload_comm = _workload_identity(workload, cgroup)
        host_netns = os.stat("/proc/self/ns/net", follow_symlinks=True).st_ino
        workload_netns = os.stat(
            f"/proc/{workload.pid}/ns/net", follow_symlinks=True
        ).st_ino
        collector = subprocess.Popen(
            (
                str(configuration.collector), str(configuration.bpf_object), str(cgroup),
                str(raw), str(terminal), str(port), str(workload.pid),
                str(workload.pid), str(workload_uid), str(workload_gid), workload_comm,
                str(cgroup_id), str(workload_netns),
            ),
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        assert collector.stdout is not None
        ready, _, _ = select.select((collector.stdout.fileno(),), (), (), configuration.timeout_seconds)
        if not ready or collector.stdout.readline() != b'{"ready":true}\n':
            detail = collector.stderr.read().decode("utf-8", "replace") if collector.stderr else ""
            raise NetworkDnsCalibrationLinuxError(f"collector readiness failed: {detail.strip()}")
        if os.write(release_write, b"R") != 1:
            raise NetworkDnsCalibrationLinuxError("cannot release workload")
        os.close(release_write)
        query, peer = server.recvfrom(512)
        server.sendto(_response(configuration.profile, query), peer)
        if workload.wait(timeout=configuration.timeout_seconds):
            detail = workload.stderr.read().decode("utf-8", "replace") if workload.stderr else ""
            raise NetworkDnsCalibrationLinuxError(f"workload failed: {detail.strip()}")
        observed_truth = read_network_qualification_workload(truth_path)
        if observed_truth.profile is not configuration.profile:
            raise NetworkDnsCalibrationLinuxError("workload profile disagrees")
        _stop(collector, configuration.timeout_seconds)
        collector_pid = collector.pid
        collector = None
        context = NetworkSensorContext(
            f"network-dns-sensor:{uuid.uuid4()}", configuration.cluster_name,
            socket.gethostname(), collector_pid, 0,
            Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
            "ambit-network-dns-calibration", "0.1", _digest(configuration.collector),
            os.uname().release, _digest(Path("/sys/kernel/btf/vmlinux")),
            "ambit.network-capture/v0.2", NetworkSensorScopeType.CGROUP_V2,
            NetworkSensorScopeMatch.EXACT, 262_144, 1_000, 253, 108,
            cgroup_id, str(cgroup), started_at, started_boot_ns,
        )
        records = build_dns_calibration_stream_from_files_v01(context, raw, terminal)
        write_network_sensor_stream(stream_path, records)
        cell = qualification_cell(configuration.profile)
        topology = NetworkQualificationTopologyEvidence(
            cell.cell_id, cell.profile, cgroup_id, str(cgroup), cgroup_id, str(cgroup),
            host_netns, workload_netns,
        )
        result = validate_network_qualification_cell(cell, records, observed_truth, topology)
        write_network_qualification_cell(configuration.output_directory / "cell.json", cell)
        write_network_qualification_topology(configuration.output_directory / "topology.json", topology)
        write_network_qualification_result(configuration.output_directory / "qualification-result.json", result)
        if result.disposition is not NetworkQualificationDisposition.PASS:
            raise NetworkDnsCalibrationLinuxError(
                "independent qualification rejected the cell: " + ",".join(result.failures)
            )
        return stream_path
    finally:
        for process in (workload, collector):
            if process is not None and process.poll() is None:
                process.kill()
                process.wait()
        if server is not None:
            server.close()
        try:
            cgroup.rmdir()
        except OSError:
            pass
