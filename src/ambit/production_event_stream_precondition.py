"""Live pre-release verification for production event-stream channels."""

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

from .production_workload_release_coordinator import (
    ProductionPreconditionVerificationContext,
)
from .schemas.production_channel_precondition import (
    ProductionChannelPreconditionArtifact,
    ProductionChannelPreconditionKind,
    ProductionChannelPreconditionReceipt,
)
from .schemas.sensor_bundle import SensorChannel


PRODUCTION_EVENT_STREAM_ACTIVE_SCHEMA_V01 = (
    "ambit.production-event-stream-active/v0.1"
)

_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_ROLE = re.compile(r"^[a-z0-9][a-z0-9-]{0,127}$")
_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_MAX_FILE_BYTES = 16 * 1024 * 1024
_CHANNEL_ROLES = {
    SensorChannel.PROCESS_LIFECYCLE: ("collector",),
    SensorChannel.FILESYSTEM: ("collector",),
    SensorChannel.NETWORK_SERVICE: (
        "socket-lifecycle-transfer-collector",
        "socket-connect-shutdown-collector",
        "dns-collector",
    ),
}
_IMPLEMENTATION_ROLE = {
    SensorChannel.PROCESS_LIFECYCLE: {"collector": "collector"},
    SensorChannel.FILESYSTEM: {"collector": "collector"},
    SensorChannel.NETWORK_SERVICE: {
        "socket-lifecycle-transfer-collector": "lifecycle-collector",
        "socket-connect-shutdown-collector": "connect-collector",
        "dns-collector": "dns-collector",
    },
}
_PROVENANCE_SCHEMA = {
    SensorChannel.PROCESS_LIFECYCLE: (
        "ambit.process-channel-runtime-provenance/v0.1"
    ),
    SensorChannel.FILESYSTEM: (
        "ambit.filesystem-channel-runtime-provenance/v0.1"
    ),
    SensorChannel.NETWORK_SERVICE: (
        "ambit.network-channel-runtime-provenance/v0.1"
    ),
}
_SCOPE_MATCH = {
    SensorChannel.PROCESS_LIFECYCLE: "target_and_descendants",
    SensorChannel.FILESYSTEM: "target_and_descendants",
    SensorChannel.NETWORK_SERVICE: "exact",
}


class ProductionEventStreamPreconditionError(ValueError):
    """Raised when a live event-stream precondition cannot be established."""


def _positive(value: object, field: str, maximum: int = (1 << 64) - 1) -> None:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value < 1
        or value > maximum
    ):
        raise ProductionEventStreamPreconditionError(f"{field} is invalid")


@dataclass(frozen=True)
class ProductionEventStreamCollector:
    """Frozen lifetime and executable identity of one ready collector."""

    role: str
    pid: int
    process_start_ticks: int
    executable_sha256: str

    def __post_init__(self) -> None:
        if not isinstance(self.role, str) or _ROLE.fullmatch(self.role) is None:
            raise ProductionEventStreamPreconditionError("collector role is invalid")
        _positive(self.pid, "collector PID", (1 << 32) - 1)
        _positive(self.process_start_ticks, "collector start ticks")
        if (
            not isinstance(self.executable_sha256, str)
            or _DIGEST.fullmatch(self.executable_sha256) is None
        ):
            raise ProductionEventStreamPreconditionError(
                "collector executable digest is invalid"
            )


@dataclass(frozen=True)
class ProductionEventStreamActivation:
    """Ready runtime session inputs owned by the production launcher."""

    run_id: str
    channel: SensorChannel
    target_cgroup_path: Path
    target_cgroup_id: int
    runtime_provenance_relative_path: str
    implementation_manifest_relative_path: str
    collectors: tuple[ProductionEventStreamCollector, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.run_id, str) or _RUN_ID.fullmatch(self.run_id) is None:
            raise ProductionEventStreamPreconditionError("run ID is invalid")
        if self.channel not in _CHANNEL_ROLES:
            raise ProductionEventStreamPreconditionError(
                "channel is not an event-stream channel"
            )
        if (
            not isinstance(self.target_cgroup_path, Path)
            or not self.target_cgroup_path.is_absolute()
            or self.target_cgroup_path == Path("/")
            or ".." in self.target_cgroup_path.parts
        ):
            raise ProductionEventStreamPreconditionError(
                "target cgroup path is invalid"
            )
        _positive(self.target_cgroup_id, "target cgroup ID")
        for field in (
            "runtime_provenance_relative_path",
            "implementation_manifest_relative_path",
        ):
            value = getattr(self, field)
            relative = PurePosixPath(value) if isinstance(value, str) else None
            if (
                relative is None
                or relative.is_absolute()
                or ".." in relative.parts
                or relative.as_posix() != value
            ):
                raise ProductionEventStreamPreconditionError(
                    f"{field} is invalid"
                )
        if (
            not isinstance(self.collectors, tuple)
            or tuple(item.role for item in self.collectors)
            != _CHANNEL_ROLES[self.channel]
        ):
            raise ProductionEventStreamPreconditionError(
                "collector roles disagree with channel"
            )


