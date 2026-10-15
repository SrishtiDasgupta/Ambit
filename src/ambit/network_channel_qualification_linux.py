"""One deterministic Linux cell for the complete production network channel."""

from __future__ import annotations

import hashlib
import json
import os
import select
import socket
import stat
import subprocess
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .network_channel_capture_run import materialize_network_channel_capture
from .network_channel_qualification import (
    NetworkChannelQualificationDisposition,
    decode_network_channel_qualification_workload,
    encode_network_channel_qualification_result,
    validate_network_channel_qualification,
)
from .network_channel_runtime import (
    NetworkChannelDnsSubject,
    NetworkChannelRuntimeConfiguration,
    NetworkChannelRuntimeSession,
    activate_network_channel_runtime,
)
from .network_channel_runtime_linux import (
    NetworkChannelLinuxSystem,
    NetworkChannelLinuxSystemConfiguration,
)
from .schemas.network_sensor_records import (
    NetworkSensorContext,
    NetworkSensorScopeMatch,
    NetworkSensorScopeType,
)
from .storage.jsonl_network_sensor_records import read_network_sensor_stream


NETWORK_CHANNEL_QUALIFICATION_PROVENANCE_SCHEMA_V01 = (
    "ambit.network-channel-qualification-provenance/v0.1"
)
NETWORK_CHANNEL_QUALIFICATION_MANIFEST_SCHEMA_V01 = (
    "ambit.network-channel-qualification-manifest/v0.1"
)
NETWORK_CHANNEL_QUALIFICATION_FAILURE_SCHEMA_V01 = (
    "ambit.network-channel-qualification-failure/v0.1"
)
NETWORK_CHANNEL_QUALIFICATION_DNS_QUERY_V01 = (
    b"\xa1\x51\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00"
    b"\x0aproduction\x05ambit\x04test\x00\x00\x01\x00\x01"
)
_QUERY = NETWORK_CHANNEL_QUALIFICATION_DNS_QUERY_V01
_ANSWER = b"\xc0\x0c\x00\x01\x00\x01\x00\x00\x00\x3c\x00\x04\x7f\x00\x00\x01"


class NetworkChannelQualificationLinuxError(RuntimeError):
    """Raised when the combined real-Linux qualification fails closed."""


