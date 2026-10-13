"""Controlled Linux execution for deterministic v0.3 socket lifecycle cells."""

from __future__ import annotations

import hashlib
import json
import os
import re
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
    build_network_socket_operation_v03_stream_from_files,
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


_SUPPORTED = frozenset(
    {
        NetworkQualificationProfile.BIND_IPV4_TCP_SUCCESS,
        NetworkQualificationProfile.BIND_IPV6_TCP_SUCCESS,
        NetworkQualificationProfile.BIND_UNIX_PATHNAME_SUCCESS,
        NetworkQualificationProfile.LISTEN_ACCEPT_IPV4_TCP_SUCCESS,
        NetworkQualificationProfile.LISTEN_ACCEPT_IPV6_TCP_SUCCESS,
        NetworkQualificationProfile.LISTEN_ACCEPT_UNIX_PATHNAME_SUCCESS,
        NetworkQualificationProfile.TRANSFER_IPV4_UDP,
        NetworkQualificationProfile.TRANSFER_IPV6_UDP,
        NetworkQualificationProfile.TRANSFER_UNIX_DATAGRAM_PATHNAME,
        NetworkQualificationProfile.TRANSFER_UNIX_DATAGRAM_ABSTRACT,
        NetworkQualificationProfile.TRANSFER_UNIX_DATAGRAM_UNNAMED,
        NetworkQualificationProfile.SHUTDOWN_IPV4_TCP,
        NetworkQualificationProfile.CONCURRENT_SOCKETS,
        NetworkQualificationProfile.RAPID_SOCKET_CHURN,
        NetworkQualificationProfile.FD_REUSE,
        NetworkQualificationProfile.DESCENDANT_SCOPE,
        NetworkQualificationProfile.OUTSIDE_SCOPE,
        NetworkQualificationProfile.APPTAINER_NETWORK_NAMESPACE,
        NetworkQualificationProfile.LOSS_SENTINEL,
        NetworkQualificationProfile.INTERRUPTED_INFLIGHT,
    }
)


class NetworkBindQualificationLinuxV03Error(RuntimeError):
    """Raised when controlled bind observation cannot complete safely."""


@dataclass(frozen=True)
class NetworkBindQualificationLinuxV03Configuration:
    collector: Path
    bpf_object: Path
    workload: Path
    cgroup_probe: Path
    cgroup_parent: Path
    output_directory: Path
    cluster_name: str
    profile: NetworkQualificationProfile
    container_runtime: Path | None = None
    container_image: Path | None = None
    readiness_timeout_seconds: int = 10
    stop_timeout_seconds: int = 10

    def validate(self) -> None:
        if self.profile not in _SUPPORTED:
            raise NetworkBindQualificationLinuxV03Error(
                "profile is not implemented by the v0.3 socket executor"
            )
        if not self.cluster_name or not self.cluster_name.isascii():
            raise NetworkBindQualificationLinuxV03Error("cluster name is invalid")
        if self.readiness_timeout_seconds < 1 or self.stop_timeout_seconds < 1:
            raise NetworkBindQualificationLinuxV03Error("timeout is invalid")
        container_profile = (
            self.profile is NetworkQualificationProfile.APPTAINER_NETWORK_NAMESPACE
        )
        if container_profile != (
            self.container_runtime is not None and self.container_image is not None
        ):
            raise NetworkBindQualificationLinuxV03Error(
                "container inputs disagree with the namespace profile"
            )
        if not container_profile and (
            self.container_runtime is not None or self.container_image is not None
        ):
            raise NetworkBindQualificationLinuxV03Error(
                "container inputs are forbidden outside the namespace profile"
            )


def collector_command(
    configuration: NetworkBindQualificationLinuxV03Configuration,
    cgroup_id: int,
    raw: Path,
    terminal: Path,
    ready_fd: int,
    workload_cgroup_id: int | None = None,
) -> tuple[str, ...]:
    if configuration.profile in {
        NetworkQualificationProfile.DESCENDANT_SCOPE,
        NetworkQualificationProfile.OUTSIDE_SCOPE,
    }:
        if workload_cgroup_id is None:
            raise NetworkBindQualificationLinuxV03Error(
                "scope qualification requires the workload cgroup identity"
            )
        mode = (
            "target-and-descendants"
            if configuration.profile is NetworkQualificationProfile.DESCENDANT_SCOPE
            else "exact"
        )
        return (
            str(configuration.collector),
            str(configuration.bpf_object),
            mode,
            str(cgroup_id),
            str(workload_cgroup_id),
            str(raw),
            str(terminal),
            str(ready_fd),
        )
    return (
        str(configuration.collector),
        str(configuration.bpf_object),
        str(cgroup_id),
        str(raw),
        str(terminal),
        str(ready_fd),
    )


