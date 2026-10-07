"""Qualification contract for one trace-local Apptainer invocation."""

from __future__ import annotations

import enum
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import PurePosixPath


_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class PilotApptainerInvocationError(ValueError):
    """Raised when invocation identity material is malformed."""


class LinuxNamespaceKind(str, enum.Enum):
    CGROUP = "cgroup"
    IPC = "ipc"
    MOUNT = "mnt"
    NETWORK = "net"
    PID = "pid"
    USER = "user"
    UTS = "uts"


class PilotApptainerInvocationDisposition(str, enum.Enum):
    QUALIFIED = "qualified"
    REJECTED = "rejected"


def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise PilotApptainerInvocationError(f"{field} must be non-empty text")
    return value


def _positive(value: object, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise PilotApptainerInvocationError(f"{field} must be positive")
    return value


def _digest(value: object, field: str) -> str:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        raise PilotApptainerInvocationError(f"{field} must be a SHA-256 digest")
    return value


def _path(value: object, field: str) -> PurePosixPath:
    text = _text(value, field)
    path = PurePosixPath(text)
    if not path.is_absolute() or path.as_posix() != text or ".." in path.parts:
        raise PilotApptainerInvocationError(f"{field} must be canonical and absolute")
    return path


def hash_command_argv(command_argv: tuple[str, ...]) -> str:
    """Hash an exact argument vector without collapsing argument boundaries."""

    if (
        not isinstance(command_argv, tuple)
        or not command_argv
        or any(not isinstance(item, str) or not item for item in command_argv)
    ):
        raise PilotApptainerInvocationError(
            "command_argv must be a non-empty tuple of non-empty text"
        )
    payload = (
        json.dumps(
            list(command_argv),
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


@dataclass(frozen=True, order=True)
class LinuxNamespaceIdentity:
    kind: LinuxNamespaceKind
    inode: int

    def __post_init__(self) -> None:
        if not isinstance(self.kind, LinuxNamespaceKind):
            raise PilotApptainerInvocationError("namespace kind is invalid")
        _positive(self.inode, "namespace inode")


@dataclass(frozen=True)
class StableLinuxProcessSnapshot:
    boot_id: str
    pid: int
    start_ticks: int
    user_ids: tuple[int, int, int, int]
    cgroup_path: str
    cgroup_id: int
    executable_sha256: str
    namespace_identities: tuple[LinuxNamespaceIdentity, ...]
    mountinfo_sha256: str

    def __post_init__(self) -> None:
        _text(self.boot_id, "boot_id")
        _positive(self.pid, "pid")
        _positive(self.start_ticks, "start_ticks")
        if (
            not isinstance(self.user_ids, tuple)
            or len(self.user_ids) != 4
            or any(
                isinstance(item, bool) or not isinstance(item, int) or item < 0
                for item in self.user_ids
            )
        ):
            raise PilotApptainerInvocationError("user_ids must contain four IDs")
        _path(self.cgroup_path, "cgroup_path")
        _positive(self.cgroup_id, "cgroup_id")
        _digest(self.executable_sha256, "executable_sha256")
        _digest(self.mountinfo_sha256, "mountinfo_sha256")
        if not isinstance(self.namespace_identities, tuple) or not all(
            isinstance(item, LinuxNamespaceIdentity)
            for item in self.namespace_identities
        ):
            raise PilotApptainerInvocationError("namespace identities are invalid")
        kinds = [item.kind for item in self.namespace_identities]
        if len(kinds) != len(set(kinds)) or set(kinds) != set(LinuxNamespaceKind):
            raise PilotApptainerInvocationError(
                "namespace identities must contain every namespace exactly once"
            )
        object.__setattr__(
            self, "namespace_identities", tuple(sorted(self.namespace_identities))
        )

    def namespace_inode(self, kind: LinuxNamespaceKind) -> int:
        return next(item.inode for item in self.namespace_identities if item.kind is kind)

    @property
    def process_identity(self) -> str:
        return f"linux-process:{self.boot_id}:{self.pid}:start:{self.start_ticks}"


@dataclass(frozen=True)
class PilotApptainerInvocationCandidate:
    run_id: str
    cluster_name: str
    job_id: int
    step_id: str
    node_name: str
    invocation_ordinal: int
    sif_sha256: str
    command_argv_sha256: str
    expected_witness_sha256: str
    job_root_cgroup_path: str
    step_root_cgroup_path: str
    gate_process: StableLinuxProcessSnapshot
    witness_process: StableLinuxProcessSnapshot

    def __post_init__(self) -> None:
        for field in ("run_id", "cluster_name", "step_id", "node_name"):
            _text(getattr(self, field), field)
        _positive(self.job_id, "job_id")
        _positive(self.invocation_ordinal, "invocation_ordinal")
        if not self.step_id.startswith(f"{self.job_id}."):
            raise PilotApptainerInvocationError("step_id does not belong to job_id")
        for field in (
            "sif_sha256",
            "command_argv_sha256",
            "expected_witness_sha256",
        ):
            _digest(getattr(self, field), field)
        job_root = _path(self.job_root_cgroup_path, "job_root_cgroup_path")
        step_root = _path(self.step_root_cgroup_path, "step_root_cgroup_path")
        if job_root != step_root and job_root not in step_root.parents:
            raise PilotApptainerInvocationError("step cgroup is outside job cgroup")
        if not isinstance(self.gate_process, StableLinuxProcessSnapshot):
            raise PilotApptainerInvocationError("gate process is invalid")
        if not isinstance(self.witness_process, StableLinuxProcessSnapshot):
            raise PilotApptainerInvocationError("witness process is invalid")


@dataclass(frozen=True)
class PilotApptainerInvocationQualification:
    disposition: PilotApptainerInvocationDisposition
    invocation_identity: str | None
    failures: tuple[str, ...]
    worker_binding_status: str

    def __post_init__(self) -> None:
        if not isinstance(self.disposition, PilotApptainerInvocationDisposition):
            raise PilotApptainerInvocationError("disposition is invalid")
        if not isinstance(self.failures, tuple) or any(
            not isinstance(item, str) or not item for item in self.failures
        ):
            raise PilotApptainerInvocationError("failures are invalid")
        if tuple(sorted(set(self.failures))) != self.failures:
            raise PilotApptainerInvocationError("failures must be unique and ordered")
        _text(self.worker_binding_status, "worker_binding_status")
        if self.disposition is PilotApptainerInvocationDisposition.QUALIFIED:
            _text(self.invocation_identity, "invocation_identity")
            if self.failures:
                raise PilotApptainerInvocationError("qualified result cannot fail")
        elif self.invocation_identity is not None or not self.failures:
            raise PilotApptainerInvocationError(
                "rejected result requires failures and no invocation identity"
            )


def _inside(path: str, root: str) -> bool:
    child = _path(path, "process cgroup path")
    parent = _path(root, "scope cgroup path")
    return child == parent or parent in child.parents


def _invocation_identity(value: PilotApptainerInvocationCandidate) -> str:
    payload = {
        "run_id": value.run_id,
        "cluster_name": value.cluster_name,
        "job_id": value.job_id,
        "step_id": value.step_id,
        "node_name": value.node_name,
        "invocation_ordinal": value.invocation_ordinal,
        "sif_sha256": value.sif_sha256,
        "command_argv_sha256": value.command_argv_sha256,
        "gate_process_identity": value.gate_process.process_identity,
        "witness_process_identity": value.witness_process.process_identity,
        "witness_mount_namespace": value.witness_process.namespace_inode(
            LinuxNamespaceKind.MOUNT
        ),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return f"apptainer-invocation-sha256:{hashlib.sha256(encoded).hexdigest()}"


def qualify_apptainer_invocation(
    value: PilotApptainerInvocationCandidate,
) -> PilotApptainerInvocationQualification:
    """Qualify only independently observed, step-bound isolation evidence."""

    if not isinstance(value, PilotApptainerInvocationCandidate):
        raise TypeError("value must be PilotApptainerInvocationCandidate")
    failures = []
    if value.gate_process.boot_id != value.witness_process.boot_id:
        failures.append("process-boot-id-mismatch")
    if not _inside(value.gate_process.cgroup_path, value.step_root_cgroup_path):
        failures.append("gate-outside-step-cgroup")
    if not _inside(value.witness_process.cgroup_path, value.step_root_cgroup_path):
        failures.append("witness-outside-step-cgroup")
    if value.witness_process.executable_sha256 != value.expected_witness_sha256:
        failures.append("witness-executable-mismatch")
    if value.gate_process.namespace_inode(
        LinuxNamespaceKind.MOUNT
    ) == value.witness_process.namespace_inode(LinuxNamespaceKind.MOUNT):
        failures.append("mount-namespace-not-distinct")
    ordered = tuple(sorted(failures))
    if ordered:
        return PilotApptainerInvocationQualification(
            PilotApptainerInvocationDisposition.REJECTED,
            None,
            ordered,
            "unbound",
        )
    return PilotApptainerInvocationQualification(
        PilotApptainerInvocationDisposition.QUALIFIED,
        _invocation_identity(value),
        (),
        "witness-awaiting-worker-exec",
    )