@dataclass(frozen=True)
class NetworkChannelQualificationLinuxConfiguration:
    run_id: str
    output_directory: Path
    cluster_name: str
    cgroup_parent: Path
    cgroup_probe: Path
    socket_lifecycle_transfer_collector: Path
    socket_lifecycle_transfer_bpf: Path
    socket_connect_shutdown_collector: Path
    socket_connect_shutdown_bpf: Path
    dns_collector: Path
    dns_bpf: Path
    workload: Path
    runtime_identity: Path
    build_provenance: Path
    runtime_source_manifest: Path
    readiness_timeout_seconds: int = 10
    workload_timeout_seconds: int = 10
    stop_timeout_seconds: int = 10

    def validate(self) -> None:
        if not self.run_id or self.run_id != self.run_id.strip() or "\x00" in self.run_id:
            raise NetworkChannelQualificationLinuxError("run ID is invalid")
        if not self.cluster_name or not self.cluster_name.isascii():
            raise NetworkChannelQualificationLinuxError("cluster name is invalid")
        for field_name in (
            "output_directory",
            "cgroup_parent",
            "cgroup_probe",
            "socket_lifecycle_transfer_collector",
            "socket_lifecycle_transfer_bpf",
            "socket_connect_shutdown_collector",
            "socket_connect_shutdown_bpf",
            "dns_collector",
            "dns_bpf",
            "workload",
            "runtime_identity",
            "build_provenance",
            "runtime_source_manifest",
        ):
            path = getattr(self, field_name)
            if not isinstance(path, Path) or not path.is_absolute():
                raise NetworkChannelQualificationLinuxError(
                    f"{field_name} must be absolute"
                )
        try:
            output_parent = self.output_directory.parent.lstat()
            cgroup_parent = self.cgroup_parent.lstat()
        except OSError as exc:
            raise NetworkChannelQualificationLinuxError(
                "qualification parent directory is unavailable"
            ) from exc
        if (
            stat.S_ISLNK(output_parent.st_mode)
            or not stat.S_ISDIR(output_parent.st_mode)
            or stat.S_ISLNK(cgroup_parent.st_mode)
            or not stat.S_ISDIR(cgroup_parent.st_mode)
        ):
            raise NetworkChannelQualificationLinuxError(
                "qualification parent directory is unsafe"
            )
        for field_name in (
            "cgroup_probe",
            "socket_lifecycle_transfer_collector",
            "socket_connect_shutdown_collector",
            "dns_collector",
            "workload",
            "runtime_identity",
            "build_provenance",
            "runtime_source_manifest",
            "socket_lifecycle_transfer_bpf",
            "socket_connect_shutdown_bpf",
            "dns_bpf",
        ):
            path = getattr(self, field_name)
            try:
                metadata = path.lstat()
            except OSError as exc:
                raise NetworkChannelQualificationLinuxError(
                    f"{field_name} is unavailable"
                ) from exc
            if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode):
                raise NetworkChannelQualificationLinuxError(
                    f"{field_name} is unsafe"
                )
        for field_name in (
            "cgroup_probe",
            "socket_lifecycle_transfer_collector",
            "socket_connect_shutdown_collector",
            "dns_collector",
            "workload",
            "runtime_identity",
        ):
            if not os.access(getattr(self, field_name), os.X_OK):
                raise NetworkChannelQualificationLinuxError(
                    f"{field_name} is not executable"
                )
        for field_name in (
            "readiness_timeout_seconds",
            "workload_timeout_seconds",
            "stop_timeout_seconds",
        ):
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise NetworkChannelQualificationLinuxError(
                    f"{field_name} is invalid"
                )


@dataclass(frozen=True)
class NetworkChannelQualificationLinuxResult:
    output_directory: Path
    run_id: str
    event_count: int
    manifest_sha256: str


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def _read_regular(path: Path) -> bytes:
    try:
        before = path.lstat()
        if stat.S_ISLNK(before.st_mode) or not stat.S_ISREG(before.st_mode):
            raise OSError("unsafe file")
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        try:
            payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
            after = os.fstat(descriptor)
        finally:
            os.close(descriptor)
    except OSError as exc:
        raise NetworkChannelQualificationLinuxError(
            "qualification input cannot be hashed"
        ) from exc
    if (before.st_dev, before.st_ino, before.st_size) != (
        after.st_dev,
        after.st_ino,
        after.st_size,
    ):
        raise NetworkChannelQualificationLinuxError(
            "qualification input changed while reading"
        )
    if len(payload) != before.st_size:
        raise NetworkChannelQualificationLinuxError(
            "qualification input size changed while reading"
        )
    return payload


def _digest(path: Path) -> str:
    return hashlib.sha256(_read_regular(path)).hexdigest()


def _publish(path: Path, payload: bytes, mode: int = 0o400) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_CLOEXEC", 0)
        | getattr(os, "O_NOFOLLOW", 0),
        mode,
    )
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def _read_token(descriptor: int, timeout: int) -> None:
    try:
        ready, _, _ = select.select((descriptor,), (), (), timeout)
        if not ready or os.read(descriptor, 2) != b"1":
            raise NetworkChannelQualificationLinuxError(
                "workload readiness token is invalid"
            )
    finally:
        os.close(descriptor)


def _start_ticks(pid: int) -> int:
    try:
        payload = Path(f"/proc/{pid}/stat").read_text(encoding="ascii")
        return int(payload[payload.rindex(") ") + 2 :].split()[19])
    except (OSError, ValueError, IndexError) as exc:
        raise NetworkChannelQualificationLinuxError(
            "workload process identity is unavailable"
        ) from exc