def workload_command(
    configuration: NetworkBindQualificationLinuxV03Configuration,
    cgroup: Path,
    cgroup_id: int,
    endpoint: str,
    ready_fd: int,
    release_fd: int,
    truth: Path,
) -> tuple[str, ...]:
    if configuration.profile is NetworkQualificationProfile.INTERRUPTED_INFLIGHT:
        payload = (str(configuration.workload), str(ready_fd), str(release_fd))
    else:
        payload = (
            str(configuration.workload),
            configuration.profile.value,
            str(cgroup_id),
            endpoint,
            str(ready_fd),
            str(release_fd),
            str(truth),
        )
    if configuration.profile is NetworkQualificationProfile.APPTAINER_NETWORK_NAMESPACE:
        if configuration.container_runtime is None or configuration.container_image is None:
            raise NetworkBindQualificationLinuxV03Error("container inputs are missing")
        payload = (
            str(configuration.container_runtime),
            "exec",
            "--cleanenv",
            "--net",
            "--network",
            "none",
            "--bind",
            f"{configuration.workload}:{configuration.workload}:ro",
            "--bind",
            f"{truth.parent}:{truth.parent}",
            str(configuration.container_image),
            *payload,
        )
    return (
        "/bin/sh",
        "-c",
        'printf "%s\\n" "$$" > "$1"; shift; exec "$@"',
        "sh",
        str(cgroup / "cgroup.procs"),
        *payload,
    )


def qualification_cell(profile: NetworkQualificationProfile) -> NetworkQualificationCell:
    if profile not in _SUPPORTED:
        raise NetworkBindQualificationLinuxV03Error("unsupported socket profile")
    expected_attempts = {
        NetworkQualificationProfile.CONCURRENT_SOCKETS: 64,
        NetworkQualificationProfile.RAPID_SOCKET_CHURN: 128,
        NetworkQualificationProfile.FD_REUSE: 64,
        NetworkQualificationProfile.LOSS_SENTINEL: 16_384,
    }.get(profile, 1)
    return NetworkQualificationCell(
        cell_id=f"{profile.value}-r1",
        profile=profile,
        repeat=1,
        evidence_source=NetworkQualificationEvidenceSource.KERNEL_SOCKET,
        scope_match=(
            NetworkSensorScopeMatch.TARGET_AND_DESCENDANTS
            if profile is NetworkQualificationProfile.DESCENDANT_SCOPE
            else NetworkSensorScopeMatch.EXACT
        ),
        namespace=(
            NetworkQualificationNamespace.APPTAINER_ISOLATED
            if profile is NetworkQualificationProfile.APPTAINER_NETWORK_NAMESPACE
            else NetworkQualificationNamespace.HOST
        ),
        expected_attempts=expected_attempts,
        ring_capacity_bytes=(
            4_096 if profile is NetworkQualificationProfile.LOSS_SENTINEL else 262_144
        ),
        drain_interval_microseconds=(
            1_000_000
            if profile is NetworkQualificationProfile.LOSS_SENTINEL
            else 1_000
        ),
    )


def _digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_token(descriptor: int, timeout: int, label: str) -> None:
    try:
        ready, _, _ = select.select((descriptor,), (), (), timeout)
        if not ready or os.read(descriptor, 2) != b"1":
            raise NetworkBindQualificationLinuxV03Error(f"{label} readiness is invalid")
    finally:
        os.close(descriptor)


def _parse_namespace_ready(payload: bytes) -> int:
    match = re.fullmatch(rb"1 ([1-9][0-9]{0,9})\n", payload)
    if match is None:
        raise NetworkBindQualificationLinuxV03Error(
            "contained-worker rendezvous is invalid"
        )
    pid = int(match.group(1))
    if pid > (1 << 31) - 1:
        raise NetworkBindQualificationLinuxV03Error(
            "contained-worker rendezvous PID is invalid"
        )
    return pid


