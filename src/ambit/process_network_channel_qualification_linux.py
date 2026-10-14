"""Real-Linux qualification for admitted process and network channels together."""

from __future__ import annotations

import hashlib
import json
import os
import socket
import stat
import subprocess
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .network_channel_bundle_adapter import load_qualified_network_channel
from .network_channel_capture_run import materialize_network_channel_capture
from .network_channel_qualification import (
    decode_network_channel_qualification_workload,
)
from .network_channel_qualification_linux import (
    _digest,
    _publish,
    _read_regular,
    _read_token,
    _recursive_bindings,
    _subject,
    dns_response,
)
from .network_channel_runtime import (
    NetworkChannelRuntimeConfiguration,
    NetworkChannelRuntimeSession,
    activate_network_channel_runtime,
)
from .network_channel_runtime_linux import (
    NetworkChannelLinuxSystem,
    NetworkChannelLinuxSystemConfiguration,
)
from .process_channel_bundle_adapter import load_qualified_process_channel
from .process_channel_capture_run import materialize_process_channel_capture
from .process_channel_runtime import (
    PROCESS_CHANNEL_DRAIN_INTERVAL_MICROSECONDS_V01,
    PROCESS_CHANNEL_RING_CAPACITY_BYTES_V01,
    ProcessChannelRuntimeConfiguration,
    ProcessChannelRuntimeSession,
    activate_process_channel_runtime,
)
from .process_channel_runtime_linux import (
    ProcessChannelLinuxSystem,
    ProcessChannelLinuxSystemConfiguration,
)
from .process_network_channel_qualification import (
    ProcessNetworkChannelQualificationDisposition,
    encode_process_network_channel_qualification_result,
    validate_process_network_channel_qualification,
)
from .schemas.network_sensor_records import (
    NetworkSensorContext,
    NetworkSensorScopeMatch,
    NetworkSensorScopeType,
)
from .storage.json_sensor_bundle import decode_sensor_channel_outcome
from .storage.jsonl_network_sensor_records import read_network_sensor_stream
from .storage.jsonl_process_sensor_records import read_process_sensor_stream


PROCESS_NETWORK_CHANNEL_QUALIFICATION_PROVENANCE_SCHEMA_V01 = (
    "ambit.process-network-channel-qualification-provenance/v0.1"
)
PROCESS_NETWORK_CHANNEL_QUALIFICATION_MANIFEST_SCHEMA_V01 = (
    "ambit.process-network-channel-qualification-manifest/v0.1"
)
PROCESS_NETWORK_CHANNEL_QUALIFICATION_FAILURE_SCHEMA_V01 = (
    "ambit.process-network-channel-qualification-failure/v0.1"
)
PROCESS_NETWORK_CHANNEL_ADMISSION_SCHEMA_V01 = (
    "ambit.process-network-channel-admission/v0.1"
)


class ProcessNetworkChannelQualificationLinuxError(RuntimeError):
    """Raised when joint production qualification cannot complete safely."""