def _subject(process: subprocess.Popen[bytes], cgroup: Path, port: int) -> NetworkChannelDnsSubject:
    before = _start_ticks(process.pid)
    try:
        status = {}
        for line in Path(f"/proc/{process.pid}/status").read_text(
            encoding="ascii"
        ).splitlines():
            if ":" in line:
                key, value = line.split(":", 1)
                status[key] = value.strip()
        members = tuple(
            int(item)
            for item in (cgroup / "cgroup.procs").read_text(encoding="ascii").split()
        )
        uids = tuple(int(item) for item in status["Uid"].split())
        gids = tuple(int(item) for item in status["Gid"].split())
        tgid = int(status["Tgid"])
        comm = Path(f"/proc/{process.pid}/comm").read_text(
            encoding="ascii"
        ).removesuffix("\n")
        namespace = Path(f"/proc/{process.pid}/ns/net").stat().st_ino
    except (KeyError, OSError, ValueError) as exc:
        raise NetworkChannelQualificationLinuxError(
            "workload subject cannot be established"
        ) from exc
    if (
        members != (process.pid,)
        or tgid != process.pid
        or len(uids) != 4
        or len(set(uids)) != 1
        or len(gids) != 4
        or len(set(gids)) != 1
        or not comm
        or not comm.isascii()
        or len(comm) > 16
        or _start_ticks(process.pid) != before
    ):
        raise NetworkChannelQualificationLinuxError(
            "workload subject identity is ambiguous"
        )
    return NetworkChannelDnsSubject(
        process.pid,
        tgid,
        uids[0],
        gids[0],
        comm,
        namespace,
        port,
        before,
    )


def dns_response(query: bytes) -> bytes:
    """Return the one response admitted by the combined qualification cell."""

    if query != _QUERY:
        raise NetworkChannelQualificationLinuxError("DNS query is unexpected")
    return query[:2] + b"\x81\x80\x00\x01\x00\x01\x00\x00\x00\x00" + query[12:] + _ANSWER


def _recursive_bindings(root: Path, excluded: set[str]) -> list[dict[str, object]]:
    result = []
    for path in sorted(root.rglob("*"), key=lambda item: str(item.relative_to(root))):
        relative = str(path.relative_to(root))
        if relative in excluded:
            continue
        metadata = path.lstat()
        if stat.S_ISLNK(metadata.st_mode):
            raise NetworkChannelQualificationLinuxError(
                "qualification evidence contains an unsafe entry"
            )
        if stat.S_ISDIR(metadata.st_mode):
            continue
        if not stat.S_ISREG(metadata.st_mode):
            raise NetworkChannelQualificationLinuxError(
                "qualification evidence contains an unsafe entry"
            )
        result.append(
            {
                "name": relative,
                "sha256": _digest(path),
                "size_bytes": path.stat().st_size,
            }
        )
    return result


def _qualification_provenance(
    *,
    run_id: str,
    cgroup_id: int,
    cgroup_path: str,
    dns_port: int,
    tcp_port: int,
    runtime_manifest_sha256: str,
    channel_manifest_sha256: str,
    workload_payload: bytes,
    build_provenance: bytes,
    runtime_source_manifest: bytes,
    runtime_identity_sha256: str,
    cgroup_probe_sha256: str,
) -> bytes:
    return _canonical(
        {
            "schema_version": NETWORK_CHANNEL_QUALIFICATION_PROVENANCE_SCHEMA_V01,
            "run_id": run_id,
            "cgroup_id": cgroup_id,
            "cgroup_path": cgroup_path,
            "dns_port": dns_port,
            "tcp_port": tcp_port,
            "runtime_manifest_sha256": runtime_manifest_sha256,
            "channel_manifest_sha256": channel_manifest_sha256,
            "workload_sha256": hashlib.sha256(workload_payload).hexdigest(),
            "build_provenance_sha256": hashlib.sha256(build_provenance).hexdigest(),
            "runtime_source_manifest_sha256": hashlib.sha256(
                runtime_source_manifest
            ).hexdigest(),
            "runtime_identity_sha256": runtime_identity_sha256,
            "cgroup_probe_sha256": cgroup_probe_sha256,
        }
    )


