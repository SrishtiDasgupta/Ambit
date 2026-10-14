"""Real-Linux qualification for process, network, and filesystem together."""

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

from .filesystem_channel_bundle_adapter import load_qualified_filesystem_channel
from .filesystem_channel_capture_run import materialize_filesystem_channel_capture
from .filesystem_channel_runtime import (
    FILESYSTEM_CHANNEL_DRAIN_INTERVAL_MICROSECONDS_V01,
    FILESYSTEM_CHANNEL_RING_CAPACITY_BYTES_V01,
    FilesystemChannelRuntimeConfiguration,
    FilesystemChannelRuntimeSession,
    activate_filesystem_channel_runtime,
)
from .filesystem_channel_runtime_linux import (
    FilesystemChannelLinuxSystem,
    FilesystemChannelLinuxSystemConfiguration,
)
from .network_channel_capture_run import materialize_network_channel_capture
from .network_channel_qualification import decode_network_channel_qualification_workload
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
from .process_network_channel_qualification_linux import (
    ProcessNetworkChannelQualificationLinuxConfiguration,
    verify_process_network_channel_admission,
)
from .process_network_filesystem_channel_qualification import (
    ProcessNetworkFilesystemChannelQualificationDisposition,
    encode_process_network_filesystem_channel_qualification_result,
    validate_process_network_filesystem_channel_qualification,
)
from .schemas.network_sensor_records import (
    NetworkSensorContext,
    NetworkSensorScopeMatch,
    NetworkSensorScopeType,
)
from .storage.json_sensor_bundle import decode_sensor_channel_outcome
from .storage.jsonl_filesystem_sensor_records import read_filesystem_sensor_stream
from .storage.jsonl_network_sensor_records import read_network_sensor_stream
from .storage.jsonl_process_sensor_records import read_process_sensor_stream


PROCESS_NETWORK_FILESYSTEM_CHANNEL_ADMISSION_SCHEMA_V01 = (
    "ambit.process-network-filesystem-channel-admission/v0.1"
)
PROCESS_NETWORK_FILESYSTEM_CHANNEL_QUALIFICATION_PROVENANCE_SCHEMA_V01 = (
    "ambit.process-network-filesystem-channel-qualification-provenance/v0.1"
)
PROCESS_NETWORK_FILESYSTEM_CHANNEL_QUALIFICATION_MANIFEST_SCHEMA_V01 = (
    "ambit.process-network-filesystem-channel-qualification-manifest/v0.1"
)
PROCESS_NETWORK_FILESYSTEM_CHANNEL_QUALIFICATION_FAILURE_SCHEMA_V01 = (
    "ambit.process-network-filesystem-channel-qualification-failure/v0.1"
)


class ProcessNetworkFilesystemChannelQualificationLinuxError(RuntimeError):
    """Raised when three-channel production qualification cannot complete safely."""


@dataclass(frozen=True)
class ProcessNetworkFilesystemChannelQualificationLinuxConfiguration:
    run_id: str
    output_directory: Path
    cluster_name: str
    cgroup_parent: Path
    cgroup_probe: Path
    repository_root: Path
    process_binding_root: Path
    network_binding_root: Path
    filesystem_binding_root: Path
    process_collector: Path
    process_bpf: Path
    network_lifecycle_collector: Path
    network_lifecycle_bpf: Path
    network_connect_collector: Path
    network_connect_bpf: Path
    network_dns_collector: Path
    network_dns_bpf: Path
    filesystem_collector: Path
    filesystem_bpf: Path
    workload: Path
    runtime_identity: Path
    readiness_timeout_seconds: int = 10
    workload_timeout_seconds: int = 10
    stop_timeout_seconds: int = 15

    def process_network_configuration(
        self,
    ) -> ProcessNetworkChannelQualificationLinuxConfiguration:
        return ProcessNetworkChannelQualificationLinuxConfiguration(
            run_id=self.run_id,
            output_directory=self.output_directory,
            cluster_name=self.cluster_name,
            cgroup_parent=self.cgroup_parent,
            cgroup_probe=self.cgroup_probe,
            repository_root=self.repository_root,
            process_binding_root=self.process_binding_root,
            network_binding_root=self.network_binding_root,
            process_collector=self.process_collector,
            process_bpf=self.process_bpf,
            network_lifecycle_collector=self.network_lifecycle_collector,
            network_lifecycle_bpf=self.network_lifecycle_bpf,
            network_connect_collector=self.network_connect_collector,
            network_connect_bpf=self.network_connect_bpf,
            network_dns_collector=self.network_dns_collector,
            network_dns_bpf=self.network_dns_bpf,
            workload=self.workload,
            runtime_identity=self.runtime_identity,
            readiness_timeout_seconds=self.readiness_timeout_seconds,
            workload_timeout_seconds=self.workload_timeout_seconds,
            stop_timeout_seconds=self.stop_timeout_seconds,
        )

    def validate(self) -> None:
        try:
            self.process_network_configuration().validate()
        except (OSError, RuntimeError, ValueError) as exc:
            raise ProcessNetworkFilesystemChannelQualificationLinuxError(
                str(exc)
            ) from exc
        for name, directory in (
            ("filesystem_binding_root", True),
            ("filesystem_collector", False),
            ("filesystem_bpf", False),
        ):
            path = getattr(self, name)
            if (
                not isinstance(path, Path)
                or not path.is_absolute()
                or path == Path("/")
                or ".." in path.parts
            ):
                raise ProcessNetworkFilesystemChannelQualificationLinuxError(
                    f"{name} must be a safe absolute path"
                )
            try:
                metadata = path.lstat()
            except OSError as exc:
                raise ProcessNetworkFilesystemChannelQualificationLinuxError(
                    f"{name} is unavailable"
                ) from exc
            expected = (
                stat.S_ISDIR(metadata.st_mode)
                if directory
                else stat.S_ISREG(metadata.st_mode)
            )
            if stat.S_ISLNK(metadata.st_mode) or not expected:
                raise ProcessNetworkFilesystemChannelQualificationLinuxError(
                    f"{name} is unsafe"
                )


