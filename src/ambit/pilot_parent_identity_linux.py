"""Stable one-hop Linux parent identity capture for verified pilot gates."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Protocol


class PilotParentIdentityLinuxError(RuntimeError):
    """Raised when a gate's immediate parent cannot be bound safely."""


def _positive(value: object, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise PilotParentIdentityLinuxError(f"{field} must be positive")


def _bytes(value: object, field: str) -> None:
    if not isinstance(value, bytes) or not value:
        raise PilotParentIdentityLinuxError(f"{field} must be non-empty bytes")


def _absolute_path(value: object, field: str) -> PurePosixPath:
    if not isinstance(value, str) or not value:
        raise PilotParentIdentityLinuxError(f"{field} must be non-empty")
    path = PurePosixPath(value)
    if not path.is_absolute() or value != path.as_posix() or ".." in path.parts:
        raise PilotParentIdentityLinuxError(f"{field} must be canonical and absolute")
    return path


@dataclass(frozen=True)
class ProcessStatIdentity:
    pid: int
    parent_pid: int
    start_ticks: int

    def __post_init__(self) -> None:
        _positive(self.pid, "pid")
        _positive(self.parent_pid, "parent_pid")
        _positive(self.start_ticks, "start_ticks")


@dataclass(frozen=True)
class PilotParentProcessObservation:
    child_pid: int
    child_start_ticks: int
    parent_pid: int
    parent_parent_pid: int
    parent_start_ticks: int
    parent_user_ids: tuple[int, int, int, int]
    parent_cgroup_path: str
    parent_cgroup_id: int
    parent_executable_target: bytes

    def __post_init__(self) -> None:
        for field in (
            "child_pid",
            "child_start_ticks",
            "parent_pid",
            "parent_parent_pid",
            "parent_start_ticks",
            "parent_cgroup_id",
        ):
            _positive(getattr(self, field), field)
        if (
            not isinstance(self.parent_user_ids, tuple)
            or len(self.parent_user_ids) != 4
            or any(
                isinstance(value, bool) or not isinstance(value, int) or value < 0
                for value in self.parent_user_ids
            )
        ):
            raise PilotParentIdentityLinuxError(
                "parent_user_ids must contain four non-negative integers"
            )
        _absolute_path(self.parent_cgroup_path, "parent_cgroup_path")
        _bytes(self.parent_executable_target, "parent_executable_target")


@dataclass(frozen=True)
class PilotParentIdentityCapture:
    observation: PilotParentProcessObservation
    parent_status: bytes
    parent_stat_before: bytes
    parent_cgroup: bytes
    parent_executable_target: bytes
    parent_stat_after: bytes

    def __post_init__(self) -> None:
        if not isinstance(self.observation, PilotParentProcessObservation):
            raise PilotParentIdentityLinuxError("parent observation is invalid")
        for field in (
            "parent_status",
            "parent_stat_before",
            "parent_cgroup",
            "parent_executable_target",
            "parent_stat_after",
        ):
            _bytes(getattr(self, field), field)
        if self.parent_executable_target != self.observation.parent_executable_target:
            raise PilotParentIdentityLinuxError(
                "typed executable target disagrees with raw evidence"
            )


class PilotParentIdentityLinuxSystem(Protocol):
    def read_process_stat(self, pid: int) -> bytes: ...
    def read_process_uids(self, pid: int) -> bytes: ...
    def read_process_cgroup(self, pid: int) -> bytes: ...
    def read_cgroup_id(self, cgroup_path: str) -> int: ...
    def read_process_executable(self, pid: int) -> bytes: ...


def parse_process_stat_identity(payload: bytes) -> ProcessStatIdentity:
    """Parse PID, PPID, and start time without trusting the parenthesized name."""

    try:
        text = payload.decode("ascii")
        opening = text.find("(")
        closing = text.rfind(")")
        if opening <= 0 or closing <= opening:
            raise ValueError("process name delimiters")
        pid = int(text[:opening].strip())
        fields = text[closing + 1 :].split()
        parent_pid = int(fields[1])
        start_ticks = int(fields[19])
    except (UnicodeError, ValueError, IndexError) as exc:
        raise PilotParentIdentityLinuxError(
            "process stat identity is invalid"
        ) from exc
    return ProcessStatIdentity(pid, parent_pid, start_ticks)


def _user_ids(payload: bytes) -> tuple[int, int, int, int]:
    try:
        lines = payload.decode("ascii").splitlines()
        matches = [line for line in lines if line.startswith("Uid:")]
        if len(matches) != 1:
            raise ValueError("Uid line")
        values = tuple(int(field) for field in matches[0].split()[1:])
    except (UnicodeError, ValueError) as exc:
        raise PilotParentIdentityLinuxError("parent status has invalid UIDs") from exc
    if len(values) != 4 or any(value < 0 for value in values):
        raise PilotParentIdentityLinuxError("parent status has invalid UIDs")
    return values  # type: ignore[return-value]


def _cgroup_path(payload: bytes) -> str:
    try:
        lines = payload.decode("ascii").splitlines()
    except UnicodeError as exc:
        raise PilotParentIdentityLinuxError("parent cgroup is not ASCII") from exc
    matches = [line[3:] for line in lines if line.startswith("0::")]
    if len(matches) != 1:
        raise PilotParentIdentityLinuxError(
            "parent cgroup lacks one unified path"
        )
    _absolute_path(matches[0], "parent_cgroup_path")
    return matches[0]


def _inside_job_root(parent_path: str, job_root_path: str) -> bool:
    parent = _absolute_path(parent_path, "parent_cgroup_path")
    root = _absolute_path(job_root_path, "job_root_cgroup_path")
    return parent == root or root in parent.parents


def verified_job_root_cgroup_path(cgroup_path: str, job_id: int) -> str:
    """Return the exact Slurm job-root prefix containing a verified gate."""

    _positive(job_id, "job_id")
    path = _absolute_path(cgroup_path, "cgroup_path")
    marker = f"job_{job_id}"
    matches = [index for index, part in enumerate(path.parts) if part == marker]
    if len(matches) != 1:
        raise PilotParentIdentityLinuxError(
            "cgroup path does not contain exactly one verified Slurm job root"
        )
    return PurePosixPath(*path.parts[: matches[0] + 1]).as_posix()


def collect_stable_parent_identity(
    *,
    child_pid: int,
    child_stat: bytes,
    job_root_cgroup_path: str,
    system: PilotParentIdentityLinuxSystem,
) -> PilotParentIdentityCapture:
    """Capture one stable immediate parent inside the verified Slurm job root."""

    _positive(child_pid, "child_pid")
    child = parse_process_stat_identity(child_stat)
    if child.pid != child_pid:
        raise PilotParentIdentityLinuxError("child stat PID does not match")
    parent_stat_before = system.read_process_stat(child.parent_pid)
    parent_before = parse_process_stat_identity(parent_stat_before)
    if parent_before.pid != child.parent_pid:
        raise PilotParentIdentityLinuxError("parent stat PID does not match")
    parent_status = system.read_process_uids(parent_before.pid)
    parent_user_ids = _user_ids(parent_status)
    parent_cgroup = system.read_process_cgroup(parent_before.pid)
    parent_cgroup_path = _cgroup_path(parent_cgroup)
    if not _inside_job_root(parent_cgroup_path, job_root_cgroup_path):
        raise PilotParentIdentityLinuxError("parent is outside the verified job root")
    parent_cgroup_id = system.read_cgroup_id(parent_cgroup_path)
    _positive(parent_cgroup_id, "parent_cgroup_id")
    executable_target = system.read_process_executable(parent_before.pid)
    _bytes(executable_target, "parent_executable_target")
    parent_stat_after = system.read_process_stat(parent_before.pid)
    parent_after = parse_process_stat_identity(parent_stat_after)
    if parent_before != parent_after:
        raise PilotParentIdentityLinuxError(
            "parent process identity changed during observation"
        )
    observation = PilotParentProcessObservation(
        child.pid,
        child.start_ticks,
        parent_before.pid,
        parent_before.parent_pid,
        parent_before.start_ticks,
        parent_user_ids,
        parent_cgroup_path,
        parent_cgroup_id,
        executable_target,
    )
    return PilotParentIdentityCapture(
        observation,
        parent_status,
        parent_stat_before,
        parent_cgroup,
        executable_target,
        parent_stat_after,
    )


def validate_parent_identity_capture(
    capture: PilotParentIdentityCapture,
    *,
    child_pid: int,
    child_stat: bytes,
    child_cgroup_path: str,
    job_id: int,
) -> None:
    """Rebuild the typed parent identity from immutable raw artifacts."""

    if not isinstance(capture, PilotParentIdentityCapture):
        raise PilotParentIdentityLinuxError("parent capture is invalid")
    child = parse_process_stat_identity(child_stat)
    if child.pid != child_pid:
        raise PilotParentIdentityLinuxError("child stat PID does not match")
    before = parse_process_stat_identity(capture.parent_stat_before)
    after = parse_process_stat_identity(capture.parent_stat_after)
    if before != after or before.pid != child.parent_pid:
        raise PilotParentIdentityLinuxError(
            "parent process identity changed or does not match the child"
        )
    user_ids = _user_ids(capture.parent_status)
    cgroup_path = _cgroup_path(capture.parent_cgroup)
    job_root = verified_job_root_cgroup_path(child_cgroup_path, job_id)
    if not _inside_job_root(cgroup_path, job_root):
        raise PilotParentIdentityLinuxError("parent is outside the verified job root")
    rebuilt = PilotParentProcessObservation(
        child.pid,
        child.start_ticks,
        before.pid,
        before.parent_pid,
        before.start_ticks,
        user_ids,
        cgroup_path,
        capture.observation.parent_cgroup_id,
        capture.parent_executable_target,
    )
    if rebuilt != capture.observation:
        raise PilotParentIdentityLinuxError(
            "typed parent observation disagrees with raw evidence"
        )