def execute_network_channel_qualification(
    configuration: NetworkChannelQualificationLinuxConfiguration,
) -> NetworkChannelQualificationLinuxResult:
    """Run and seal one complete clean production-network qualification cell."""

    configuration.validate()
    if configuration.output_directory.exists() or configuration.output_directory.is_symlink():
        raise FileExistsError(configuration.output_directory)
    partial = configuration.output_directory.parent / (
        f"{configuration.output_directory.name}.partial"
    )
    if partial.exists() or partial.is_symlink():
        raise FileExistsError(partial)
    partial.mkdir(mode=0o700)
    cgroup = configuration.cgroup_parent / f"ambit-network-channel-{uuid.uuid4().hex}"
    native = partial / "native-capture"
    channel = partial / "channel-package"
    truth_path = partial / "workload.json"
    stderr_path = partial / "workload.stderr"
    session: NetworkChannelRuntimeSession | None = None
    workload: subprocess.Popen[bytes] | None = None
    udp: socket.socket | None = None
    tcp: socket.socket | None = None
    accepted: socket.socket | None = None
    release_write = -1
    system = NetworkChannelLinuxSystem(
        NetworkChannelLinuxSystemConfiguration(configuration.cgroup_probe)
    )
    try:
        cgroup.mkdir(mode=0o755)
        cgroup_id = system.cgroup_id(cgroup)
        udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        tcp = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        udp.bind(("127.0.0.1", 0))
        tcp.bind(("127.0.0.1", 0))
        tcp.listen(1)
        udp.settimeout(configuration.workload_timeout_seconds)
        tcp.settimeout(configuration.workload_timeout_seconds)
        dns_port = int(udp.getsockname()[1])
        tcp_port = int(tcp.getsockname()[1])
        ready_read, ready_write = os.pipe()
        release_read, release_write = os.pipe()
        stderr = stderr_path.open("xb", buffering=0)
        try:
            workload = subprocess.Popen(
                (
                    "/bin/sh",
                    "-c",
                    'printf "%s\\n" "$$" > "$1"; shift; exec "$@"',
                    "sh",
                    str(cgroup / "cgroup.procs"),
                    str(configuration.workload),
                    str(cgroup_id),
                    str(dns_port),
                    str(tcp_port),
                    str(ready_write),
                    str(release_read),
                    str(truth_path),
                ),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=stderr,
                pass_fds=(ready_write, release_read),
            )
        finally:
            stderr.close()
            os.close(ready_write)
            os.close(release_read)
        _read_token(ready_read, configuration.readiness_timeout_seconds)
        subject = _subject(workload, cgroup, dns_port)
        context = NetworkSensorContext(
            f"network-sensor:{uuid.uuid4()}",
            configuration.cluster_name,
            socket.gethostname(),
            os.getpid(),
            os.geteuid(),
            Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
            "ambit-network-channel",
            "0.1",
            _digest(configuration.runtime_identity),
            os.uname().release,
            _digest(Path("/sys/kernel/btf/vmlinux")),
            "ambit.network-capture/v0.2",
            NetworkSensorScopeType.CGROUP_V2,
            NetworkSensorScopeMatch.EXACT,
            262_144,
            1_000,
            253,
            108,
            cgroup_id,
            str(cgroup),
            datetime.now(timezone.utc),
            time.clock_gettime_ns(time.CLOCK_BOOTTIME),
        )
        session = activate_network_channel_runtime(
            NetworkChannelRuntimeConfiguration(
                configuration.run_id,
                native,
                context,
                cgroup,
                configuration.socket_lifecycle_transfer_collector,
                configuration.socket_lifecycle_transfer_bpf,
                configuration.socket_connect_shutdown_collector,
                configuration.socket_connect_shutdown_bpf,
                configuration.dns_collector,
                configuration.dns_bpf,
                subject,
                configuration.readiness_timeout_seconds,
                configuration.stop_timeout_seconds,
                cgroup_id,
            ),
            system=system,
        )
        if os.write(release_write, b"R") != 1:
            raise NetworkChannelQualificationLinuxError("cannot release workload")
        os.close(release_write)
        release_write = -1
        query, peer = udp.recvfrom(512)
        udp.sendto(dns_response(query), peer)
        accepted, _ = tcp.accept()
        if workload.wait(timeout=configuration.workload_timeout_seconds) != 0:
            raise NetworkChannelQualificationLinuxError("workload failed")
        runtime_result = session.stop()
        session = None
        finalization = materialize_network_channel_capture(native, channel)
        workload_payload = truth_path.read_bytes()
        truth = decode_network_channel_qualification_workload(workload_payload)
        result = validate_network_channel_qualification(
            read_network_sensor_stream(channel / "network.jsonl"), truth, subject
        )
        _publish(partial / "qualification-result.json", encode_network_channel_qualification_result(result))
        build_provenance = _read_regular(configuration.build_provenance)
        runtime_source_manifest = _read_regular(configuration.runtime_source_manifest)
        _publish(partial / "build-provenance.txt", build_provenance)
        _publish(partial / "runtime-source-SHA256SUMS", runtime_source_manifest)
        provenance = _qualification_provenance(
            run_id=configuration.run_id,
            cgroup_id=cgroup_id,
            cgroup_path=str(cgroup),
            dns_port=dns_port,
            tcp_port=tcp_port,
            runtime_manifest_sha256=runtime_result.manifest_sha256,
            channel_manifest_sha256=finalization.manifest_sha256,
            workload_payload=workload_payload,
            build_provenance=build_provenance,
            runtime_source_manifest=runtime_source_manifest,
            runtime_identity_sha256=_digest(configuration.runtime_identity),
            cgroup_probe_sha256=_digest(configuration.cgroup_probe),
        )
        _publish(partial / "provenance.json", provenance)
        if result.disposition is not NetworkChannelQualificationDisposition.PASS:
            raise NetworkChannelQualificationLinuxError(
                "independent combined qualification failed"
            )
        manifest = _canonical(
            {
                "schema_version": NETWORK_CHANNEL_QUALIFICATION_MANIFEST_SCHEMA_V01,
                "run_id": configuration.run_id,
                "files": _recursive_bindings(partial, {"manifest.json"}),
            }
        )
        _publish(partial / "manifest.json", manifest)
        os.rename(partial, configuration.output_directory)
        return NetworkChannelQualificationLinuxResult(
            configuration.output_directory,
            configuration.run_id,
            result.observed_events,
            hashlib.sha256(manifest).hexdigest(),
        )
    except BaseException as exc:
        if isinstance(exc, subprocess.TimeoutExpired):
            failure = NetworkChannelQualificationLinuxError("workload timed out")
            failure.__cause__ = exc
        else:
            failure = exc
        try:
            if partial.is_dir() and not partial.is_symlink():
                failure_path = partial / "qualification-failure.json"
                if not failure_path.exists():
                    _publish(
                        failure_path,
                        _canonical(
                            {
                                "schema_version": NETWORK_CHANNEL_QUALIFICATION_FAILURE_SCHEMA_V01,
                                "run_id": configuration.run_id,
                                "failure_type": type(failure).__name__,
                                "failure": str(failure)[:4096],
                            }
                        ),
                    )
        except OSError:
            pass
        raise failure
    finally:
        if release_write >= 0:
            os.close(release_write)
        if session is not None:
            try:
                session.abort("qualification-executor-failed")
            except Exception:
                pass
        if workload is not None and workload.poll() is None:
            workload.kill()
            workload.wait()
        for descriptor in (accepted, tcp, udp):
            if descriptor is not None:
                descriptor.close()
        try:
            cgroup.rmdir()
        except OSError:
            pass
