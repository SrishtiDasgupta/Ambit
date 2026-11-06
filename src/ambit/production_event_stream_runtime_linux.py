"""Construct the three native event-stream runtimes from gate readiness."""

from __future__ import annotations

import hashlib
import os
import re
import stat
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Callable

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
from .production_runtime_subject_linux import observe_production_runtime_subject
from .trusted_executable_authority_runtime import (
    TrustedExecutableAuthorityRuntimeConfiguration,
    TrustedExecutableAuthorityRuntimeSession,
    TrustedExecutableAuthorityRuntimeTemplate,
    activate_trusted_executable_authority_runtime,
)
from .trusted_executable_authority_runtime_linux import (
    TrustedExecutableAuthorityLinuxSystem,
    TrustedExecutableAuthorityLinuxSystemConfiguration,
)
from .schemas.network_sensor_records import (
    NETWORK_CAPTURE_CONTRACT_V02,
    NetworkSensorContext,
    NetworkSensorScopeMatch,
    NetworkSensorScopeType,
)
from .schemas.production_workload_barrier import ProductionWorkloadReady
from .schemas.production_runtime_subject import ProductionRuntimeSubject


_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
PRODUCTION_NETWORK_RING_CAPACITY_BYTES_V01 = 4_194_304


class ProductionEventStreamRuntimeLinuxError(RuntimeError):
    """Raised when readiness cannot construct the exact native runtimes."""


def _absolute(value: object, field: str) -> Path:
    path = value if isinstance(value, Path) else None
    if (
        path is None
        or not path.is_absolute()
        or path == Path("/")
        or ".." in path.parts
    ):
        raise ProductionEventStreamRuntimeLinuxError(f"{field} is invalid")
    return path


def _relative(value: object, field: str) -> str:
    path = PurePosixPath(value) if isinstance(value, str) else None
    if (
        path is None
        or path.is_absolute()
        or not path.parts
        or ".." in path.parts
        or path.as_posix() != value
    ):
        raise ProductionEventStreamRuntimeLinuxError(f"{field} is invalid")
    return value


@dataclass(frozen=True)
class ProductionEventStreamRuntimeConfiguration:
    """Frozen binaries, scope root, and destinations for native producers."""

    run_id: str
    coordination_root: Path
    cluster_name: str
    cgroup_root: Path
    cgroup_probe: Path
    runtime_identity: Path
    process_collector: Path
    process_bpf: Path
    filesystem_collector: Path
    filesystem_bpf: Path
    network_lifecycle_collector: Path
    network_lifecycle_bpf: Path
    network_connect_collector: Path
    network_connect_bpf: Path
    network_dns_collector: Path
    network_dns_bpf: Path
    dns_server_port: int
    process_output_relative_path: str
    filesystem_output_relative_path: str
    network_output_relative_path: str
    readiness_timeout_seconds: int
    stop_timeout_seconds: int
    proc_root: Path = Path("/proc")
    boot_id_path: Path = Path("/proc/sys/kernel/random/boot_id")
    btf_path: Path = Path("/sys/kernel/btf/vmlinux")

    def __post_init__(self) -> None:
        if not isinstance(self.run_id, str) or _RUN_ID.fullmatch(self.run_id) is None:
            raise ProductionEventStreamRuntimeLinuxError("run_id is invalid")
        if (
            not isinstance(self.cluster_name, str)
            or not self.cluster_name
            or not self.cluster_name.isascii()
            or any(character.isspace() for character in self.cluster_name)
        ):
            raise ProductionEventStreamRuntimeLinuxError(
                "cluster_name is invalid"
            )
        for field in (
            "coordination_root",
            "cgroup_root",
            "cgroup_probe",
            "runtime_identity",
            "process_collector",
            "process_bpf",
            "filesystem_collector",
            "filesystem_bpf",
            "network_lifecycle_collector",
            "network_lifecycle_bpf",
            "network_connect_collector",
            "network_connect_bpf",
            "network_dns_collector",
            "network_dns_bpf",
            "proc_root",
            "boot_id_path",
            "btf_path",
        ):
            _absolute(getattr(self, field), field)
        relatives = tuple(
            _relative(getattr(self, field), field)
            for field in (
                "process_output_relative_path",
                "filesystem_output_relative_path",
                "network_output_relative_path",
            )
        )
        paths = tuple(PurePosixPath(item) for item in relatives)
        if len(set(relatives)) != len(relatives) or any(
            left.parts == right.parts[: len(left.parts)]
            for left in paths
            for right in paths
            if left != right
        ):
            raise ProductionEventStreamRuntimeLinuxError(
                "runtime output paths must be distinct and non-overlapping"
            )
        if (
            isinstance(self.dns_server_port, bool)
            or not isinstance(self.dns_server_port, int)
            or not 1 <= self.dns_server_port <= 65_535
        ):
            raise ProductionEventStreamRuntimeLinuxError(
                "DNS server port is invalid"
            )
        for field in ("readiness_timeout_seconds", "stop_timeout_seconds"):
            value = getattr(self, field)
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or not 1 <= value <= 3_600
            ):
                raise ProductionEventStreamRuntimeLinuxError(
                    f"{field} is invalid"
                )