@dataclass(frozen=True)
class ProcessNetworkChannelQualificationLinuxConfiguration:
    run_id: str
    output_directory: Path
    cluster_name: str
    cgroup_parent: Path
    cgroup_probe: Path
    repository_root: Path
    process_binding_root: Path
    network_binding_root: Path
    process_collector: Path
    process_bpf: Path
    network_lifecycle_collector: Path
    network_lifecycle_bpf: Path
    network_connect_collector: Path
    network_connect_bpf: Path
    network_dns_collector: Path
    network_dns_bpf: Path
    workload: Path
    runtime_identity: Path
    readiness_timeout_seconds: int = 10
    workload_timeout_seconds: int = 10
    stop_timeout_seconds: int = 10

    def validate(self) -> None:
        if (
            not isinstance(self.run_id, str)
            or not self.run_id
            or self.run_id != self.run_id.strip()
            or len(self.run_id) > 128
            or any(character not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789._-" for character in self.run_id)
        ):
            raise ProcessNetworkChannelQualificationLinuxError("run ID is invalid")
        if (
            not isinstance(self.cluster_name, str)
            or not self.cluster_name
            or not self.cluster_name.isascii()
            or "\x00" in self.cluster_name
        ):
            raise ProcessNetworkChannelQualificationLinuxError(
                "cluster name is invalid"
            )
        directories = {
            "cgroup_parent",
            "repository_root",
            "process_binding_root",
            "network_binding_root",
        }
        for field_name in (
            "output_directory",
            "cgroup_parent",
            "cgroup_probe",
            "repository_root",
            "process_binding_root",
            "network_binding_root",
            "process_collector",
            "process_bpf",
            "network_lifecycle_collector",
            "network_lifecycle_bpf",
            "network_connect_collector",
            "network_connect_bpf",
            "network_dns_collector",
            "network_dns_bpf",
            "workload",
            "runtime_identity",
        ):
            path = getattr(self, field_name)
            if (
                not isinstance(path, Path)
                or not path.is_absolute()
                or path == Path("/")
                or ".." in path.parts
            ):
                raise ProcessNetworkChannelQualificationLinuxError(
                    f"{field_name} must be a safe absolute path"
                )
            if field_name == "output_directory":
                continue
            try:
                metadata = path.lstat()
            except OSError as exc:
                raise ProcessNetworkChannelQualificationLinuxError(
                    f"{field_name} is unavailable"
                ) from exc
            expected = (
                stat.S_ISDIR(metadata.st_mode)
                if field_name in directories
                else stat.S_ISREG(metadata.st_mode)
            )
            if stat.S_ISLNK(metadata.st_mode) or not expected:
                raise ProcessNetworkChannelQualificationLinuxError(
                    f"{field_name} is unsafe"
                )
        try:
            parent = self.output_directory.parent.lstat()
        except OSError as exc:
            raise ProcessNetworkChannelQualificationLinuxError(
                "output parent is unavailable"
            ) from exc
        if stat.S_ISLNK(parent.st_mode) or not stat.S_ISDIR(parent.st_mode):
            raise ProcessNetworkChannelQualificationLinuxError(
                "output parent is unsafe"
            )
        for field_name in (
            "readiness_timeout_seconds",
            "workload_timeout_seconds",
            "stop_timeout_seconds",
        ):
            value = getattr(self, field_name)
            if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 3600:
                raise ProcessNetworkChannelQualificationLinuxError(
                    f"{field_name} is invalid"
                )


@dataclass(frozen=True)
class ProcessNetworkChannelQualificationLinuxResult:
    output_directory: Path
    run_id: str
    process_events: int
    network_events: int
    manifest_sha256: str


_PROCESS_PATHS = {
    "collector": "process_collector",
    "bpf-object": "process_bpf",
    "capture-materializer": "src/ambit/process_channel_capture_run.py",
    "runtime-coordinator": "src/ambit/process_channel_runtime.py",
    "runtime-linux": "src/ambit/process_channel_runtime_linux.py",
    "record-schema": "src/ambit/schemas/process_sensor_records.py",
    "jsonl-codec": "src/ambit/storage/jsonl_process_sensor_records.py",
    "outcome-codec": "src/ambit/storage/json_sensor_bundle.py",
}
_NETWORK_PATHS = {
    "lifecycle-collector": "network_lifecycle_collector",
    "lifecycle-bpf": "network_lifecycle_bpf",
    "connect-collector": "network_connect_collector",
    "connect-bpf": "network_connect_bpf",
    "dns-collector": "network_dns_collector",
    "dns-bpf": "network_dns_bpf",
    "capture-finalizer": "src/ambit/network_channel_capture.py",
    "capture-materializer": "src/ambit/network_channel_capture_run.py",
    "runtime-coordinator": "src/ambit/network_channel_runtime.py",
    "runtime-linux": "src/ambit/network_channel_runtime_linux.py",
    "socket-decoder": "src/ambit/network_socket_operation_v03.py",
    "dns-decoder": "src/ambit/network_dns_calibration_capture.py",
    "dns-projector": "src/ambit/network_dns_packet_projection.py",
    "record-schema": "src/ambit/schemas/network_sensor_records.py",
    "jsonl-codec": "src/ambit/storage/jsonl_network_sensor_records.py",
    "outcome-codec": "src/ambit/storage/json_sensor_bundle.py",
}


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode()


def _manifest_components(path: Path) -> dict[str, str]:
    try:
        payload = _read_regular(path)
        value = json.loads(payload)
        components = value["components"]
        result = {item["role"]: item["sha256"] for item in components}
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ProcessNetworkChannelQualificationLinuxError(
            "admitted implementation manifest is invalid"
        ) from exc
    if len(result) != len(components):
        raise ProcessNetworkChannelQualificationLinuxError(
            "admitted implementation manifest has duplicate roles"
        )
    return result


def _configured_path(
    configuration: ProcessNetworkChannelQualificationLinuxConfiguration,
    value: str,
) -> Path:
    if value.startswith("src/"):
        return configuration.repository_root / value
    return getattr(configuration, value)


def verify_process_network_channel_admission(
    configuration: ProcessNetworkChannelQualificationLinuxConfiguration,
) -> bytes:
    """Verify both binding packages and every executable producer component."""

    configuration.validate()
    process = load_qualified_process_channel(
        binding_root=configuration.process_binding_root
    )
    network = load_qualified_network_channel(
        binding_root=configuration.network_binding_root
    )
    checks = (
        (
            "process",
            configuration.process_binding_root / "process-channel-implementation.json",
            _PROCESS_PATHS,
        ),
        (
            "network",
            configuration.network_binding_root / "network-channel-implementation.json",
            _NETWORK_PATHS,
        ),
    )
    admitted: dict[str, list[dict[str, str]]] = {}
    for channel, manifest_path, mappings in checks:
        components = _manifest_components(manifest_path)
        if set(components) != set(mappings):
            raise ProcessNetworkChannelQualificationLinuxError(
                f"{channel} admitted component roles disagree"
            )
        rows = []
        for role in sorted(mappings):
            path = _configured_path(configuration, mappings[role])
            try:
                observed = _digest(path)
            except (OSError, RuntimeError) as exc:
                raise ProcessNetworkChannelQualificationLinuxError(
                    f"{channel} component {role} is unavailable"
                ) from exc
            if observed != components[role]:
                raise ProcessNetworkChannelQualificationLinuxError(
                    f"{channel} component {role} disagrees with admission"
                )
            rows.append({"role": role, "path": str(path), "sha256": observed})
        admitted[channel] = rows
    return _canonical(
        {
            "schema_version": PROCESS_NETWORK_CHANNEL_ADMISSION_SCHEMA_V01,
            "process_qualification_run_id": process.qualification_run_id,
            "network_qualification_run_id": network.qualification_run_id,
            "process_binding_manifest_sha256": _digest(
                configuration.process_binding_root / "SHA256SUMS"
            ),
            "network_binding_manifest_sha256": _digest(
                configuration.network_binding_root / "SHA256SUMS"
            ),
            "components": admitted,
        }
    )


def _provenance(
    configuration: ProcessNetworkChannelQualificationLinuxConfiguration,
    *,
    cgroup_id: int,
    cgroup_path: Path,
    workload_payload: bytes,
    admission_payload: bytes,
    process_runtime_manifest_sha256: str,
    network_runtime_manifest_sha256: str,
    process_channel_manifest_sha256: str,
    network_channel_manifest_sha256: str,
) -> bytes:
    return _canonical(
        {
            "schema_version": (
                PROCESS_NETWORK_CHANNEL_QUALIFICATION_PROVENANCE_SCHEMA_V01
            ),
            "run_id": configuration.run_id,
            "cgroup_id": cgroup_id,
            "cgroup_path": str(cgroup_path),
            "workload_sha256": hashlib.sha256(workload_payload).hexdigest(),
            "admission_sha256": hashlib.sha256(admission_payload).hexdigest(),
            "process_runtime_manifest_sha256": process_runtime_manifest_sha256,
            "network_runtime_manifest_sha256": network_runtime_manifest_sha256,
            "process_channel_manifest_sha256": process_channel_manifest_sha256,
            "network_channel_manifest_sha256": network_channel_manifest_sha256,
            "runtime_identity_sha256": _digest(configuration.runtime_identity),
            "cgroup_probe_sha256": _digest(configuration.cgroup_probe),
            "workload_binary_sha256": _digest(configuration.workload),
        }
    )


def execute_process_network_channel_qualification(
    configuration: ProcessNetworkChannelQualificationLinuxConfiguration,
) -> ProcessNetworkChannelQualificationLinuxResult:
    """Collect both admitted channels around one exact workload and seal evidence."""

    configuration.validate()
    if configuration.output_directory.exists() or configuration.output_directory.is_symlink():
        raise FileExistsError(configuration.output_directory)
    partial = configuration.output_directory.parent / f"{configuration.output_directory.name}.partial"
    if partial.exists() or partial.is_symlink():
        raise FileExistsError(partial)
    partial.mkdir(mode=0o700)
    cgroup = configuration.cgroup_parent / f"ambit-process-network-{uuid.uuid4().hex}"
    process_native = partial / "process-native"
    process_channel = partial / "process-channel"
    network_native = partial / "network-native"
    network_channel = partial / "network-channel"
    truth_path = partial / "workload.json"
    stderr_path = partial / "workload.stderr"
    process_session: ProcessChannelRuntimeSession | None = None
    network_session: NetworkChannelRuntimeSession | None = None
    workload: subprocess.Popen[bytes] | None = None
    udp: socket.socket | None = None
    tcp: socket.socket | None = None
    accepted: socket.socket | None = None
    release_write = -1
    network_system = NetworkChannelLinuxSystem(
        NetworkChannelLinuxSystemConfiguration(configuration.cgroup_probe)
    )
    process_system = ProcessChannelLinuxSystem(
        ProcessChannelLinuxSystemConfiguration(configuration.cgroup_probe)
    )
    try:
        admission_payload = verify_process_network_channel_admission(configuration)
        _publish(partial / "admission.json", admission_payload)
        cgroup.mkdir(mode=0o755)
        cgroup_id = network_system.cgroup_id(cgroup)
        process_session = activate_process_channel_runtime(
            ProcessChannelRuntimeConfiguration(
                run_id=configuration.run_id,
                output_directory=process_native,
                cluster_name=configuration.cluster_name,
                target_cgroup=cgroup,
                target_cgroup_id=cgroup_id,
                collector=configuration.process_collector,
                bpf_object=configuration.process_bpf,
                ring_capacity_bytes=PROCESS_CHANNEL_RING_CAPACITY_BYTES_V01,
                drain_interval_microseconds=(
                    PROCESS_CHANNEL_DRAIN_INTERVAL_MICROSECONDS_V01
                ),
                readiness_timeout_seconds=configuration.readiness_timeout_seconds,
                stop_timeout_seconds=configuration.stop_timeout_seconds,
            ),
            system=process_system,
        )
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
                shell=False,
                close_fds=True,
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
        network_session = activate_network_channel_runtime(
            NetworkChannelRuntimeConfiguration(
                configuration.run_id,
                network_native,
                context,
                cgroup,
                configuration.network_lifecycle_collector,
                configuration.network_lifecycle_bpf,
                configuration.network_connect_collector,
                configuration.network_connect_bpf,
                configuration.network_dns_collector,
                configuration.network_dns_bpf,
                subject,
                configuration.readiness_timeout_seconds,
                configuration.stop_timeout_seconds,
                cgroup_id,
            ),
            system=network_system,
        )
        if os.write(release_write, b"R") != 1:
            raise ProcessNetworkChannelQualificationLinuxError(
                "cannot release workload"
            )
        os.close(release_write)
        release_write = -1
        query, peer = udp.recvfrom(512)
        udp.sendto(dns_response(query), peer)
        accepted, _ = tcp.accept()
        if workload.wait(timeout=configuration.workload_timeout_seconds) != 0:
            raise ProcessNetworkChannelQualificationLinuxError("workload failed")
        network_runtime = network_session.stop()
        network_session = None
        process_runtime = process_session.stop()
        process_session = None
        network_final = materialize_network_channel_capture(
            network_native, network_channel
        )
        process_final = materialize_process_channel_capture(
            process_native, process_channel
        )
        workload_payload = _read_regular(truth_path)
        truth = decode_network_channel_qualification_workload(workload_payload)
        result = validate_process_network_channel_qualification(
            read_process_sensor_stream(process_channel / "process.jsonl"),
            read_network_sensor_stream(network_channel / "network.jsonl"),
            truth,
            subject,
            decode_sensor_channel_outcome(
                _read_regular(process_channel / "process-channel-outcome.json")
            ),
            decode_sensor_channel_outcome(
                _read_regular(network_channel / "network-channel-outcome.json")
            ),
        )
        _publish(
            partial / "qualification-result.json",
            encode_process_network_channel_qualification_result(result),
        )
        _publish(
            partial / "provenance.json",
            _provenance(
                configuration,
                cgroup_id=cgroup_id,
                cgroup_path=cgroup,
                workload_payload=workload_payload,
                admission_payload=admission_payload,
                process_runtime_manifest_sha256=process_runtime.manifest_sha256,
                network_runtime_manifest_sha256=network_runtime.manifest_sha256,
                process_channel_manifest_sha256=process_final.manifest_sha256,
                network_channel_manifest_sha256=network_final.manifest_sha256,
            ),
        )
        if result.disposition is not ProcessNetworkChannelQualificationDisposition.PASS:
            raise ProcessNetworkChannelQualificationLinuxError(
                "independent joint qualification failed"
            )
        manifest = _canonical(
            {
                "schema_version": (
                    PROCESS_NETWORK_CHANNEL_QUALIFICATION_MANIFEST_SCHEMA_V01
                ),
                "run_id": configuration.run_id,
                "files": _recursive_bindings(partial, {"manifest.json"}),
            }
        )
        _publish(partial / "manifest.json", manifest)
        os.rename(partial, configuration.output_directory)
        return ProcessNetworkChannelQualificationLinuxResult(
            output_directory=configuration.output_directory,
            run_id=configuration.run_id,
            process_events=result.process_events,
            network_events=result.network_events,
            manifest_sha256=hashlib.sha256(manifest).hexdigest(),
        )
    except BaseException as exc:
        failure: BaseException = (
            ProcessNetworkChannelQualificationLinuxError("workload timed out")
            if isinstance(exc, subprocess.TimeoutExpired)
            else exc
        )
        try:
            failure_path = partial / "qualification-failure.json"
            if partial.is_dir() and not failure_path.exists():
                _publish(
                    failure_path,
                    _canonical(
                        {
                            "schema_version": (
                                PROCESS_NETWORK_CHANNEL_QUALIFICATION_FAILURE_SCHEMA_V01
                            ),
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
        if workload is not None and workload.poll() is None:
            workload.kill()
            workload.wait()
        if network_session is not None:
            try:
                network_session.abort("joint-qualification-executor-failed")
            except Exception:
                pass
        if process_session is not None:
            try:
                process_session.abort("joint-qualification-executor-failed")
            except Exception:
                pass
        for descriptor in (accepted, tcp, udp):
            if descriptor is not None:
                descriptor.close()
        try:
            cgroup.rmdir()
        except OSError:
            pass