ProcessObserver = Callable[[int], tuple[int, str]]
CgroupObserver = Callable[[Path], int]


def _stable_bytes(
    path: Path,
    label: str,
    *,
    permit_virtual_size: bool = False,
) -> bytes:
    try:
        before = path.lstat()
        if (
            stat.S_ISLNK(before.st_mode)
            or not stat.S_ISREG(before.st_mode)
            or (not permit_virtual_size and before.st_size < 1)
            or before.st_size > _MAX_FILE_BYTES
        ):
            raise OSError("unsafe")
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        try:
            payload = b"".join(iter(lambda: os.read(descriptor, 65536), b""))
            after = os.fstat(descriptor)
        finally:
            os.close(descriptor)
    except OSError as exc:
        raise ProductionEventStreamPreconditionError(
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
    if (
        before_identity != after_identity
        or (not permit_virtual_size and len(payload) != before.st_size)
        or (permit_virtual_size and not payload)
    ):
        raise ProductionEventStreamPreconditionError(f"{label} changed while read")
    return payload


def _relative_file(root: Path, relative_path: str) -> Path:
    current = root
    parts = PurePosixPath(relative_path).parts
    for part in parts[:-1]:
        current = current / part
        try:
            metadata = current.lstat()
        except OSError as exc:
            raise ProductionEventStreamPreconditionError(
                "runtime provenance path is unavailable"
            ) from exc
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
            raise ProductionEventStreamPreconditionError(
                "runtime provenance path is unsafe"
            )
    return root.joinpath(*parts)


def _process_start_ticks(proc_root: Path, pid: int) -> int:
    # procfs virtual files can declare size zero despite readable contents.  The
    # stable descriptor, non-empty payload, and repeated start-tick observation
    # still reject disappearance, replacement, and PID reuse.
    payload = _stable_bytes(
        proc_root / str(pid) / "stat",
        "collector stat",
        permit_virtual_size=True,
    )
    try:
        text = payload.decode("ascii")
        fields = text[text.rindex(") ") + 2 :].split()
        value = int(fields[19])
    except (UnicodeDecodeError, ValueError, IndexError) as exc:
        raise ProductionEventStreamPreconditionError(
            "collector stat is invalid"
        ) from exc
    _positive(value, "collector start ticks")
    return value


def _executable_digest(proc_root: Path, pid: int) -> str:
    path = proc_root / str(pid) / "exe"
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_CLOEXEC", 0),
        )
        digest = hashlib.sha256()
        try:
            for block in iter(lambda: os.read(descriptor, 1024 * 1024), b""):
                digest.update(block)
            metadata = os.fstat(descriptor)
        finally:
            os.close(descriptor)
    except OSError as exc:
        raise ProductionEventStreamPreconditionError(
            "collector executable is unavailable"
        ) from exc
    if not stat.S_ISREG(metadata.st_mode):
        raise ProductionEventStreamPreconditionError(
            "collector executable is invalid"
        )
    return digest.hexdigest()


def observe_linux_collector_process(
    pid: int,
    *,
    proc_root: Path = Path("/proc"),
) -> tuple[int, str]:
    """Observe one live collector lifetime and opened executable stably."""

    before = _process_start_ticks(proc_root, pid)
    executable_sha256 = _executable_digest(proc_root, pid)
    after = _process_start_ticks(proc_root, pid)
    if before != after:
        raise ProductionEventStreamPreconditionError(
            "collector identity changed while observed"
        )
    return before, executable_sha256


def observe_linux_cgroup_id(path: Path) -> int:
    """Read the cgroup-v2 kernfs identity used by the admitted collectors."""

    try:
        metadata = path.lstat()
    except OSError as exc:
        raise ProductionEventStreamPreconditionError(
            "target cgroup is unavailable"
        ) from exc
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
        raise ProductionEventStreamPreconditionError("target cgroup is unsafe")
    return metadata.st_ino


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