@dataclass(frozen=True)
class ProcessNetworkFilesystemChannelQualificationLinuxResult:
    output_directory: Path
    run_id: str
    process_events: int
    network_events: int
    filesystem_events: int
    manifest_sha256: str


_FILESYSTEM_PATHS = {
    "abi-decoder": "src/ambit/filesystem_sensor_abi.py",
    "bpf-object": "filesystem_bpf",
    "capture-finalizer": "src/ambit/filesystem_sensor_capture.py",
    "capture-materializer": "src/ambit/filesystem_channel_capture_run.py",
    "collector": "filesystem_collector",
    "jsonl-codec": "src/ambit/storage/jsonl_filesystem_sensor_records.py",
    "outcome-codec": "src/ambit/storage/json_sensor_bundle.py",
    "record-schema": "src/ambit/schemas/filesystem_sensor_records.py",
    "runtime-coordinator": "src/ambit/filesystem_channel_runtime.py",
    "runtime-linux": "src/ambit/filesystem_channel_runtime_linux.py",
}
_QUALIFICATION_PATHS = {
    "qualification-executor": (
        "src/ambit/process_network_filesystem_channel_qualification_linux.py"
    ),
    "qualification-semantic": (
        "src/ambit/process_network_filesystem_channel_qualification.py"
    ),
    "qualification-verifier": (
        "src/ambit/process_network_filesystem_channel_qualification_verifier.py"
    ),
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
        value = json.loads(_read_regular(path))
        rows = value["components"]
        result = {item["role"]: item["sha256"] for item in rows}
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ProcessNetworkFilesystemChannelQualificationLinuxError(
            "filesystem implementation manifest is invalid"
        ) from exc
    if len(result) != len(rows):
        raise ProcessNetworkFilesystemChannelQualificationLinuxError(
            "filesystem implementation manifest has duplicate roles"
        )
    return result


def _configured_path(
    configuration: ProcessNetworkFilesystemChannelQualificationLinuxConfiguration,
    value: str,
) -> Path:
    return (
        configuration.repository_root / value
        if value.startswith("src/")
        else getattr(configuration, value)
    )


def verify_process_network_filesystem_channel_admission(
    configuration: ProcessNetworkFilesystemChannelQualificationLinuxConfiguration,
) -> bytes:
    """Verify all three binding packages and every producer component."""

    configuration.validate()
    try:
        base = json.loads(
            verify_process_network_channel_admission(
                configuration.process_network_configuration()
            )
        )
        filesystem = load_qualified_filesystem_channel(
            binding_root=configuration.filesystem_binding_root
        )
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as exc:
        raise ProcessNetworkFilesystemChannelQualificationLinuxError(
            "admitted channel package is invalid"
        ) from exc
    manifest_path = (
        configuration.filesystem_binding_root
        / "filesystem-channel-implementation.json"
    )
    components = _manifest_components(manifest_path)
    if set(components) != set(_FILESYSTEM_PATHS):
        raise ProcessNetworkFilesystemChannelQualificationLinuxError(
            "filesystem admitted component roles disagree"
        )
    rows: list[dict[str, str]] = []
    for role in sorted(_FILESYSTEM_PATHS):
        path = _configured_path(configuration, _FILESYSTEM_PATHS[role])
        try:
            observed = _digest(path)
        except (OSError, RuntimeError) as exc:
            raise ProcessNetworkFilesystemChannelQualificationLinuxError(
                f"filesystem component {role} is unavailable"
            ) from exc
        if observed != components[role]:
            raise ProcessNetworkFilesystemChannelQualificationLinuxError(
                f"filesystem component {role} disagrees with admission"
            )
        rows.append({"role": role, "path": str(path), "sha256": observed})
    qualification_rows = []
    for role in sorted(_QUALIFICATION_PATHS):
        path = _configured_path(configuration, _QUALIFICATION_PATHS[role])
        try:
            observed = _digest(path)
        except (OSError, RuntimeError) as exc:
            raise ProcessNetworkFilesystemChannelQualificationLinuxError(
                f"qualification component {role} is unavailable"
            ) from exc
        qualification_rows.append(
            {"role": role, "path": str(path), "sha256": observed}
        )
    return _canonical(
        {
            "schema_version": (
                PROCESS_NETWORK_FILESYSTEM_CHANNEL_ADMISSION_SCHEMA_V01
            ),
            "process_qualification_run_id": base["process_qualification_run_id"],
            "network_qualification_run_id": base["network_qualification_run_id"],
            "filesystem_qualification_run_id": filesystem.qualification_run_id,
            "process_binding_manifest_sha256": base[
                "process_binding_manifest_sha256"
            ],
            "network_binding_manifest_sha256": base[
                "network_binding_manifest_sha256"
            ],
            "filesystem_binding_manifest_sha256": _digest(
                configuration.filesystem_binding_root / "SHA256SUMS"
            ),
            "components": {
                "process": base["components"]["process"],
                "network": base["components"]["network"],
                "filesystem": rows,
                "qualification": qualification_rows,
            },
        }
    )


def _provenance(
    configuration: ProcessNetworkFilesystemChannelQualificationLinuxConfiguration,
    *,
    cgroup_id: int,
    cgroup_path: Path,
    workload_payload: bytes,
    admission_payload: bytes,
    runtime_manifests: dict[str, str],
    channel_manifests: dict[str, str],
) -> bytes:
    return _canonical(
        {
            "schema_version": (
                PROCESS_NETWORK_FILESYSTEM_CHANNEL_QUALIFICATION_PROVENANCE_SCHEMA_V01
            ),
            "run_id": configuration.run_id,
            "cgroup_id": cgroup_id,
            "cgroup_path": str(cgroup_path),
            "filesystem_truth_path": str(
                configuration.output_directory.parent
                / f"{configuration.output_directory.name}.partial"
                / "workload.json"
            ),
            "workload_sha256": hashlib.sha256(workload_payload).hexdigest(),
            "admission_sha256": hashlib.sha256(admission_payload).hexdigest(),
            "runtime_manifest_sha256": runtime_manifests,
            "channel_manifest_sha256": channel_manifests,
            "runtime_identity_sha256": _digest(configuration.runtime_identity),
            "cgroup_probe_sha256": _digest(configuration.cgroup_probe),
            "workload_binary_sha256": _digest(configuration.workload),
        }
    )


def execute_process_network_filesystem_channel_qualification(
    configuration: ProcessNetworkFilesystemChannelQualificationLinuxConfiguration,
) -> ProcessNetworkFilesystemChannelQualificationLinuxResult:
    """Collect three admitted channels around one workload and seal evidence."""

    configuration.validate()
    if configuration.output_directory.exists() or configuration.output_directory.is_symlink():
        raise FileExistsError(configuration.output_directory)
    partial = configuration.output_directory.parent / (
        f"{configuration.output_directory.name}.partial"
    )
    if partial.exists() or partial.is_symlink():
        raise FileExistsError(partial)
    partial.mkdir(mode=0o700)
    cgroup = configuration.cgroup_parent / (
        f"ambit-process-network-filesystem-{uuid.uuid4().hex}"
    )
    process_native = partial / "process-native"
    process_channel = partial / "process-channel"
    network_native = partial / "network-native"
    network_channel = partial / "network-channel"
    filesystem_native = partial / "filesystem-native"
    filesystem_channel = partial / "filesystem-channel"
    truth_path = partial / "workload.json"
    stderr_path = partial / "workload.stderr"
    process_session: ProcessChannelRuntimeSession | None = None
    network_session: NetworkChannelRuntimeSession | None = None
    filesystem_session: FilesystemChannelRuntimeSession | None = None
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
    filesystem_system = FilesystemChannelLinuxSystem(
        FilesystemChannelLinuxSystemConfiguration(configuration.cgroup_probe)
    )
    try:
        admission_payload = verify_process_network_filesystem_channel_admission(
            configuration
        )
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
        network_context = NetworkSensorContext(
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
                network_context,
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
        filesystem_session = activate_filesystem_channel_runtime(
            FilesystemChannelRuntimeConfiguration(
                run_id=configuration.run_id,
                output_directory=filesystem_native,
                cluster_name=configuration.cluster_name,
                target_cgroup=cgroup,
                target_cgroup_id=cgroup_id,
                collector=configuration.filesystem_collector,
                bpf_object=configuration.filesystem_bpf,
                ring_capacity_bytes=FILESYSTEM_CHANNEL_RING_CAPACITY_BYTES_V01,
                drain_interval_microseconds=(
                    FILESYSTEM_CHANNEL_DRAIN_INTERVAL_MICROSECONDS_V01
                ),
                readiness_timeout_seconds=configuration.readiness_timeout_seconds,
                stop_timeout_seconds=configuration.stop_timeout_seconds,
            ),
            system=filesystem_system,
        )
        if os.write(release_write, b"R") != 1:
            raise ProcessNetworkFilesystemChannelQualificationLinuxError(
                "cannot release workload"
            )
        os.close(release_write)
        release_write = -1
        query, peer = udp.recvfrom(512)
        udp.sendto(dns_response(query), peer)
        accepted, _ = tcp.accept()
        if workload.wait(timeout=configuration.workload_timeout_seconds) != 0:
            raise ProcessNetworkFilesystemChannelQualificationLinuxError(
                "workload failed"
            )
        filesystem_runtime = filesystem_session.stop()
        filesystem_session = None
        network_runtime = network_session.stop()
        network_session = None
        process_runtime = process_session.stop()
        process_session = None
        filesystem_final = materialize_filesystem_channel_capture(
            filesystem_native, filesystem_channel
        )
        network_final = materialize_network_channel_capture(
            network_native, network_channel
        )
        process_final = materialize_process_channel_capture(
            process_native, process_channel
        )
        workload_payload = _read_regular(truth_path)
        truth = decode_network_channel_qualification_workload(workload_payload)
        result = validate_process_network_filesystem_channel_qualification(
            read_process_sensor_stream(process_channel / "process.jsonl"),
            read_network_sensor_stream(network_channel / "network.jsonl"),
            read_filesystem_sensor_stream(filesystem_channel / "filesystem.jsonl"),
            truth,
            subject,
            os.fsencode(str(truth_path)),
            decode_sensor_channel_outcome(
                _read_regular(process_channel / "process-channel-outcome.json")
            ),
            decode_sensor_channel_outcome(
                _read_regular(network_channel / "network-channel-outcome.json")
            ),
            decode_sensor_channel_outcome(
                _read_regular(
                    filesystem_channel / "filesystem-channel-outcome.json"
                )
            ),
        )
        _publish(
            partial / "qualification-result.json",
            encode_process_network_filesystem_channel_qualification_result(result),
        )
        _publish(
            partial / "provenance.json",
            _provenance(
                configuration,
                cgroup_id=cgroup_id,
                cgroup_path=cgroup,
                workload_payload=workload_payload,
                admission_payload=admission_payload,
                runtime_manifests={
                    "process": process_runtime.manifest_sha256,
                    "network": network_runtime.manifest_sha256,
                    "filesystem": filesystem_runtime.manifest_sha256,
                },
                channel_manifests={
                    "process": process_final.manifest_sha256,
                    "network": network_final.manifest_sha256,
                    "filesystem": filesystem_final.manifest_sha256,
                },
            ),
        )
        if (
            result.disposition
            is not ProcessNetworkFilesystemChannelQualificationDisposition.PASS
        ):
            raise ProcessNetworkFilesystemChannelQualificationLinuxError(
                "independent three-channel qualification failed: "
                + ",".join(result.failures)
            )
        manifest = _canonical(
            {
                "schema_version": (
                    PROCESS_NETWORK_FILESYSTEM_CHANNEL_QUALIFICATION_MANIFEST_SCHEMA_V01
                ),
                "run_id": configuration.run_id,
                "files": _recursive_bindings(partial, {"manifest.json"}),
            }
        )
        _publish(partial / "manifest.json", manifest)
        os.rename(partial, configuration.output_directory)
        return ProcessNetworkFilesystemChannelQualificationLinuxResult(
            configuration.output_directory,
            configuration.run_id,
            result.process_events,
            result.network_events,
            result.filesystem_events,
            hashlib.sha256(manifest).hexdigest(),
        )
    except BaseException as exc:
        failure: BaseException = (
            ProcessNetworkFilesystemChannelQualificationLinuxError(
                "workload timed out"
            )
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
                                PROCESS_NETWORK_FILESYSTEM_CHANNEL_QUALIFICATION_FAILURE_SCHEMA_V01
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
        if filesystem_session is not None:
            try:
                filesystem_session.abort("joint-qualification-executor-failed")
            except Exception:
                pass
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