def _read_namespace_ready(descriptor: int, timeout: int) -> int:
    try:
        ready, _, _ = select.select((descriptor,), (), (), timeout)
        if not ready:
            raise NetworkBindQualificationLinuxV03Error(
                "contained-worker rendezvous timed out"
            )
        return _parse_namespace_ready(os.read(descriptor, 64))
    finally:
        os.close(descriptor)


def _parse_unified_cgroup(payload: str) -> Path:
    matches = [
        line.removeprefix("0::")
        for line in payload.splitlines()
        if line.startswith("0::")
    ]
    if len(matches) != 1:
        raise NetworkBindQualificationLinuxV03Error(
            "contained worker does not name exactly one unified cgroup"
        )
    value = Path(matches[0])
    if not value.is_absolute() or ".." in value.parts:
        raise NetworkBindQualificationLinuxV03Error(
            "contained worker cgroup path is invalid"
        )
    return value


def _process_start_ticks(pid: int) -> int:
    try:
        payload = Path(f"/proc/{pid}/stat").read_text(encoding="ascii")
        fields = payload[payload.rindex(") ") + 2 :].split()
        value = int(fields[19])
    except (OSError, ValueError, IndexError) as exc:
        raise NetworkBindQualificationLinuxV03Error(
            "cannot bind the contained worker process identity"
        ) from exc
    if value < 1:
        raise NetworkBindQualificationLinuxV03Error(
            "contained worker process start time is invalid"
        )
    return value