def _provenance(
    payload: bytes,
    activation: ProductionEventStreamActivation,
) -> None:
    try:
        document = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProductionEventStreamPreconditionError(
            "runtime provenance is invalid"
        ) from exc
    expected_fields = {
        "schema_version",
        "run_id",
        "scope",
        "inputs",
        (
            "dns_subject"
            if activation.channel is SensorChannel.NETWORK_SERVICE
            else "configuration"
        ),
    }
    if (
        not isinstance(document, dict)
        or set(document) != expected_fields
        or _canonical(document) != payload
        or document["schema_version"] != _PROVENANCE_SCHEMA[activation.channel]
        or document["run_id"] != activation.run_id
        or not isinstance(document["scope"], dict)
        or document["scope"]
        != {
            "match": _SCOPE_MATCH[activation.channel],
            "target_cgroup_id": activation.target_cgroup_id,
            "target_cgroup_path": str(activation.target_cgroup_path),
        }
        or not isinstance(document["inputs"], list)
    ):
        raise ProductionEventStreamPreconditionError(
            "runtime provenance disagrees"
        )
    inputs: dict[str, str] = {}
    for item in document["inputs"]:
        if (
            not isinstance(item, dict)
            or set(item) != {"role", "path", "sha256"}
            or not isinstance(item["role"], str)
            or not isinstance(item["path"], str)
            or not isinstance(item["sha256"], str)
            or _DIGEST.fullmatch(item["sha256"]) is None
            or item["role"] in inputs
        ):
            raise ProductionEventStreamPreconditionError(
                "runtime provenance inputs are invalid"
            )
        inputs[item["role"]] = item["sha256"]
    if any(
        inputs.get(collector.role) != collector.executable_sha256
        for collector in activation.collectors
    ):
        raise ProductionEventStreamPreconditionError(
            "runtime provenance collector identity disagrees"
        )


def _implementation(
    payload: bytes,
    activation: ProductionEventStreamActivation,
    expected_sha256: str,
) -> None:
    if hashlib.sha256(payload).hexdigest() != expected_sha256:
        raise ProductionEventStreamPreconditionError(
            "implementation manifest disagrees with compatibility epoch"
        )
    try:
        document = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProductionEventStreamPreconditionError(
            "implementation manifest is invalid"
        ) from exc
    if (
        not isinstance(document, dict)
        or set(document) != {"schema_version", "identity", "components"}
        or _canonical(document) != payload
        or not isinstance(document["schema_version"], str)
        or not isinstance(document["identity"], dict)
        or set(document["identity"]) != {"identifier", "version"}
        or not isinstance(document["identity"]["identifier"], str)
        or not document["identity"]["identifier"]
        or not isinstance(document["identity"]["version"], str)
        or not document["identity"]["version"]
        or not isinstance(document["components"], list)
    ):
        raise ProductionEventStreamPreconditionError(
            "implementation manifest is invalid"
        )
    components: dict[str, str] = {}
    for item in document["components"]:
        if (
            not isinstance(item, dict)
            or set(item) != {"role", "sha256"}
            or not isinstance(item["role"], str)
            or not isinstance(item["sha256"], str)
            or _DIGEST.fullmatch(item["sha256"]) is None
            or item["role"] in components
        ):
            raise ProductionEventStreamPreconditionError(
                "implementation manifest components are invalid"
            )
        components[item["role"]] = item["sha256"]
    if any(
        components.get(_IMPLEMENTATION_ROLE[activation.channel][collector.role])
        != collector.executable_sha256
        for collector in activation.collectors
    ):
        raise ProductionEventStreamPreconditionError(
            "live collector is not the admitted implementation"
        )


def _publish(path: Path, payload: bytes) -> None:
    try:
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
    except OSError as exc:
        path.unlink(missing_ok=True)
        raise ProductionEventStreamPreconditionError(
            "cannot publish active event-stream evidence"
        ) from exc


