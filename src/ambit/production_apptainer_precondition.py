"""Live Apptainer invocation verification for the production release barrier."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Callable

from .apptainer_channel_qualification_binding import (
    apptainer_channel_configuration_v01,
)
from .production_runtime_subject_linux import (
    ProductionRuntimeSubjectLinuxError,
    observe_production_runtime_subject,
)
from .production_workload_release_coordinator import (
    ProductionPreconditionVerificationContext,
)
from .schemas.production_workload_barrier import derive_command_argv_sha256
from .schemas.production_channel_precondition import (
    ProductionChannelPreconditionArtifact,
    ProductionChannelPreconditionKind,
    ProductionChannelPreconditionReceipt,
)
from .schemas.production_runtime_subject import ProductionRuntimeSubject
from .schemas.sensor_bundle import SensorChannel


PRODUCTION_APPTAINER_ACTIVE_SCHEMA_V01 = (
    "ambit.production-apptainer-active/v0.1"
)
PRODUCTION_APPTAINER_LAUNCH_PLAN_SCHEMA_V01 = (
    "ambit.production-apptainer-launch-plan/v0.1"
)
_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_MAX_FILE_BYTES = 64 * 1024 * 1024
_MAX_EXTERNAL_BYTES = 128 * 1024 * 1024 * 1024
_MAX_PROC_BYTES = 16 * 1024 * 1024
_MAX_ANCESTORS = 64


class ProductionApptainerPreconditionError(ValueError):
    """Raised when a ready process is not the intended live invocation."""


@dataclass(frozen=True)
class _StableFileIdentity:
    device: int
    inode: int
    size_bytes: int
    modified_ns: int
    changed_ns: int
    sha256: str


def _positive(value: object, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ProductionApptainerPreconditionError(f"{field} is invalid")


def _absolute(value: object, field: str) -> Path:
    path = Path(value) if isinstance(value, (str, Path)) else None
    if (
        path is None
        or not path.is_absolute()
        or path == Path("/")
        or ".." in path.parts
        or str(path) != str(value)
    ):
        raise ProductionApptainerPreconditionError(f"{field} is invalid")
    return path


@dataclass(frozen=True)
class ProductionApptainerProcessObservation:
    """Stable identity of one process in the gate-to-launcher chain."""

    pid: int
    parent_pid: int
    process_start_ticks: int
    executable_sha256: str
    executable_target: str

    def __post_init__(self) -> None:
        _positive(self.pid, "process PID")
        _positive(self.parent_pid, "parent PID")
        _positive(self.process_start_ticks, "process start ticks")
        if (
            not isinstance(self.executable_sha256, str)
            or _DIGEST.fullmatch(self.executable_sha256) is None
        ):
            raise ProductionApptainerPreconditionError(
                "process executable digest is invalid"
            )
        _absolute(self.executable_target, "process executable target")


@dataclass(frozen=True)
class ProductionApptainerRuntimeObservation:
    """Stable gate ancestry and namespace evidence from the host kernel."""

    processes: tuple[ProductionApptainerProcessObservation, ...]
    gate_mount_namespace_inode: int
    launcher_mount_namespace_inode: int
    gate_mountinfo: bytes

    def __post_init__(self) -> None:
        if (
            not isinstance(self.processes, tuple)
            or not self.processes
            or len(self.processes) > _MAX_ANCESTORS
            or any(
                not isinstance(item, ProductionApptainerProcessObservation)
                for item in self.processes
            )
            or len({item.pid for item in self.processes}) != len(self.processes)
            or any(
                current.parent_pid != parent.pid
                for current, parent in zip(self.processes, self.processes[1:])
            )
        ):
            raise ProductionApptainerPreconditionError(
                "process ancestry chain is invalid"
            )
        _positive(self.gate_mount_namespace_inode, "gate mount namespace")
        _positive(self.launcher_mount_namespace_inode, "launcher mount namespace")
        if (
            not isinstance(self.gate_mountinfo, bytes)
            or not self.gate_mountinfo
            or len(self.gate_mountinfo) > _MAX_PROC_BYTES
        ):
            raise ProductionApptainerPreconditionError("gate mountinfo is invalid")


@dataclass(frozen=True)
class ProductionApptainerPreconditionActivation:
    """Trusted-launcher facts for one exact Apptainer process lifetime."""

    live_relative_path: str
    configuration_relative_path: str
    implementation_manifest_relative_path: str
    apptainer_path: Path
    apptainer_sha256: str
    sif_path: Path
    sif_sha256: str
    barrier_root: Path
    gate_path: Path
    gate_sha256: str
    launcher_pid: int
    launcher_process_start_ticks: int
    launch_argv: tuple[str, ...]
    runtime_options: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for field in (
            "live_relative_path",
            "configuration_relative_path",
            "implementation_manifest_relative_path",
        ):
            value = getattr(self, field)
            relative = PurePosixPath(value) if isinstance(value, str) else None
            if (
                relative is None
                or relative.is_absolute()
                or not relative.parts
                or ".." in relative.parts
                or relative.as_posix() != value
            ):
                raise ProductionApptainerPreconditionError(f"{field} is invalid")
        _absolute(self.apptainer_path, "Apptainer path")
        _absolute(self.sif_path, "SIF path")
        _absolute(self.barrier_root, "barrier root")
        _absolute(self.gate_path, "production gate path")
        for field in ("apptainer_sha256", "sif_sha256", "gate_sha256"):
            value = getattr(self, field)
            if not isinstance(value, str) or _DIGEST.fullmatch(value) is None:
                raise ProductionApptainerPreconditionError(f"{field} is invalid")
        _positive(self.launcher_pid, "launcher PID")
        _positive(self.launcher_process_start_ticks, "launcher start ticks")
        if (
            not isinstance(self.runtime_options, tuple)
            or any(
                not isinstance(item, str)
                or not item
                or "\0" in item
                or item == "--"
                for item in self.runtime_options
            )
        ):
            raise ProductionApptainerPreconditionError(
                "Apptainer runtime options are invalid"
            )
        launch_prefix = (
            str(self.apptainer_path),
            "exec",
            *self.runtime_options,
            str(self.sif_path),
        )
        gate_index = len(launch_prefix)
        if (
            not isinstance(self.launch_argv, tuple)
            or len(self.launch_argv) <= gate_index
            or any(not isinstance(item, str) or not item for item in self.launch_argv)
            or self.launch_argv[:gate_index] != launch_prefix
            or self.launch_argv[gate_index] != str(self.gate_path)
            or "--" not in self.launch_argv[gate_index + 1 :]
        ):
            raise ProductionApptainerPreconditionError("launch argv is invalid")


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
    ).encode("utf-8")


def _stable_bytes(
    path: Path,
    label: str,
    *,
    maximum_bytes: int = _MAX_FILE_BYTES,
) -> bytes:
    try:
        before = path.lstat()
        if (
            stat.S_ISLNK(before.st_mode)
            or not stat.S_ISREG(before.st_mode)
            or before.st_size < 1
            or before.st_size > maximum_bytes
        ):
            raise OSError("unsafe")
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        try:
            digest = bytearray()
            while True:
                block = os.read(descriptor, 1024 * 1024)
                if not block:
                    break
                digest.extend(block)
            after = os.fstat(descriptor)
        finally:
            os.close(descriptor)
    except OSError as exc:
        raise ProductionApptainerPreconditionError(
            f"{label} is unavailable or unsafe"
        ) from exc
    identity = lambda item: (
        item.st_dev,
        item.st_ino,
        item.st_size,
        item.st_mtime_ns,
        item.st_ctime_ns,
    )
    payload = bytes(digest)
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise ProductionApptainerPreconditionError(f"{label} changed while read")
    return payload


def _stable_file_identity(path: Path, label: str) -> _StableFileIdentity:
    digest = hashlib.sha256()
    try:
        before = path.lstat()
        if (
            stat.S_ISLNK(before.st_mode)
            or not stat.S_ISREG(before.st_mode)
            or before.st_size < 1
            or before.st_size > _MAX_EXTERNAL_BYTES
        ):
            raise OSError("unsafe")
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        try:
            for block in iter(lambda: os.read(descriptor, 1024 * 1024), b""):
                digest.update(block)
            after = os.fstat(descriptor)
        finally:
            os.close(descriptor)
    except OSError as exc:
        raise ProductionApptainerPreconditionError(
            f"{label} is unavailable or unsafe"
        ) from exc
    before_identity = (
        before.st_dev,
        before.st_ino,
        before.st_size,
        before.st_mtime_ns,
        before.st_ctime_ns,
    )
    after_identity = (
        after.st_dev,
        after.st_ino,
        after.st_size,
        after.st_mtime_ns,
        after.st_ctime_ns,
    )
    if before_identity != after_identity:
        raise ProductionApptainerPreconditionError(f"{label} changed while read")
    return _StableFileIdentity(*before_identity, digest.hexdigest())


def _proc_bytes(path: Path, label: str) -> bytes:
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY | getattr(os, "O_CLOEXEC", 0),
        )
        try:
            before = os.fstat(descriptor)
            payload = bytearray()
            while True:
                block = os.read(descriptor, 65536)
                if not block:
                    break
                payload.extend(block)
                if len(payload) > _MAX_PROC_BYTES:
                    raise OSError("too large")
            after = os.fstat(descriptor)
        finally:
            os.close(descriptor)
    except OSError as exc:
        raise ProductionApptainerPreconditionError(
            f"{label} is unavailable"
        ) from exc
    if (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino):
        raise ProductionApptainerPreconditionError(f"{label} changed while read")
    return bytes(payload)


def _stat_identity(payload: bytes, expected_pid: int) -> tuple[int, int]:
    try:
        text = payload.decode("ascii").strip()
        closing = text.rindex(")")
        if int(text[: text.index("(")].strip()) != expected_pid:
            raise ValueError("pid")
        fields = text[closing + 1 :].strip().split()
        parent_pid = int(fields[1])
        start_ticks = int(fields[19])
    except (IndexError, UnicodeDecodeError, ValueError) as exc:
        raise ProductionApptainerPreconditionError(
            "process stat is invalid"
        ) from exc
    _positive(parent_pid, "parent PID")
    _positive(start_ticks, "process start ticks")
    return parent_pid, start_ticks


def _process_executable(path: Path) -> tuple[str, str]:
    try:
        raw_target = os.readlink(path)
        target = (
            raw_target.decode("utf-8")
            if isinstance(raw_target, bytes)
            else raw_target
        )
    except (OSError, UnicodeDecodeError) as exc:
        raise ProductionApptainerPreconditionError(
            "process executable target is unavailable"
        ) from exc
    if target.endswith(" (deleted)"):
        raise ProductionApptainerPreconditionError("process executable was deleted")
    _absolute(target, "process executable target")
    digest = hashlib.sha256()
    try:
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_CLOEXEC", 0))
        try:
            before = os.fstat(descriptor)
            for block in iter(lambda: os.read(descriptor, 1024 * 1024), b""):
                digest.update(block)
            after = os.fstat(descriptor)
        finally:
            os.close(descriptor)
    except OSError as exc:
        raise ProductionApptainerPreconditionError(
            "process executable is unavailable"
        ) from exc
    if (
        not stat.S_ISREG(before.st_mode)
        or (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
        != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
    ):
        raise ProductionApptainerPreconditionError(
            "process executable changed while read"
        )
    return target, digest.hexdigest()


def _namespace_inode(path: Path) -> int:
    try:
        target = os.readlink(path)
        match = re.fullmatch(r"mnt:\[([1-9][0-9]*)\]", target)
    except OSError as exc:
        raise ProductionApptainerPreconditionError(
            "mount namespace is unavailable"
        ) from exc
    if match is None:
        raise ProductionApptainerPreconditionError("mount namespace is invalid")
    return int(match.group(1))


def observe_production_apptainer_runtime(
    subject: ProductionRuntimeSubject,
    launcher_pid: int,
    launcher_process_start_ticks: int,
    *,
    proc_root: Path = Path("/proc"),
    cgroup_root: Path = Path("/sys/fs/cgroup"),
    boot_id_path: Path = Path("/proc/sys/kernel/random/boot_id"),
) -> ProductionApptainerRuntimeObservation:
    """Observe a stable gate-to-launcher chain and its mount boundary."""

    try:
        reobserved = observe_production_runtime_subject(
            run_id=subject.run_id,
            cluster_name=subject.cluster_name,
            job_id=subject.job_id,
            step_id=subject.step_id,
            node_name=subject.node_name,
            pid=subject.pid,
            expected_cgroup_id=subject.cgroup_id,
            proc_root=proc_root,
            cgroup_root=cgroup_root,
            boot_id_path=boot_id_path,
        )
    except ProductionRuntimeSubjectLinuxError as exc:
        raise ProductionApptainerPreconditionError(
            "ready subject cannot be reobserved"
        ) from exc
    if reobserved != subject:
        raise ProductionApptainerPreconditionError(
            "ready subject changed before invocation observation"
        )
    processes: list[ProductionApptainerProcessObservation] = []
    pid = subject.pid
    for _ in range(_MAX_ANCESTORS):
        process = Path(proc_root) / str(pid)
        before = _proc_bytes(process / "stat", "process stat")
        parent_pid, start_ticks = _stat_identity(before, pid)
        target, executable_sha256 = _process_executable(process / "exe")
        after = _proc_bytes(process / "stat", "process stat")
        if before != after:
            raise ProductionApptainerPreconditionError(
                "process ancestry changed during observation"
            )
        processes.append(
            ProductionApptainerProcessObservation(
                pid=pid,
                parent_pid=parent_pid,
                process_start_ticks=start_ticks,
                executable_sha256=executable_sha256,
                executable_target=target,
            )
        )
        if pid == launcher_pid:
            break
        pid = parent_pid
    else:
        raise ProductionApptainerPreconditionError(
            "launcher is outside bounded process ancestry"
        )
    if (
        processes[-1].pid != launcher_pid
        or processes[-1].process_start_ticks != launcher_process_start_ticks
    ):
        raise ProductionApptainerPreconditionError(
            "launcher process lifetime disagrees"
        )
    return ProductionApptainerRuntimeObservation(
        processes=tuple(processes),
        gate_mount_namespace_inode=_namespace_inode(
            Path(proc_root) / str(subject.pid) / "ns" / "mnt"
        ),
        launcher_mount_namespace_inode=_namespace_inode(
            Path(proc_root) / str(launcher_pid) / "ns" / "mnt"
        ),
        gate_mountinfo=_proc_bytes(
            Path(proc_root) / str(subject.pid) / "mountinfo",
            "gate mountinfo",
        ),
    )


RuntimeObserver = Callable[
    [ProductionRuntimeSubject, int, int],
    ProductionApptainerRuntimeObservation,
]


def _launch_option(argv: tuple[str, ...], name: str) -> str:
    separator = argv.index("--", 4)
    indexes = tuple(
        index for index, value in enumerate(argv[4:separator], start=4)
        if value == name
    )
    if len(indexes) != 1 or indexes[0] + 1 >= separator:
        raise ProductionApptainerPreconditionError(
            f"launch option {name} is missing or ambiguous"
        )
    return argv[indexes[0] + 1]


def _relative_file(root: Path, relative_path: str) -> Path:
    current = root
    parts = PurePosixPath(relative_path).parts
    for part in parts[:-1]:
        current /= part
        try:
            metadata = current.lstat()
        except OSError as exc:
            raise ProductionApptainerPreconditionError(
                "Apptainer control path is unavailable"
            ) from exc
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
            raise ProductionApptainerPreconditionError(
                "Apptainer control path is unsafe"
            )
    return root.joinpath(*parts)


def _create_private_directory(root: Path, relative_path: str) -> Path:
    current = root
    parts = PurePosixPath(relative_path).parts
    for index, part in enumerate(parts):
        current /= part
        final = index == len(parts) - 1
        try:
            metadata = current.lstat()
        except FileNotFoundError:
            current.mkdir(mode=0o700)
            metadata = current.lstat()
        except OSError as exc:
            raise ProductionApptainerPreconditionError(
                "live Apptainer path is unavailable"
            ) from exc
        else:
            if final:
                raise ProductionApptainerPreconditionError(
                    "live Apptainer directory already exists"
                )
        if (
            stat.S_ISLNK(metadata.st_mode)
            or not stat.S_ISDIR(metadata.st_mode)
            or stat.S_IMODE(metadata.st_mode) != 0o700
        ):
            raise ProductionApptainerPreconditionError(
                "live Apptainer path is unsafe"
            )
    return current


def _write_once(path: Path, payload: bytes) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0),
        0o600,
    )
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(descriptor)


def _implementation(payload: bytes, expected_sha256: str) -> None:
    if hashlib.sha256(payload).hexdigest() != expected_sha256:
        raise ProductionApptainerPreconditionError(
            "Apptainer implementation disagrees with compatibility epoch"
        )
    try:
        document = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProductionApptainerPreconditionError(
            "Apptainer implementation is invalid"
        ) from exc
    components = document.get("components") if isinstance(document, dict) else None
    if (
        not isinstance(document, dict)
        or set(document) != {"schema_version", "identity", "components"}
        or _canonical(document) != payload
        or not isinstance(document["schema_version"], str)
        or not document["schema_version"]
        or not isinstance(document["identity"], dict)
        or set(document["identity"]) != {"identifier", "version"}
        or any(
            not isinstance(document["identity"][field], str)
            or not document["identity"][field]
            for field in ("identifier", "version")
        )
        or not isinstance(components, list)
        or not components
        or any(
            not isinstance(item, dict)
            or set(item) != {"role", "sha256"}
            or not isinstance(item["role"], str)
            or not item["role"]
            or not isinstance(item["sha256"], str)
            or _DIGEST.fullmatch(item["sha256"]) is None
            for item in components
        )
        or "capture-materializer" not in {item["role"] for item in components}
        or len({item["role"] for item in components}) != len(components)
    ):
        raise ProductionApptainerPreconditionError(
            "Apptainer implementation is invalid"
        )


@dataclass(frozen=True)
class ProductionApptainerPreconditionVerifier:
    """Verify the exact live Apptainer invocation that owns the ready gate."""

    activation: ProductionApptainerPreconditionActivation
    implementation_sha256: str
    observer: RuntimeObserver = observe_production_apptainer_runtime
    clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)
    channel: SensorChannel = SensorChannel.APPTAINER

    def __post_init__(self) -> None:
        if (
            not isinstance(self.activation, ProductionApptainerPreconditionActivation)
            or not isinstance(self.implementation_sha256, str)
            or _DIGEST.fullmatch(self.implementation_sha256) is None
            or not callable(self.observer)
            or not callable(self.clock)
        ):
            raise ProductionApptainerPreconditionError(
                "Apptainer verifier is invalid"
            )

    def verify(
        self, context: ProductionPreconditionVerificationContext
    ) -> ProductionChannelPreconditionReceipt:
        activation = self.activation
        admitted = context.compatibility_manifest.channel_by_name[self.channel]
        configuration_path = _relative_file(
            context.coordination_root, activation.configuration_relative_path
        )
        implementation_path = _relative_file(
            context.coordination_root,
            activation.implementation_manifest_relative_path,
        )
        configuration = _stable_bytes(configuration_path, "Apptainer configuration")
        implementation = _stable_bytes(
            implementation_path, "Apptainer implementation"
        )
        if (
            configuration != apptainer_channel_configuration_v01()
            or hashlib.sha256(configuration).hexdigest()
            != admitted.configuration_sha256
        ):
            raise ProductionApptainerPreconditionError(
                "Apptainer configuration disagrees with compatibility epoch"
            )
        _implementation(implementation, admitted.implementation_sha256)
        apptainer_before = _stable_file_identity(
            activation.apptainer_path, "Apptainer"
        )
        sif_before = _stable_file_identity(activation.sif_path, "SIF")
        if (
            apptainer_before.sha256 != activation.apptainer_sha256
        ):
            raise ProductionApptainerPreconditionError(
                "Apptainer executable identity disagrees"
            )
        if (
            sif_before.sha256 != activation.sif_sha256
            or activation.sif_sha256 != context.ready.sif_sha256
        ):
            raise ProductionApptainerPreconditionError("SIF identity disagrees")
        gate_index = 3 + len(activation.runtime_options)
        separator = activation.launch_argv.index("--", gate_index + 1)
        released_command = activation.launch_argv[separator + 1 :]
        if (
            not released_command
            or derive_command_argv_sha256(released_command)
            != context.ready.command_argv_sha256
            or _launch_option(activation.launch_argv, "--coordination-root")
            != str(activation.barrier_root)
            or _launch_option(activation.launch_argv, "--run-id")
            != context.ready.run_id
            or _launch_option(activation.launch_argv, "--nonce")
            != context.ready.nonce
            or _launch_option(activation.launch_argv, "--cluster-name")
            != context.ready.subject.cluster_name
            or _launch_option(activation.launch_argv, "--sif-path")
            != str(activation.sif_path)
            or _launch_option(activation.launch_argv, "--sif-sha256")
            != activation.sif_sha256
        ):
            raise ProductionApptainerPreconditionError(
                "launch argv disagrees with workload readiness"
            )
        try:
            observed = self.observer(
                context.ready.subject,
                activation.launcher_pid,
                activation.launcher_process_start_ticks,
            )
        except ProductionApptainerPreconditionError:
            raise
        except Exception as exc:
            raise ProductionApptainerPreconditionError(
                "live Apptainer observation failed"
            ) from exc
        gate = observed.processes[0]
        launcher = observed.processes[-1]
        subject = context.ready.subject
        if (
            gate.pid != subject.pid
            or gate.process_start_ticks != subject.process_start_ticks
            or gate.executable_sha256 != subject.executable_sha256
            or gate.executable_sha256 != activation.gate_sha256
            or gate.executable_target != str(activation.gate_path)
        ):
            raise ProductionApptainerPreconditionError(
                "ready gate process identity disagrees"
            )
        if (
            launcher.pid != activation.launcher_pid
            or launcher.process_start_ticks
            != activation.launcher_process_start_ticks
        ):
            raise ProductionApptainerPreconditionError(
                "launcher process lifetime disagrees"
            )
        if (
            observed.gate_mount_namespace_inode
            == observed.launcher_mount_namespace_inode
        ):
            raise ProductionApptainerPreconditionError(
                "gate did not enter a distinct mount namespace"
            )
        apptainer_after = _stable_file_identity(
            activation.apptainer_path, "Apptainer"
        )
        sif_after = _stable_file_identity(activation.sif_path, "SIF")
        if apptainer_after != apptainer_before:
            raise ProductionApptainerPreconditionError(
                "Apptainer executable changed during observation"
            )
        if sif_after != sif_before:
            raise ProductionApptainerPreconditionError(
                "SIF changed during observation"
            )
        now = self.clock()
        if (
            not isinstance(now, datetime)
            or now.tzinfo is None
            or now.utcoffset() != timezone.utc.utcoffset(now)
            or now < context.ready.created_at_utc
        ):
            raise ProductionApptainerPreconditionError(
                "Apptainer observation is outside the release interval"
            )
        live = _create_private_directory(
            context.coordination_root, activation.live_relative_path
        )
        launch_plan = _canonical(
            {
                "schema_version": PRODUCTION_APPTAINER_LAUNCH_PLAN_SCHEMA_V01,
                "run_id": context.ready.run_id,
                "launcher_pid": activation.launcher_pid,
                "launcher_process_start_ticks": (
                    activation.launcher_process_start_ticks
                ),
                "apptainer_path": str(activation.apptainer_path),
                "apptainer_sha256": activation.apptainer_sha256,
                "sif_path": str(activation.sif_path),
                "sif_sha256": activation.sif_sha256,
                "gate_path": str(activation.gate_path),
                "gate_sha256": activation.gate_sha256,
                "runtime_options": list(activation.runtime_options),
                "launch_argv": list(activation.launch_argv),
            }
        )
        active = _canonical(
            {
                "schema_version": PRODUCTION_APPTAINER_ACTIVE_SCHEMA_V01,
                "run_id": context.ready.run_id,
                "subject_sha256": context.subject_sha256,
                "cluster_name": subject.cluster_name,
                "job_id": subject.job_id,
                "step_id": subject.step_id,
                "node_name": subject.node_name,
                "gate_pid": subject.pid,
                "launcher_pid": activation.launcher_pid,
                "gate_mount_namespace_inode": (
                    observed.gate_mount_namespace_inode
                ),
                "launcher_mount_namespace_inode": (
                    observed.launcher_mount_namespace_inode
                ),
                "mountinfo_sha256": hashlib.sha256(
                    observed.gate_mountinfo
                ).hexdigest(),
                "processes": [
                    {
                        "pid": item.pid,
                        "parent_pid": item.parent_pid,
                        "process_start_ticks": item.process_start_ticks,
                        "executable_sha256": item.executable_sha256,
                        "executable_target": item.executable_target,
                    }
                    for item in observed.processes
                ],
                "observed_at_utc": now.isoformat().replace("+00:00", "Z"),
            }
        )
        payloads = {
            "active-observation.json": active,
            "gate-mountinfo.txt": observed.gate_mountinfo,
            "launch-plan.json": launch_plan,
        }
        for name, payload in payloads.items():
            _write_once(live / name, payload)
        artifacts = [
            ProductionChannelPreconditionArtifact(
                artifact_id=f"apptainer-live-{index:02d}",
                relative_path=f"{activation.live_relative_path}/{name}",
                size_bytes=len(payload),
                sha256=hashlib.sha256(payload).hexdigest(),
            )
            for index, (name, payload) in enumerate(sorted(payloads.items()), start=1)
        ]
        for artifact_id, relative, payload in (
            (
                "apptainer-configuration",
                activation.configuration_relative_path,
                configuration,
            ),
            (
                "apptainer-implementation",
                activation.implementation_manifest_relative_path,
                implementation,
            ),
        ):
            artifacts.append(
                ProductionChannelPreconditionArtifact(
                    artifact_id=artifact_id,
                    relative_path=relative,
                    size_bytes=len(payload),
                    sha256=hashlib.sha256(payload).hexdigest(),
                )
            )
        return ProductionChannelPreconditionReceipt(
            run_id=context.ready.run_id,
            created_at_utc=now,
            channel=self.channel,
            kind=ProductionChannelPreconditionKind.INVOCATION_OBSERVED,
            subject_sha256=context.subject_sha256,
            compatibility_epoch_id=context.compatibility_manifest.compatibility_epoch_id,
            compatibility_manifest_sha256=context.compatibility_manifest_sha256,
            channel_implementation_sha256=admitted.implementation_sha256,
            channel_configuration_sha256=admitted.configuration_sha256,
            qualification_evidence_sha256=admitted.qualification_evidence_sha256,
            verifier_implementation_sha256=self.implementation_sha256,
            artifacts=tuple(artifacts),
        )