@dataclass(frozen=True)
class ProductionNetworkRuntimeInputs:
    """Context and exact DNS subject derived from one ready process."""

    context: NetworkSensorContext
    dns_subject: NetworkChannelDnsSubject

    def __post_init__(self) -> None:
        if not isinstance(self.context, NetworkSensorContext) or not isinstance(
            self.dns_subject, NetworkChannelDnsSubject
        ):
            raise ProductionEventStreamRuntimeLinuxError(
                "network runtime inputs are invalid"
            )


def _stable_digest(path: Path, label: str) -> str:
    digest = hashlib.sha256()
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_size < 1:
            raise OSError("unsafe")
        for block in iter(lambda: os.read(descriptor, 1024 * 1024), b""):
            digest.update(block)
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionEventStreamRuntimeLinuxError(
            f"{label} is unavailable or unsafe"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda item: (
        item.st_dev,
        item.st_ino,
        item.st_size,
        item.st_mtime_ns,
        item.st_ctime_ns,
    )
    if identity(before) != identity(after):
        raise ProductionEventStreamRuntimeLinuxError(
            f"{label} changed while hashed"
        )
    return digest.hexdigest()


def _status_identity(path: Path) -> tuple[int, int, int]:
    try:
        fields = {}
        for line in path.read_text(encoding="ascii").splitlines():
            if ":" in line:
                key, value = line.split(":", 1)
                fields[key] = value.strip()
        tgid = int(fields["Tgid"])
        uids = tuple(int(item) for item in fields["Uid"].split())
        gids = tuple(int(item) for item in fields["Gid"].split())
    except (KeyError, OSError, UnicodeError, ValueError) as exc:
        raise ProductionEventStreamRuntimeLinuxError(
            "network subject status is unavailable"
        ) from exc
    if len(uids) != 4 or len(set(uids)) != 1 or len(gids) != 4 or len(set(gids)) != 1:
        raise ProductionEventStreamRuntimeLinuxError(
            "network subject credentials are unstable"
        )
    return tgid, uids[0], gids[0]


def observe_production_network_runtime_inputs(
    configuration: ProductionEventStreamRuntimeConfiguration,
    ready: ProductionWorkloadReady,
) -> ProductionNetworkRuntimeInputs:
    """Reobserve the ready process and derive the qualified network inputs."""

    if not isinstance(ready, ProductionWorkloadReady):
        raise ProductionEventStreamRuntimeLinuxError(
            "network readiness is invalid"
        )
    return observe_production_network_runtime_subject_inputs(
        configuration, ready.subject
    )


def observe_production_network_runtime_subject_inputs(
    configuration: ProductionEventStreamRuntimeConfiguration,
    subject: ProductionRuntimeSubject,
) -> ProductionNetworkRuntimeInputs:
    """Reobserve one exact Slurm task subject for network activation."""

    if (
        not isinstance(configuration, ProductionEventStreamRuntimeConfiguration)
        or not isinstance(subject, ProductionRuntimeSubject)
        or subject.run_id != configuration.run_id
        or subject.cluster_name != configuration.cluster_name
    ):
        raise ProductionEventStreamRuntimeLinuxError(
            "network subject disagrees with runtime configuration"
        )
    try:
        reobserved = observe_production_runtime_subject(
            run_id=subject.run_id,
            cluster_name=subject.cluster_name,
            job_id=subject.job_id,
            step_id=subject.step_id,
            node_name=subject.node_name,
            pid=subject.pid,
            expected_cgroup_id=subject.cgroup_id,
            proc_root=configuration.proc_root,
            cgroup_root=configuration.cgroup_root,
            boot_id_path=configuration.boot_id_path,
        )
        if reobserved != subject:
            raise ProductionEventStreamRuntimeLinuxError(
                "network subject disagrees with gate readiness"
            )
        process_root = configuration.proc_root / str(subject.pid)
        first_status = _status_identity(process_root / "status")
        first_comm = (process_root / "comm").read_text(
            encoding="ascii"
        ).removesuffix("\n")
        first_network_namespace_inode = (process_root / "ns/net").stat().st_ino
        second_status = _status_identity(process_root / "status")
        second_comm = (process_root / "comm").read_text(
            encoding="ascii"
        ).removesuffix("\n")
        second_network_namespace_inode = (process_root / "ns/net").stat().st_ino
        repeated = observe_production_runtime_subject(
            run_id=subject.run_id,
            cluster_name=subject.cluster_name,
            job_id=subject.job_id,
            step_id=subject.step_id,
            node_name=subject.node_name,
            pid=subject.pid,
            expected_cgroup_id=subject.cgroup_id,
            proc_root=configuration.proc_root,
            cgroup_root=configuration.cgroup_root,
            boot_id_path=configuration.boot_id_path,
        )
        boot_id = configuration.boot_id_path.read_text(encoding="ascii").strip()
        if (
            repeated != subject
            or first_status != second_status
            or first_comm != second_comm
            or first_network_namespace_inode != second_network_namespace_inode
        ):
            raise ProductionEventStreamRuntimeLinuxError(
                "network subject changed during observation"
            )
        tgid, uid, gid = first_status
        if boot_id != subject.boot_id or tgid != subject.tgid:
            raise ProductionEventStreamRuntimeLinuxError(
                "network subject identity changed during observation"
            )
        target = configuration.cgroup_root / subject.cgroup_path.lstrip("/")
        context = NetworkSensorContext(
            sensor_instance_id=f"network-sensor:{uuid.uuid4()}",
            cluster_name=subject.cluster_name,
            node_name=subject.node_name,
            collector_pid=os.getpid(),
            collector_euid=os.geteuid(),
            boot_id=boot_id,
            sensor_name="ambit-network-channel",
            sensor_version="0.1",
            sensor_binary_sha256=_stable_digest(
                configuration.runtime_identity, "runtime identity"
            ),
            kernel_release=os.uname().release,
            btf_sha256=_stable_digest(configuration.btf_path, "kernel BTF"),
            capture_contract=NETWORK_CAPTURE_CONTRACT_V02,
            scope_type=NetworkSensorScopeType.CGROUP_V2,
            scope_match=NetworkSensorScopeMatch.EXACT,
            ring_buffer_capacity_bytes=PRODUCTION_NETWORK_RING_CAPACITY_BYTES_V01,
            drain_interval_microseconds=1_000,
            maximum_name_bytes=253,
            maximum_unix_address_bytes=108,
            target_cgroup_id=subject.cgroup_id,
            target_cgroup_path=str(target),
            started_at_utc=datetime.now(timezone.utc),
            started_boot_ns=time.clock_gettime_ns(time.CLOCK_BOOTTIME),
        )
        dns_subject = NetworkChannelDnsSubject(
            pid=subject.pid,
            tgid=tgid,
            uid=uid,
            gid=gid,
            comm=first_comm,
            network_namespace_inode=first_network_namespace_inode,
            server_port=configuration.dns_server_port,
            process_start_ticks=subject.process_start_ticks,
        )
    except ProductionEventStreamRuntimeLinuxError:
        raise
    except (OSError, UnicodeError, ValueError) as exc:
        raise ProductionEventStreamRuntimeLinuxError(
            "network subject observation failed"
        ) from exc
    return ProductionNetworkRuntimeInputs(context, dns_subject)


ProcessActivation = Callable[..., ProcessChannelRuntimeSession]
FilesystemActivation = Callable[..., FilesystemChannelRuntimeSession]
NetworkActivation = Callable[..., NetworkChannelRuntimeSession]
NetworkInputObserver = Callable[
    [ProductionEventStreamRuntimeConfiguration, ProductionWorkloadReady],
    ProductionNetworkRuntimeInputs,
]
NetworkSubjectInputObserver = Callable[
    [ProductionEventStreamRuntimeConfiguration, ProductionRuntimeSubject],
    ProductionNetworkRuntimeInputs,
]


class ProductionEventStreamRuntimeActivator:
    """Build and start exact native runtime sessions for one ready subject."""

    def __init__(
        self,
        configuration: ProductionEventStreamRuntimeConfiguration,
        *,
        process_system: object | None = None,
        filesystem_system: object | None = None,
        network_system: object | None = None,
        executable_authority_system: object | None = None,
        process_activation: ProcessActivation = activate_process_channel_runtime,
        filesystem_activation: FilesystemActivation = activate_filesystem_channel_runtime,
        network_activation: NetworkActivation = activate_network_channel_runtime,
        network_input_observer: NetworkInputObserver = observe_production_network_runtime_inputs,
        network_subject_input_observer: NetworkSubjectInputObserver = (
            observe_production_network_runtime_subject_inputs
        ),
    ) -> None:
        if not isinstance(configuration, ProductionEventStreamRuntimeConfiguration):
            raise ProductionEventStreamRuntimeLinuxError(
                "runtime configuration is invalid"
            )
        if any(
            not callable(item)
            for item in (
                process_activation,
                filesystem_activation,
                network_activation,
                network_input_observer,
                network_subject_input_observer,
            )
        ):
            raise ProductionEventStreamRuntimeLinuxError(
                "runtime dependencies are invalid"
            )
        self.configuration = configuration
        self.process_system = process_system or ProcessChannelLinuxSystem(
            ProcessChannelLinuxSystemConfiguration(configuration.cgroup_probe)
        )
        self.filesystem_system = filesystem_system or FilesystemChannelLinuxSystem(
            FilesystemChannelLinuxSystemConfiguration(configuration.cgroup_probe)
        )
        self.network_system = network_system or NetworkChannelLinuxSystem(
            NetworkChannelLinuxSystemConfiguration(configuration.cgroup_probe)
        )
        self.executable_authority_system = (
            executable_authority_system
            or TrustedExecutableAuthorityLinuxSystem(
                TrustedExecutableAuthorityLinuxSystemConfiguration(
                    configuration.cgroup_probe
                )
            )
        )
        self._process_activation = process_activation
        self._filesystem_activation = filesystem_activation
        self._network_activation = network_activation
        self._network_input_observer = network_input_observer
        self._network_subject_input_observer = network_subject_input_observer

    def _ready_subject(
        self, ready: ProductionWorkloadReady
    ) -> ProductionRuntimeSubject:
        configuration = self.configuration
        if (
            not isinstance(ready, ProductionWorkloadReady)
            or ready.run_id != configuration.run_id
            or ready.subject.run_id != configuration.run_id
            or ready.subject.cluster_name != configuration.cluster_name
        ):
            raise ProductionEventStreamRuntimeLinuxError(
                "gate readiness disagrees with runtime configuration"
            )
        return ready.subject

    def _scope_subject(self, subject: ProductionRuntimeSubject) -> Path:
        configuration = self.configuration
        if (
            not isinstance(subject, ProductionRuntimeSubject)
            or subject.run_id != configuration.run_id
            or subject.cluster_name != configuration.cluster_name
        ):
            raise ProductionEventStreamRuntimeLinuxError(
                "runtime subject disagrees with runtime configuration"
            )
        root = configuration.coordination_root
        try:
            root_metadata = root.lstat()
        except OSError as exc:
            raise ProductionEventStreamRuntimeLinuxError(
                "coordination root is unavailable"
            ) from exc
        if (
            stat.S_ISLNK(root_metadata.st_mode)
            or not stat.S_ISDIR(root_metadata.st_mode)
            or stat.S_IMODE(root_metadata.st_mode) != 0o700
        ):
            raise ProductionEventStreamRuntimeLinuxError(
                "coordination root must be private"
            )
        target = configuration.cgroup_root
        try:
            cgroup_root_metadata = target.lstat()
        except OSError as exc:
            raise ProductionEventStreamRuntimeLinuxError(
                "cgroup root is unavailable"
            ) from exc
        if (
            stat.S_ISLNK(cgroup_root_metadata.st_mode)
            or not stat.S_ISDIR(cgroup_root_metadata.st_mode)
        ):
            raise ProductionEventStreamRuntimeLinuxError(
                "cgroup root is unsafe"
            )
        for part in PurePosixPath(subject.cgroup_path).parts[1:]:
            target /= part
            try:
                metadata = target.lstat()
            except OSError as exc:
                raise ProductionEventStreamRuntimeLinuxError(
                    "target cgroup is unavailable"
                ) from exc
            if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
                raise ProductionEventStreamRuntimeLinuxError(
                    "target cgroup is unsafe"
                )
        return target

    def _scope_job(
        self,
        subject: ProductionRuntimeSubject,
        *,
        cgroup_identity_system: object,
    ) -> tuple[Path, int]:
        """Resolve the exact ancestor job cgroup for descendant-aware sensors."""

        self._scope_subject(subject)
        marker = f"job_{subject.job_id}"
        parts = PurePosixPath(subject.cgroup_path).parts
        if parts.count(marker) != 1:
            raise ProductionEventStreamRuntimeLinuxError(
                "runtime subject does not identify one job cgroup"
            )
        index = parts.index(marker)
        target = self.configuration.cgroup_root
        for part in parts[1 : index + 1]:
            target /= part
            try:
                metadata = target.lstat()
            except OSError as exc:
                raise ProductionEventStreamRuntimeLinuxError(
                    "job cgroup is unavailable"
                ) from exc
            if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
                raise ProductionEventStreamRuntimeLinuxError(
                    "job cgroup is unsafe"
                )
        try:
            cgroup_id = cgroup_identity_system.cgroup_id(target)  # type: ignore[attr-defined]
        except Exception as exc:
            raise ProductionEventStreamRuntimeLinuxError(
                "job cgroup identity is unavailable"
            ) from exc
        if (
            isinstance(cgroup_id, bool)
            or not isinstance(cgroup_id, int)
            or not 1 <= cgroup_id <= (1 << 64) - 1
        ):
            raise ProductionEventStreamRuntimeLinuxError(
                "job cgroup identity is invalid"
            )
        return target, cgroup_id

    def _destination(self, relative: str) -> Path:
        current = self.configuration.coordination_root
        parts = PurePosixPath(relative).parts
        for part in parts[:-1]:
            current /= part
            try:
                metadata = current.lstat()
            except FileNotFoundError:
                current.mkdir(mode=0o700)
                metadata = current.lstat()
            except OSError as exc:
                raise ProductionEventStreamRuntimeLinuxError(
                    "runtime output parent is unavailable"
                ) from exc
            if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
                raise ProductionEventStreamRuntimeLinuxError(
                    "runtime output parent is unsafe"
                )
            if stat.S_IMODE(metadata.st_mode) != 0o700:
                raise ProductionEventStreamRuntimeLinuxError(
                    "runtime output parent is not private"
                )
        return current / parts[-1]

    def activate_process(
        self, ready: ProductionWorkloadReady
    ) -> ProcessChannelRuntimeSession:
        return self.activate_process_subject(self._ready_subject(ready))

    def activate_process_subject(
        self, subject: ProductionRuntimeSubject
    ) -> ProcessChannelRuntimeSession:
        target = self._scope_subject(subject)
        configuration = self.configuration
        return self._process_activation(
            ProcessChannelRuntimeConfiguration(
                run_id=configuration.run_id,
                output_directory=self._destination(
                    configuration.process_output_relative_path
                ),
                cluster_name=configuration.cluster_name,
                target_cgroup=target,
                target_cgroup_id=subject.cgroup_id,
                collector=configuration.process_collector,
                bpf_object=configuration.process_bpf,
                ring_capacity_bytes=PROCESS_CHANNEL_RING_CAPACITY_BYTES_V01,
                drain_interval_microseconds=(
                    PROCESS_CHANNEL_DRAIN_INTERVAL_MICROSECONDS_V01
                ),
                readiness_timeout_seconds=configuration.readiness_timeout_seconds,
                stop_timeout_seconds=configuration.stop_timeout_seconds,
            ),
            system=self.process_system,
        )

    def activate_process_job_scope(
        self, subject: ProductionRuntimeSubject
    ) -> ProcessChannelRuntimeSession:
        """Capture every process below the exact job root containing the rank."""

        target, target_cgroup_id = self._scope_job(
            subject,
            cgroup_identity_system=self.process_system,
        )
        configuration = self.configuration
        return self._process_activation(
            ProcessChannelRuntimeConfiguration(
                run_id=configuration.run_id,
                output_directory=self._destination(
                    configuration.process_output_relative_path
                ),
                cluster_name=configuration.cluster_name,
                target_cgroup=target,
                target_cgroup_id=target_cgroup_id,
                collector=configuration.process_collector,
                bpf_object=configuration.process_bpf,
                ring_capacity_bytes=PROCESS_CHANNEL_RING_CAPACITY_BYTES_V01,
                drain_interval_microseconds=(
                    PROCESS_CHANNEL_DRAIN_INTERVAL_MICROSECONDS_V01
                ),
                readiness_timeout_seconds=configuration.readiness_timeout_seconds,
                stop_timeout_seconds=configuration.stop_timeout_seconds,
            ),
            system=self.process_system,
        )

    def activate_filesystem(
        self, ready: ProductionWorkloadReady
    ) -> FilesystemChannelRuntimeSession:
        return self.activate_filesystem_subject(self._ready_subject(ready))

    def activate_filesystem_subject(
        self, subject: ProductionRuntimeSubject
    ) -> FilesystemChannelRuntimeSession:
        target = self._scope_subject(subject)
        return self._activate_filesystem_scope(
            target=target,
            target_cgroup_id=subject.cgroup_id,
        )

    def activate_filesystem_job_scope(
        self, subject: ProductionRuntimeSubject
    ) -> FilesystemChannelRuntimeSession:
        """Capture filesystem operations below the rank's exact job root."""

        target, target_cgroup_id = self._scope_job(
            subject,
            cgroup_identity_system=self.filesystem_system,
        )
        return self._activate_filesystem_scope(
            target=target,
            target_cgroup_id=target_cgroup_id,
        )

    def _activate_filesystem_scope(
        self, *, target: Path, target_cgroup_id: int
    ) -> FilesystemChannelRuntimeSession:
        configuration = self.configuration
        return self._filesystem_activation(
            FilesystemChannelRuntimeConfiguration(
                run_id=configuration.run_id,
                output_directory=self._destination(
                    configuration.filesystem_output_relative_path
                ),
                cluster_name=configuration.cluster_name,
                target_cgroup=target,
                target_cgroup_id=target_cgroup_id,
                collector=configuration.filesystem_collector,
                bpf_object=configuration.filesystem_bpf,
                ring_capacity_bytes=FILESYSTEM_CHANNEL_RING_CAPACITY_BYTES_V01,
                drain_interval_microseconds=(
                    FILESYSTEM_CHANNEL_DRAIN_INTERVAL_MICROSECONDS_V01
                ),
                readiness_timeout_seconds=configuration.readiness_timeout_seconds,
                stop_timeout_seconds=configuration.stop_timeout_seconds,
            ),
            system=self.filesystem_system,
        )

    def activate_executable_authority_job_scope(
        self,
        subject: ProductionRuntimeSubject,
        template: TrustedExecutableAuthorityRuntimeTemplate,
    ) -> TrustedExecutableAuthorityRuntimeSession:
        """Start paired permission and successful-exec producers for the job."""

        target, target_cgroup_id = self._scope_job(
            subject,
            cgroup_identity_system=self.executable_authority_system,
        )
        configuration = self.configuration
        if not isinstance(template, TrustedExecutableAuthorityRuntimeTemplate):
            raise ProductionEventStreamRuntimeLinuxError(
                "executable authority runtime template is invalid"
            )
        try:
            boot_id = configuration.boot_id_path.read_text(encoding="ascii").strip()
        except (OSError, UnicodeError) as exc:
            raise ProductionEventStreamRuntimeLinuxError(
                "boot identity is unavailable"
            ) from exc
        source_host = os.uname().nodename
        if source_host != subject.node_name:
            raise ProductionEventStreamRuntimeLinuxError(
                "runtime host disagrees with trusted subject"
            )
        return activate_trusted_executable_authority_runtime(
            TrustedExecutableAuthorityRuntimeConfiguration(
                run_id=configuration.run_id,
                output_directory=self._destination(
                    template.output_relative_path
                ),
                source_host=source_host,
                boot_id=boot_id,
                target_cgroup=target,
                target_cgroup_id=target_cgroup_id,
                handoff_collector=template.handoff_collector,
                successful_exec_collector=template.successful_exec_collector,
                successful_exec_bpf=template.successful_exec_bpf,
                watched_mounts=template.watched_mounts,
                trust_domain=template.trust_domain,
                readiness_timeout_seconds=configuration.readiness_timeout_seconds,
                stop_timeout_seconds=configuration.stop_timeout_seconds,
            ),
            system=self.executable_authority_system,
        )

    def activate_network(
        self, ready: ProductionWorkloadReady
    ) -> NetworkChannelRuntimeSession:
        subject = self._ready_subject(ready)
        target = self._scope_subject(subject)
        configuration = self.configuration
        inputs = self._network_input_observer(configuration, ready)
        return self._activate_network_subject(subject, target, inputs)

    def activate_network_subject(
        self,
        subject: ProductionRuntimeSubject,
        *,
        output_relative_path: str | None = None,
    ) -> NetworkChannelRuntimeSession:
        target = self._scope_subject(subject)
        inputs = self._network_subject_input_observer(
            self.configuration, subject
        )
        return self._activate_network_subject(
            subject, target, inputs, output_relative_path=output_relative_path
        )

    def _activate_network_subject(
        self,
        subject: ProductionRuntimeSubject,
        target: Path,
        inputs: ProductionNetworkRuntimeInputs,
        *,
        output_relative_path: str | None = None,
    ) -> NetworkChannelRuntimeSession:
        configuration = self.configuration
        if (
            not isinstance(inputs, ProductionNetworkRuntimeInputs)
            or inputs.context.target_cgroup_path != str(target)
            or inputs.context.target_cgroup_id != subject.cgroup_id
            or inputs.dns_subject.pid != subject.pid
            or inputs.dns_subject.tgid != subject.tgid
            or inputs.dns_subject.process_start_ticks
            != subject.process_start_ticks
            or inputs.dns_subject.server_port != configuration.dns_server_port
        ):
            raise ProductionEventStreamRuntimeLinuxError(
                "network runtime inputs disagree with runtime subject"
            )
        return self._network_activation(
            NetworkChannelRuntimeConfiguration(
                run_id=configuration.run_id,
                output_directory=self._destination(
                    configuration.network_output_relative_path
                    if output_relative_path is None
                    else output_relative_path
                ),
                context=inputs.context,
                target_cgroup=target,
                socket_lifecycle_transfer_collector=(
                    configuration.network_lifecycle_collector
                ),
                socket_lifecycle_transfer_bpf=(
                    configuration.network_lifecycle_bpf
                ),
                socket_connect_shutdown_collector=(
                    configuration.network_connect_collector
                ),
                socket_connect_shutdown_bpf=configuration.network_connect_bpf,
                dns_collector=configuration.network_dns_collector,
                dns_bpf=configuration.network_dns_bpf,
                dns_subject=inputs.dns_subject,
                readiness_timeout_seconds=configuration.readiness_timeout_seconds,
                stop_timeout_seconds=configuration.stop_timeout_seconds,
                target_cgroup_id=subject.cgroup_id,
            ),
            system=self.network_system,
        )
