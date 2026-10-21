"""Verified bridge from an ordinary-user Slurm step to a root coordinator."""

from __future__ import annotations

import json
import os
import re
import socket
import stat
import time
import uuid
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Mapping, Protocol


PRODUCTION_SLURM_STEP_HOLDER_SCHEMA_V01 = (
    "ambit.production-slurm-step-holder/v0.1"
)
_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_STEP_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_BOOT_ID = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
)
_NODE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_CGROUP = re.compile(r"^/[A-Za-z0-9_./:-]+$")
_MAXIMUM_READY_BYTES = 16 * 1024


class ProductionSlurmStepBridgeError(RuntimeError):
    """Raised when a coordinator cannot prove and join the allocated step."""


@dataclass(frozen=True)
class ProductionSlurmStepHolder:
    """Strong live identity published by the ordinary-user step holder."""

    run_id: str
    job_id: int
    step_id: str
    node_name: str
    boot_id: str
    pid: int
    process_start_ticks: int
    uid: int
    gid: int
    cgroup_path: str

    def __post_init__(self) -> None:
        if not isinstance(self.run_id, str) or _RUN_ID.fullmatch(self.run_id) is None:
            raise ProductionSlurmStepBridgeError("step holder run ID is invalid")
        for name in ("job_id", "pid", "process_start_ticks"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ProductionSlurmStepBridgeError(
                    f"step holder {name} is invalid"
                )
        for name in ("uid", "gid"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ProductionSlurmStepBridgeError(
                    f"step holder {name} is invalid"
                )
        if not isinstance(self.step_id, str) or _STEP_ID.fullmatch(self.step_id) is None:
            raise ProductionSlurmStepBridgeError("step holder step ID is invalid")
        if (
            not isinstance(self.node_name, str)
            or _NODE.fullmatch(self.node_name) is None
        ):
            raise ProductionSlurmStepBridgeError("step holder node name is invalid")
        if not isinstance(self.boot_id, str) or _BOOT_ID.fullmatch(self.boot_id) is None:
            raise ProductionSlurmStepBridgeError("step holder boot ID is invalid")
        if (
            not isinstance(self.cgroup_path, str)
            or _CGROUP.fullmatch(self.cgroup_path) is None
        ):
            raise ProductionSlurmStepBridgeError("step holder cgroup is invalid")
        path = PurePosixPath(self.cgroup_path)
        if (
            not path.is_absolute()
            or ".." in path.parts
            or f"job_{self.job_id}" not in path.parts
            or f"step_{self.step_id}" not in path.parts
            or path.parts[-2:] != ("user", "task_0")
        ):
            raise ProductionSlurmStepBridgeError(
                "step holder cgroup does not name the declared Slurm step"
            )


@dataclass(frozen=True)
class ProductionSlurmStepCoordinatorLease:
    """Exact controller identity before and after joining a cancellable step."""

    holder: ProductionSlurmStepHolder
    controller_pid: int
    controller_uid: int
    controller_gid: int
    controller_process_start_ticks: int
    source_cgroup_path: str

    def __post_init__(self) -> None:
        if not isinstance(self.holder, ProductionSlurmStepHolder):
            raise ProductionSlurmStepBridgeError("coordinator lease is invalid")
        for name in ("controller_pid", "controller_process_start_ticks"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ProductionSlurmStepBridgeError(
                    "coordinator lease is invalid"
                )
        for name in ("controller_uid", "controller_gid"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ProductionSlurmStepBridgeError(
                    "coordinator lease is invalid"
                )
        if (
            not isinstance(self.source_cgroup_path, str)
            or _CGROUP.fullmatch(self.source_cgroup_path) is None
            or self.source_cgroup_path == self.holder.cgroup_path
        ):
            raise ProductionSlurmStepBridgeError("coordinator lease is invalid")


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode()


def encode_production_slurm_step_holder(
    value: ProductionSlurmStepHolder,
) -> bytes:
    if not isinstance(value, ProductionSlurmStepHolder):
        raise TypeError("value must be ProductionSlurmStepHolder")
    return _canonical(
        {
            "schema_version": PRODUCTION_SLURM_STEP_HOLDER_SCHEMA_V01,
            "run_id": value.run_id,
            "job_id": value.job_id,
            "step_id": value.step_id,
            "node_name": value.node_name,
            "boot_id": value.boot_id,
            "pid": value.pid,
            "process_start_ticks": value.process_start_ticks,
            "uid": value.uid,
            "gid": value.gid,
            "cgroup_path": value.cgroup_path,
        }
    )


def decode_production_slurm_step_holder(payload: bytes) -> ProductionSlurmStepHolder:
    try:
        value = json.loads(payload)
        if not isinstance(value, dict) or set(value) != {
            "schema_version",
            "run_id",
            "job_id",
            "step_id",
            "node_name",
            "boot_id",
            "pid",
            "process_start_ticks",
            "uid",
            "gid",
            "cgroup_path",
        }:
            raise ValueError("fields")
        if value.pop("schema_version") != PRODUCTION_SLURM_STEP_HOLDER_SCHEMA_V01:
            raise ValueError("schema")
        result = ProductionSlurmStepHolder(**value)
    except (
        UnicodeDecodeError,
        json.JSONDecodeError,
        TypeError,
        ValueError,
        ProductionSlurmStepBridgeError,
    ) as exc:
        raise ProductionSlurmStepBridgeError("step holder record is invalid") from exc
    if encode_production_slurm_step_holder(result) != payload:
        raise ProductionSlurmStepBridgeError("step holder record is invalid")
    return result


def _stable_ready(path: Path, expected_uid: int, expected_gid: int) -> bytes:
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or stat.S_IMODE(before.st_mode) != 0o600
            or before.st_uid != expected_uid
            or before.st_gid != expected_gid
            or before.st_size < 1
            or before.st_size > _MAXIMUM_READY_BYTES
        ):
            raise OSError("unsafe")
        payload = b"".join(iter(lambda: os.read(descriptor, 4096), b""))
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionSlurmStepBridgeError(
            "step holder record is unavailable or unsafe"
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
        item.st_mode,
        item.st_uid,
        item.st_gid,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise ProductionSlurmStepBridgeError("step holder record changed while read")
    return payload


def publish_production_slurm_step_holder(
    path: Path,
    value: ProductionSlurmStepHolder,
) -> None:
    """Publish one canonical step-holder identity without replacement."""

    destination = Path(path)
    if not destination.is_absolute():
        raise ProductionSlurmStepBridgeError("step holder path is invalid")
    try:
        parent = destination.parent.lstat()
    except OSError as exc:
        raise ProductionSlurmStepBridgeError(
            "step holder parent is unavailable"
        ) from exc
    if (
        stat.S_ISLNK(parent.st_mode)
        or not stat.S_ISDIR(parent.st_mode)
        or stat.S_IMODE(parent.st_mode) != 0o700
        or parent.st_uid != value.uid
        or parent.st_gid != value.gid
        or destination.exists()
        or destination.is_symlink()
    ):
        raise ProductionSlurmStepBridgeError("step holder destination is unsafe")
    temporary = destination.parent / f".{destination.name}.{uuid.uuid4().hex}.partial"
    descriptor = -1
    try:
        descriptor = os.open(
            temporary,
            os.O_WRONLY
            | os.O_CREAT
            | os.O_EXCL
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
            0o600,
        )
        payload = encode_production_slurm_step_holder(value)
        os.write(descriptor, payload)
        os.fsync(descriptor)
        os.close(descriptor)
        descriptor = -1
        os.link(temporary, destination, follow_symlinks=False)
        temporary.unlink()
    except OSError as exc:
        try:
            temporary.unlink()
        except OSError:
            pass
        raise ProductionSlurmStepBridgeError(
            "step holder record could not be published"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)


def wait_for_production_slurm_step_release(
    path: Path,
    *,
    expected_run_id: str,
    expected_uid: int,
    expected_gid: int,
    poll_interval_seconds: float = 0.1,
) -> None:
    """Wait for the trusted launcher to release the allocated step holder."""

    release = Path(path)
    if (
        not release.is_absolute()
        or _RUN_ID.fullmatch(expected_run_id) is None
        or not isinstance(poll_interval_seconds, (int, float))
        or isinstance(poll_interval_seconds, bool)
        or poll_interval_seconds <= 0
        or poll_interval_seconds > 1
    ):
        raise ProductionSlurmStepBridgeError("step release request is invalid")
    while True:
        try:
            payload = _stable_ready(release, expected_uid, expected_gid)
        except ProductionSlurmStepBridgeError:
            if release.exists() or release.is_symlink():
                raise ProductionSlurmStepBridgeError("step release is unsafe")
            time.sleep(float(poll_interval_seconds))
            continue
        if payload != f"{expected_run_id}\n".encode("ascii"):
            raise ProductionSlurmStepBridgeError("step release disagrees")
        return


def _start_ticks(payload: bytes, expected_pid: int) -> int:
    try:
        closing = payload.rindex(b")")
        if int(payload[: payload.index(b" ")]) != expected_pid:
            raise ValueError("pid")
        fields = payload[closing + 2 :].split()
        value = int(fields[19])
    except (IndexError, ValueError) as exc:
        raise ProductionSlurmStepBridgeError(
            "process start identity is invalid"
        ) from exc
    if value < 1:
        raise ProductionSlurmStepBridgeError("process start identity is invalid")
    return value


def _unified_cgroup(payload: bytes) -> str:
    try:
        lines = payload.decode("ascii").splitlines()
    except UnicodeDecodeError as exc:
        raise ProductionSlurmStepBridgeError("process cgroup is invalid") from exc
    matches = [line[3:] for line in lines if line.startswith("0::")]
    if len(matches) != 1 or _CGROUP.fullmatch(matches[0]) is None:
        raise ProductionSlurmStepBridgeError("process cgroup is invalid")
    return matches[0]


class ProductionSlurmStepBridgeSystem(Protocol):
    def boot_id(self) -> str: ...
    def node_name(self) -> str: ...
    def process_identity(self, pid: int) -> tuple[int, int, int, str]: ...
    def current_pid(self) -> int: ...
    def join_cgroup(self, cgroup_path: str, pid: int) -> None: ...


@dataclass(frozen=True)
class LinuxProductionSlurmStepBridgeSystem:
    proc_root: Path = Path("/proc")
    cgroup_root: Path = Path("/sys/fs/cgroup")
    boot_id_path: Path = Path("/proc/sys/kernel/random/boot_id")

    def boot_id(self) -> str:
        try:
            value = self.boot_id_path.read_text(encoding="ascii").strip()
        except OSError as exc:
            raise ProductionSlurmStepBridgeError("boot ID is unavailable") from exc
        if _BOOT_ID.fullmatch(value) is None:
            raise ProductionSlurmStepBridgeError("boot ID is invalid")
        return value

    def node_name(self) -> str:
        value = socket.gethostname()
        if _NODE.fullmatch(value) is None:
            raise ProductionSlurmStepBridgeError("node name is invalid")
        return value

    def process_identity(self, pid: int) -> tuple[int, int, int, str]:
        root = self.proc_root / str(pid)
        try:
            metadata = root.lstat()
            stat_payload = (root / "stat").read_bytes()
            cgroup_payload = (root / "cgroup").read_bytes()
        except OSError as exc:
            raise ProductionSlurmStepBridgeError(
                "step holder process is unavailable"
            ) from exc
        if not stat.S_ISDIR(metadata.st_mode):
            raise ProductionSlurmStepBridgeError("process identity is unsafe")
        return (
            metadata.st_uid,
            metadata.st_gid,
            _start_ticks(stat_payload, pid),
            _unified_cgroup(cgroup_payload),
        )

    def current_pid(self) -> int:
        return os.getpid()

    def join_cgroup(self, cgroup_path: str, pid: int) -> None:
        relative = PurePosixPath(cgroup_path).relative_to("/")
        target = self.cgroup_root.joinpath(*relative.parts)
        try:
            target.relative_to(self.cgroup_root)
        except ValueError as exc:
            raise ProductionSlurmStepBridgeError("target cgroup is unsafe") from exc
        current = target
        while True:
            try:
                metadata = current.lstat()
            except OSError as exc:
                raise ProductionSlurmStepBridgeError(
                    "target cgroup is unavailable"
                ) from exc
            if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
                raise ProductionSlurmStepBridgeError("target cgroup is unsafe")
            if current == self.cgroup_root:
                break
            if current.parent == current:
                raise ProductionSlurmStepBridgeError("target cgroup is unsafe")
            current = current.parent
        descriptor = -1
        try:
            descriptor = os.open(
                target / "cgroup.procs",
                os.O_WRONLY
                | getattr(os, "O_NOFOLLOW", 0)
                | getattr(os, "O_CLOEXEC", 0),
            )
            if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                raise OSError("unsafe")
            os.write(descriptor, f"{pid}\n".encode("ascii"))
        except OSError as exc:
            raise ProductionSlurmStepBridgeError(
                "coordinator could not join the allocated step cgroup"
            ) from exc
        finally:
            if descriptor >= 0:
                os.close(descriptor)


def observe_current_production_slurm_step_holder(
    run_id: str,
    *,
    environment: Mapping[str, str],
    system: ProductionSlurmStepBridgeSystem | None = None,
) -> ProductionSlurmStepHolder:
    """Observe the ordinary-user process that is holding one allocated step."""

    backend = system or LinuxProductionSlurmStepBridgeSystem()
    job_id = environment.get("SLURM_JOB_ID")
    step_id = environment.get("SLURM_STEP_ID")
    if (
        not isinstance(job_id, str)
        or not job_id.isdigit()
        or int(job_id) < 1
        or not isinstance(step_id, str)
        or _STEP_ID.fullmatch(step_id) is None
    ):
        raise ProductionSlurmStepBridgeError(
            "step holder is not inside an allocated Slurm step"
        )
    pid = backend.current_pid()
    uid, gid, start_ticks, cgroup_path = backend.process_identity(pid)
    return ProductionSlurmStepHolder(
        run_id=run_id,
        job_id=int(job_id),
        step_id=step_id,
        node_name=backend.node_name(),
        boot_id=backend.boot_id(),
        pid=pid,
        process_start_ticks=start_ticks,
        uid=uid,
        gid=gid,
        cgroup_path=cgroup_path,
    )


def join_verified_production_slurm_step(
    ready_path: Path,
    *,
    expected_run_id: str,
    expected_job_id: int,
    expected_uid: int,
    expected_gid: int,
    expected_node_name: str,
    system: ProductionSlurmStepBridgeSystem | None = None,
    require_root: bool = True,
) -> ProductionSlurmStepHolder:
    """Verify a live holder, join its cgroup, and reobserve the coordinator."""

    if require_root and os.geteuid() != 0:
        raise ProductionSlurmStepBridgeError("coordinator must run as root")
    path = Path(ready_path)
    if not path.is_absolute():
        raise ProductionSlurmStepBridgeError("step holder path is invalid")
    backend = system or LinuxProductionSlurmStepBridgeSystem()
    ready = decode_production_slurm_step_holder(
        _stable_ready(path, expected_uid, expected_gid)
    )
    if ready.run_id != expected_run_id or ready.job_id != expected_job_id:
        raise ProductionSlurmStepBridgeError(
            "step holder job identity disagrees: "
            f"expected run_id={expected_run_id} job_id={expected_job_id}; "
            f"observed run_id={ready.run_id} job_id={ready.job_id}"
        )
    if ready.uid != expected_uid or ready.gid != expected_gid:
        raise ProductionSlurmStepBridgeError("step holder owner identity disagrees")
    if ready.node_name != expected_node_name:
        raise ProductionSlurmStepBridgeError("step holder node identity disagrees")
    if ready.boot_id != backend.boot_id() or ready.node_name != backend.node_name():
        raise ProductionSlurmStepBridgeError("step holder host identity disagrees")
    if backend.process_identity(ready.pid) != (
        ready.uid,
        ready.gid,
        ready.process_start_ticks,
        ready.cgroup_path,
    ):
        raise ProductionSlurmStepBridgeError("step holder process identity disagrees")
    coordinator_pid = backend.current_pid()
    backend.join_cgroup(ready.cgroup_path, coordinator_pid)
    if backend.process_identity(coordinator_pid)[3] != ready.cgroup_path:
        raise ProductionSlurmStepBridgeError(
            "coordinator cgroup join could not be corroborated"
        )
    return ready


def join_verified_production_slurm_step_for_cancellation(
    ready_path: Path,
    *,
    expected_run_id: str,
    expected_job_id: int,
    expected_uid: int,
    expected_gid: int,
    expected_node_name: str,
    system: ProductionSlurmStepBridgeSystem | None = None,
    require_root: bool = True,
) -> ProductionSlurmStepCoordinatorLease:
    """Join a cancellable step while retaining the exact controller cgroup."""

    backend = system or LinuxProductionSlurmStepBridgeSystem()
    controller_pid = backend.current_pid()
    uid, gid, start_ticks, source_cgroup = backend.process_identity(controller_pid)
    holder = join_verified_production_slurm_step(
        ready_path,
        expected_run_id=expected_run_id,
        expected_job_id=expected_job_id,
        expected_uid=expected_uid,
        expected_gid=expected_gid,
        expected_node_name=expected_node_name,
        system=backend,
        require_root=require_root,
    )
    return ProductionSlurmStepCoordinatorLease(
        holder=holder,
        controller_pid=controller_pid,
        controller_uid=uid,
        controller_gid=gid,
        controller_process_start_ticks=start_ticks,
        source_cgroup_path=source_cgroup,
    )


def leave_verified_production_slurm_step(
    lease: ProductionSlurmStepCoordinatorLease,
    *,
    system: ProductionSlurmStepBridgeSystem | None = None,
    require_root: bool = True,
) -> ProductionSlurmStepCoordinatorLease:
    """Return the same coordinator to its exact pre-join cgroup."""

    if not isinstance(lease, ProductionSlurmStepCoordinatorLease):
        raise ProductionSlurmStepBridgeError("coordinator lease is invalid")
    if require_root and os.geteuid() != 0:
        raise ProductionSlurmStepBridgeError("coordinator must run as root")
    backend = system or LinuxProductionSlurmStepBridgeSystem()
    expected_joined = (
        lease.controller_uid,
        lease.controller_gid,
        lease.controller_process_start_ticks,
        lease.holder.cgroup_path,
    )
    if backend.current_pid() != lease.controller_pid:
        raise ProductionSlurmStepBridgeError("coordinator lifetime disagrees")
    if backend.process_identity(lease.controller_pid) != expected_joined:
        raise ProductionSlurmStepBridgeError(
            "coordinator left the verified step unexpectedly"
        )
    backend.join_cgroup(lease.source_cgroup_path, lease.controller_pid)
    expected_returned = (
        lease.controller_uid,
        lease.controller_gid,
        lease.controller_process_start_ticks,
        lease.source_cgroup_path,
    )
    if backend.process_identity(lease.controller_pid) != expected_returned:
        raise ProductionSlurmStepBridgeError(
            "coordinator cgroup return could not be corroborated"
        )
    return lease