def _verified_namespace_subject(
    pid: int,
    workload: Path,
    cgroup_parent: Path,
    destination_cgroup: Path,
    cgroup_probe: Path,
) -> tuple[Path, int, int, int]:
    start_ticks = _process_start_ticks(pid)
    try:
        expected = workload.stat()
        observed = Path(f"/proc/{pid}/exe").stat()
        namespace_inode = Path(f"/proc/{pid}/ns/net").stat().st_ino
    except OSError as exc:
        raise NetworkBindQualificationLinuxV03Error(
            "cannot inspect the contained worker"
        ) from exc
    if (observed.st_dev, observed.st_ino) != (expected.st_dev, expected.st_ino):
        raise NetworkBindQualificationLinuxV03Error(
            "contained-worker executable identity disagrees"
        )
    parent = cgroup_parent.resolve(strict=True)
    try:
        destination = destination_cgroup.resolve(strict=True)
        destination.relative_to(parent)
    except (OSError, ValueError) as exc:
        raise NetworkBindQualificationLinuxV03Error(
            "contained worker destination cgroup is outside the trusted hierarchy"
        ) from exc
    if destination == parent or not destination.is_dir():
        raise NetworkBindQualificationLinuxV03Error(
            "contained worker destination cgroup is not an exact delegated scope"
        )
    descriptor = -1
    try:
        descriptor = os.open(
            destination / "cgroup.procs",
            os.O_WRONLY | os.O_CLOEXEC | os.O_NOFOLLOW,
        )
        identity = f"{pid}\n".encode("ascii")
        if os.write(descriptor, identity) != len(identity):
            raise NetworkBindQualificationLinuxV03Error(
                "cannot place the contained worker in its exact cgroup"
            )
    except OSError as exc:
        raise NetworkBindQualificationLinuxV03Error(
            "cannot place the contained worker in its exact cgroup"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    try:
        cgroup_text = Path(f"/proc/{pid}/cgroup").read_text(encoding="ascii")
        relative = _parse_unified_cgroup(cgroup_text)
        observed_cgroup = (parent / str(relative).lstrip("/")).resolve(strict=True)
    except OSError as exc:
        raise NetworkBindQualificationLinuxV03Error(
            "cannot verify the contained worker cgroup placement"
        ) from exc
    if observed_cgroup != destination:
        raise NetworkBindQualificationLinuxV03Error(
            "contained worker cgroup placement disagrees"
        )
    cgroup_id = _cgroup_id(cgroup_probe, destination)
    if _process_start_ticks(pid) != start_ticks:
        raise NetworkBindQualificationLinuxV03Error(
            "contained worker changed while its identity was bound"
        )
    return destination, cgroup_id, start_ticks, namespace_inode


def _cgroup_id(probe: Path, cgroup: Path) -> int:
    completed = subprocess.run(
        (str(probe), "--cgroup", str(cgroup)),
        check=False,
        capture_output=True,
    )
    prefix = b"ambit-cgroup-id-v0.1 "
    if completed.returncode != 0 or not completed.stdout.startswith(prefix):
        raise NetworkBindQualificationLinuxV03Error("cannot read cgroup identity")
    try:
        result = int(completed.stdout[len(prefix) :].strip())
    except ValueError as exc:
        raise NetworkBindQualificationLinuxV03Error("invalid cgroup identity") from exc
    if result < 1:
        raise NetworkBindQualificationLinuxV03Error("invalid cgroup identity")
    return result


def _stop(
    process: subprocess.Popen[bytes],
    timeout: int,
    expected_returncodes: tuple[int, ...] = (0,),
) -> None:
    if process.poll() is None:
        process.send_signal(signal.SIGTERM)
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        process.kill()
        process.wait()
        raise NetworkBindQualificationLinuxV03Error("collector stop timed out") from exc
    if process.returncode not in expected_returncodes:
        detail = process.stderr.read().decode("utf-8", "replace") if process.stderr else ""
        raise NetworkBindQualificationLinuxV03Error(
            f"collector returned {process.returncode}" + (f": {detail.strip()}" if detail else "")
        )


def _wait_for_connect_syscall(pid: int, timeout: int) -> str:
    if os.uname().machine != "x86_64":
        raise NetworkBindQualificationLinuxV03Error(
            "interruption qualification requires frozen x86_64 syscall identity"
        )
    deadline = time.monotonic() + timeout
    source = Path(f"/proc/{pid}/syscall")
    while time.monotonic() < deadline:
        try:
            payload = source.read_text(encoding="ascii").strip()
        except OSError:
            payload = ""
        if payload.split(maxsplit=1)[:1] == ["42"]:
            return payload
        time.sleep(0.001)
    raise NetworkBindQualificationLinuxV03Error(
        "interrupted workload never entered connect"
    )


def _endpoint(profile: NetworkQualificationProfile) -> tuple[str, Path | None]:
    if profile in {
        NetworkQualificationProfile.BIND_UNIX_PATHNAME_SUCCESS,
        NetworkQualificationProfile.LISTEN_ACCEPT_UNIX_PATHNAME_SUCCESS,
        NetworkQualificationProfile.TRANSFER_UNIX_DATAGRAM_PATHNAME,
    }:
        path = Path("/var/tmp") / f"ambit-nqb-{uuid.uuid4().hex[:16]}.sock"
        return str(path), path
    if profile is NetworkQualificationProfile.TRANSFER_UNIX_DATAGRAM_ABSTRACT:
        return f"ambit-nqt-{uuid.uuid4().hex[:16]}", None
    if profile is NetworkQualificationProfile.TRANSFER_UNIX_DATAGRAM_UNNAMED:
        return "unnamed", None
    family = socket.AF_INET6 if profile in {
        NetworkQualificationProfile.BIND_IPV6_TCP_SUCCESS,
        NetworkQualificationProfile.LISTEN_ACCEPT_IPV6_TCP_SUCCESS,
        NetworkQualificationProfile.TRANSFER_IPV6_UDP,
    } else socket.AF_INET
    address = "::1" if family == socket.AF_INET6 else "127.0.0.1"
    socket_type = socket.SOCK_DGRAM if profile in {
        NetworkQualificationProfile.TRANSFER_IPV4_UDP,
        NetworkQualificationProfile.TRANSFER_IPV6_UDP,
    } else socket.SOCK_STREAM
    reservation = socket.socket(family, socket_type)
    try:
        reservation.bind((address, 0))
        return str(reservation.getsockname()[1]), None
    finally:
        reservation.close()


def _manifest(directory: Path) -> None:
    members = sorted(path for path in directory.iterdir() if path.name != "SHA256SUMS")
    if any(path.is_symlink() or not path.is_file() for path in members):
        raise NetworkBindQualificationLinuxV03Error("unsafe evidence member")
    payload = "".join(f"{_digest(path)}  {path.name}\n" for path in members).encode("ascii")
    descriptor = os.open(directory / "SHA256SUMS", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o400)
    try:
        if os.write(descriptor, payload) != len(payload):
            raise NetworkBindQualificationLinuxV03Error("cannot seal evidence manifest")
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def execute_network_bind_qualification_v03_cell(
    configuration: NetworkBindQualificationLinuxV03Configuration,
) -> Path:
    """Execute, independently validate, and seal one v0.3 bind cell."""

    configuration.validate()
    if os.geteuid() != 0:
        raise NetworkBindQualificationLinuxV03Error("executor requires root")
    inputs = (
        configuration.collector,
        configuration.bpf_object,
        configuration.workload,
        configuration.cgroup_probe,
        *((configuration.container_runtime, configuration.container_image)
          if configuration.container_runtime is not None
          and configuration.container_image is not None else ()),
    )
    if any(not path.is_absolute() or path.is_symlink() or not path.is_file() for path in inputs):
        raise NetworkBindQualificationLinuxV03Error("executable input is unsafe")
    if not configuration.cgroup_parent.is_absolute() or not configuration.cgroup_parent.is_dir():
        raise NetworkBindQualificationLinuxV03Error("cgroup parent is unsafe")
    if not configuration.output_directory.is_absolute() or configuration.output_directory.exists():
        raise NetworkBindQualificationLinuxV03Error("output directory is unsafe")
    configuration.output_directory.mkdir(mode=0o700)
    cgroup = configuration.cgroup_parent / f"ambit-netop-v03-{uuid.uuid4().hex}"
    workload_cgroup = cgroup
    raw = configuration.output_directory / "network.raw"
    terminal = configuration.output_directory / "collector-terminal.json"
    truth_path = configuration.output_directory / "workload.json"
    stream_path = configuration.output_directory / "network.jsonl"
    collector: subprocess.Popen[bytes] | None = None
    workload: subprocess.Popen[bytes] | None = None
    cleanup_path: Path | None = None
    started_at = datetime.now(timezone.utc)
    started_boot_ns = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
    try:
        cgroup.mkdir(mode=0o755)
        cgroup_id = _cgroup_id(configuration.cgroup_probe, cgroup)
        if configuration.profile in {
            NetworkQualificationProfile.DESCENDANT_SCOPE,
            NetworkQualificationProfile.APPTAINER_NETWORK_NAMESPACE,
        }:
            workload_cgroup = cgroup / "workload"
            workload_cgroup.mkdir(mode=0o755)
        elif configuration.profile is NetworkQualificationProfile.OUTSIDE_SCOPE:
            workload_cgroup = configuration.cgroup_parent / f"ambit-netop-outside-v03-{uuid.uuid4().hex}"
            workload_cgroup.mkdir(mode=0o755)
        workload_cgroup_id = _cgroup_id(configuration.cgroup_probe, workload_cgroup)
        capture_cgroup = cgroup
        capture_cgroup_id = cgroup_id
        capture_workload_cgroup = workload_cgroup
        capture_workload_cgroup_id = workload_cgroup_id
        verified_namespace_inode: int | None = None
        endpoint, cleanup_path = _endpoint(configuration.profile)
        ready_read, ready_write = os.pipe()
        release_read, release_write = os.pipe()
        if configuration.profile is not NetworkQualificationProfile.APPTAINER_NETWORK_NAMESPACE:
            collector_read, collector_write = os.pipe()
            collector = subprocess.Popen(
                collector_command(
                    configuration,
                    capture_cgroup_id,
                    raw,
                    terminal,
                    collector_write,
                    capture_workload_cgroup_id,
                ),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                pass_fds=(collector_write,),
            )
            collector_pid = collector.pid
            os.close(collector_write)
            _read_token(
                collector_read,
                configuration.readiness_timeout_seconds,
                "collector",
            )
        workload = subprocess.Popen(
            workload_command(
                configuration,
                (
                    cgroup
                    if configuration.profile
                    is NetworkQualificationProfile.APPTAINER_NETWORK_NAMESPACE
                    else workload_cgroup
                ),
                workload_cgroup_id,
                endpoint,
                ready_write,
                release_read,
                truth_path,
            ),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            pass_fds=(ready_write, release_read),
        )
        os.close(ready_write)
        os.close(release_read)
        if configuration.profile is NetworkQualificationProfile.APPTAINER_NETWORK_NAMESPACE:
            subject_pid = _read_namespace_ready(
                ready_read, configuration.readiness_timeout_seconds
            )
            (
                capture_cgroup,
                capture_cgroup_id,
                subject_start_ticks,
                verified_namespace_inode,
            ) = _verified_namespace_subject(
                subject_pid,
                configuration.workload,
                configuration.cgroup_parent,
                workload_cgroup,
                configuration.cgroup_probe,
            )
            capture_workload_cgroup = capture_cgroup
            capture_workload_cgroup_id = capture_cgroup_id
            subject = {
                "cgroup_id": capture_cgroup_id,
                "cgroup_path": str(capture_cgroup),
                "executable_sha256": _digest(configuration.workload),
                "network_namespace_inode": verified_namespace_inode,
                "pid": subject_pid,
                "process_start_ticks": subject_start_ticks,
                "schema_version": "ambit.network-contained-subject/v0.1",
            }
            (configuration.output_directory / "contained-subject.json").write_text(
                json.dumps(subject, sort_keys=True, separators=(",", ":")) + "\n",
                encoding="utf-8",
            )
            collector_read, collector_write = os.pipe()
            collector = subprocess.Popen(
                collector_command(
                    configuration,
                    capture_cgroup_id,
                    raw,
                    terminal,
                    collector_write,
                    capture_workload_cgroup_id,
                ),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                pass_fds=(collector_write,),
            )
            collector_pid = collector.pid
            os.close(collector_write)
            _read_token(
                collector_read,
                configuration.readiness_timeout_seconds,
                "collector",
            )
            release = f"R {capture_cgroup_id}\n".encode("ascii")
        else:
            _read_token(
                ready_read, configuration.readiness_timeout_seconds, "workload"
            )
            release = b"R"
        if os.write(release_write, release) != len(release):
            raise NetworkBindQualificationLinuxV03Error("cannot release workload")
        os.close(release_write)
        if configuration.profile is NetworkQualificationProfile.INTERRUPTED_INFLIGHT:
            workload_netns = Path(f"/proc/{workload.pid}/ns/net").stat().st_ino
            syscall_snapshot = _wait_for_connect_syscall(
                workload.pid, configuration.readiness_timeout_seconds
            )
            (configuration.output_directory / "inflight-syscall.txt").write_text(
                syscall_snapshot + "\n", encoding="ascii"
            )
            _stop(collector, configuration.stop_timeout_seconds, (1,))
            collector = None
            workload.kill()
            workload.wait()
            observed_truth = None
        else:
            if workload.wait(timeout=configuration.readiness_timeout_seconds) != 0:
                detail = (
                    workload.stderr.read().decode("utf-8", "replace")
                    if workload.stderr
                    else ""
                )
                raise NetworkBindQualificationLinuxV03Error(
                    f"workload failed: {detail.strip()}"
                )
            observed_truth = read_network_qualification_workload(truth_path)
            workload_netns = observed_truth.socket_truth[0].network_namespace_inode
            expected_collector_codes = (
                (1,)
                if configuration.profile is NetworkQualificationProfile.LOSS_SENTINEL
                else (0,)
            )
            _stop(
                collector,
                configuration.stop_timeout_seconds,
                expected_collector_codes,
            )
        collector = None
        cell = qualification_cell(configuration.profile)
        context = NetworkSensorContext(
            sensor_instance_id=f"network-sensor:{uuid.uuid4()}",
            cluster_name=configuration.cluster_name,
            node_name=socket.gethostname(),
            collector_pid=collector_pid,
            collector_euid=0,
            boot_id=Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
            sensor_name="ambit-network-socket-qualification",
            sensor_version="0.3",
            sensor_binary_sha256=_digest(configuration.collector),
            kernel_release=os.uname().release,
            btf_sha256=_digest(Path("/sys/kernel/btf/vmlinux")),
            capture_contract="ambit.network-capture/v0.2",
            scope_type=NetworkSensorScopeType.CGROUP_V2,
            scope_match=cell.scope_match,
            ring_buffer_capacity_bytes=cell.ring_capacity_bytes,
            drain_interval_microseconds=cell.drain_interval_microseconds,
            maximum_name_bytes=253,
            maximum_unix_address_bytes=108,
            target_cgroup_id=capture_cgroup_id,
            target_cgroup_path=str(capture_cgroup),
            started_at_utc=started_at,
            started_boot_ns=started_boot_ns,
        )
        records = build_network_socket_operation_v03_stream_from_files(context, raw, terminal)
        write_network_sensor_stream(stream_path, records)
        if (
            verified_namespace_inode is not None
            and workload_netns != verified_namespace_inode
        ):
            raise NetworkBindQualificationLinuxV03Error(
                "contained worker network namespace changed after rendezvous"
            )
        host_netns = os.stat("/proc/self/ns/net").st_ino
        topology = NetworkQualificationTopologyEvidence(
            cell_id=cell.cell_id,
            profile=cell.profile,
            target_cgroup_id=capture_cgroup_id,
            target_cgroup_path=str(capture_cgroup),
            workload_cgroup_id=capture_workload_cgroup_id,
            workload_cgroup_path=str(capture_workload_cgroup),
            host_network_namespace_inode=host_netns,
            workload_network_namespace_inode=workload_netns,
        )
        result = validate_network_qualification_cell(cell, records, observed_truth, topology)
        write_network_qualification_cell(configuration.output_directory / "cell.json", cell)
        write_network_qualification_topology(configuration.output_directory / "topology.json", topology)
        write_network_qualification_result(configuration.output_directory / "qualification-result.json", result)
        provenance = {
            "bpf_object_sha256": _digest(configuration.bpf_object),
            "cgroup_probe_sha256": _digest(configuration.cgroup_probe),
            "collector_sha256": _digest(configuration.collector),
            "profile": configuration.profile.value,
            "schema_version": (
                "ambit.network-namespace-qualification-provenance/v0.3"
                if configuration.profile is NetworkQualificationProfile.APPTAINER_NETWORK_NAMESPACE
                else "ambit.network-scope-qualification-provenance/v0.3"
                if configuration.profile in {
                    NetworkQualificationProfile.DESCENDANT_SCOPE,
                    NetworkQualificationProfile.OUTSIDE_SCOPE,
                }
                else "ambit.network-connect-stress-qualification-provenance/v0.3"
                if configuration.profile in {
                    NetworkQualificationProfile.CONCURRENT_SOCKETS,
                    NetworkQualificationProfile.RAPID_SOCKET_CHURN,
                    NetworkQualificationProfile.FD_REUSE,
                }
                else "ambit.network-fault-qualification-provenance/v0.3"
                if configuration.profile in {
                    NetworkQualificationProfile.LOSS_SENTINEL,
                    NetworkQualificationProfile.INTERRUPTED_INFLIGHT,
                }
                else "ambit.network-shutdown-qualification-provenance/v0.3"
                if configuration.profile is NetworkQualificationProfile.SHUTDOWN_IPV4_TCP
                else "ambit.network-transfer-qualification-provenance/v0.3"
                if configuration.profile in {
                    NetworkQualificationProfile.TRANSFER_IPV4_UDP,
                    NetworkQualificationProfile.TRANSFER_IPV6_UDP,
                    NetworkQualificationProfile.TRANSFER_UNIX_DATAGRAM_PATHNAME,
                    NetworkQualificationProfile.TRANSFER_UNIX_DATAGRAM_ABSTRACT,
                    NetworkQualificationProfile.TRANSFER_UNIX_DATAGRAM_UNNAMED,
                }
                else "ambit.network-bind-qualification-provenance/v0.3"
            ),
            "workload_sha256": _digest(configuration.workload),
        }
        if configuration.container_runtime is not None and configuration.container_image is not None:
            provenance.update(
                {
                    "container_runtime_sha256": _digest(configuration.container_runtime),
                    "container_image_sha256": _digest(configuration.container_image),
                }
            )
        (configuration.output_directory / "provenance.json").write_text(
            json.dumps(provenance, sort_keys=True, separators=(",", ":")) + "\n",
            encoding="utf-8",
        )
        if result.disposition is not NetworkQualificationDisposition.PASS:
            raise NetworkBindQualificationLinuxV03Error(
                "independent qualification rejected the cell: " + ",".join(result.failures)
            )
        _manifest(configuration.output_directory)
        return stream_path
    finally:
        if workload is not None and workload.poll() is None:
            workload.kill()
            workload.wait()
        if collector is not None:
            try:
                _stop(collector, configuration.stop_timeout_seconds)
            except NetworkBindQualificationLinuxV03Error:
                pass
        if cleanup_path is not None:
            try:
                cleanup_path.unlink()
            except FileNotFoundError:
                pass
        try:
            if workload_cgroup != cgroup:
                workload_cgroup.rmdir()
            cgroup.rmdir()
        except OSError:
            pass


NetworkSocketQualificationLinuxV03Configuration = (
    NetworkBindQualificationLinuxV03Configuration
)
NetworkSocketQualificationLinuxV03Error = NetworkBindQualificationLinuxV03Error
execute_network_socket_qualification_v03_cell = (
    execute_network_bind_qualification_v03_cell
)