class ProductionEventStreamPreconditionVerifier:
    """Concrete verifier for one ready process/filesystem/network runtime."""

    def __init__(
        self,
        *,
        activation: ProductionEventStreamActivation,
        implementation_sha256: str,
        process_observer: ProcessObserver = observe_linux_collector_process,
        cgroup_observer: CgroupObserver = observe_linux_cgroup_id,
        clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> None:
        if (
            not isinstance(implementation_sha256, str)
            or _DIGEST.fullmatch(implementation_sha256) is None
        ):
            raise ProductionEventStreamPreconditionError(
                "verifier implementation digest is invalid"
            )
        self.activation = activation
        self.channel = activation.channel
        self.implementation_sha256 = implementation_sha256
        self._process_observer = process_observer
        self._cgroup_observer = cgroup_observer
        self._clock = clock

    def verify(
        self,
        context: ProductionPreconditionVerificationContext,
    ) -> ProductionChannelPreconditionReceipt:
        activation = self.activation
        subject = context.ready.subject
        expected_cgroup_path = Path("/sys/fs/cgroup") / subject.cgroup_path.lstrip(
            "/"
        )
        if (
            activation.run_id != context.ready.run_id
            or activation.target_cgroup_path != expected_cgroup_path
            or activation.target_cgroup_id != subject.cgroup_id
            or self._cgroup_observer(activation.target_cgroup_path)
            != activation.target_cgroup_id
        ):
            raise ProductionEventStreamPreconditionError(
                "event-stream scope disagrees with runtime subject"
            )
        for collector in activation.collectors:
            if self._process_observer(collector.pid) != (
                collector.process_start_ticks,
                collector.executable_sha256,
            ):
                raise ProductionEventStreamPreconditionError(
                    "collector identity disagrees"
                )
        provenance_path = _relative_file(
            context.coordination_root,
            activation.runtime_provenance_relative_path,
        )
        provenance_payload = _stable_bytes(
            provenance_path,
            "runtime provenance",
        )
        _provenance(provenance_payload, activation)
        implementation_path = _relative_file(
            context.coordination_root,
            activation.implementation_manifest_relative_path,
        )
        implementation_payload = _stable_bytes(
            implementation_path,
            "implementation manifest",
        )
        admitted = context.compatibility_manifest.channel_by_name[self.channel]
        _implementation(
            implementation_payload,
            activation,
            admitted.implementation_sha256,
        )
        now = self._clock()
        if (
            not isinstance(now, datetime)
            or now.tzinfo is None
            or now.utcoffset() != timezone.utc.utcoffset(now)
        ):
            raise ProductionEventStreamPreconditionError("clock must return UTC")
        active_payload = _canonical(
            {
                "schema_version": PRODUCTION_EVENT_STREAM_ACTIVE_SCHEMA_V01,
                "run_id": activation.run_id,
                "created_at_utc": now.isoformat(
                    timespec="microseconds"
                ).replace("+00:00", "Z"),
                "channel": activation.channel.value,
                "subject_sha256": context.subject_sha256,
                "target_cgroup_path": str(activation.target_cgroup_path),
                "target_cgroup_id": activation.target_cgroup_id,
                "runtime_provenance_sha256": hashlib.sha256(
                    provenance_payload
                ).hexdigest(),
                "collectors": [
                    {
                        "role": item.role,
                        "pid": item.pid,
                        "process_start_ticks": item.process_start_ticks,
                        "executable_sha256": item.executable_sha256,
                    }
                    for item in activation.collectors
                ],
            }
        )
        live_root = context.coordination_root / "live"
        channel_root = live_root / activation.channel.value
        try:
            if not live_root.exists():
                live_root.mkdir(mode=0o700)
            live_metadata = live_root.lstat()
            if (
                stat.S_ISLNK(live_metadata.st_mode)
                or not stat.S_ISDIR(live_metadata.st_mode)
                or stat.S_IMODE(live_metadata.st_mode) != 0o700
            ):
                raise OSError("unsafe live directory")
            channel_root.mkdir(mode=0o700)
            channel_root.chmod(0o700)
        except OSError as exc:
            raise ProductionEventStreamPreconditionError(
                "cannot create active event-stream evidence directory"
            ) from exc
        active_path = channel_root / "active.json"
        _publish(active_path, active_payload)
        artifacts = (
            ProductionChannelPreconditionArtifact(
                artifact_id=f"{self.channel.value}-active",
                relative_path=f"live/{self.channel.value}/active.json",
                size_bytes=len(active_payload),
                sha256=hashlib.sha256(active_payload).hexdigest(),
            ),
            ProductionChannelPreconditionArtifact(
                artifact_id=f"{self.channel.value}-implementation",
                relative_path=activation.implementation_manifest_relative_path,
                size_bytes=len(implementation_payload),
                sha256=hashlib.sha256(implementation_payload).hexdigest(),
            ),
            ProductionChannelPreconditionArtifact(
                artifact_id=f"{self.channel.value}-runtime-provenance",
                relative_path=activation.runtime_provenance_relative_path,
                size_bytes=len(provenance_payload),
                sha256=hashlib.sha256(provenance_payload).hexdigest(),
            ),
        )
        return ProductionChannelPreconditionReceipt(
            run_id=context.ready.run_id,
            created_at_utc=now,
            channel=self.channel,
            kind=ProductionChannelPreconditionKind.EVENT_STREAM_READY,
            subject_sha256=context.subject_sha256,
            compatibility_epoch_id=(
                context.compatibility_manifest.compatibility_epoch_id
            ),
            compatibility_manifest_sha256=(
                context.compatibility_manifest_sha256
            ),
            channel_implementation_sha256=admitted.implementation_sha256,
            channel_configuration_sha256=admitted.configuration_sha256,
            qualification_evidence_sha256=(
                admitted.qualification_evidence_sha256
            ),
            verifier_implementation_sha256=self.implementation_sha256,
            artifacts=artifacts,
        )
