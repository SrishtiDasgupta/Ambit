"""Root-side Linux capture for trace-local Apptainer invocation evidence."""

from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Protocol

from .pilot_apptainer_invocation import (
    LinuxNamespaceIdentity,
    LinuxNamespaceKind,
    StableLinuxProcessSnapshot,
)


PILOT_APPTAINER_WITNESS_EXECUTABLE_TARGET = (
    b"/opt/ambit/bin/ambit-container-witness-v01"
)
from .pilot_parent_identity_linux import parse_process_stat_identity


class PilotApptainerInvocationLinuxError(RuntimeError):
    """Raised when `/proc` cannot support a stable process snapshot."""


class PilotApptainerInvocationLinuxSystem(Protocol):
    def list_cgroup_paths(self, root: str) -> tuple[str, ...]: ...
    def read_cgroup_processes(self, path: str) -> bytes: ...
    def read_boot_id(self) -> str: ...
    def read_process_stat(self, pid: int) -> bytes: ...
    def read_process_status(self, pid: int) -> bytes: ...
    def read_process_cgroup(self, pid: int) -> bytes: ...
    def read_cgroup_id(self, path: str) -> int: ...
    def read_process_executable_target(self, pid: int) -> bytes: ...
    def hash_process_executable(self, pid: int) -> str: ...
    def read_process_namespace(self, pid: int, kind: LinuxNamespaceKind) -> bytes: ...
    def read_process_mountinfo(self, pid: int) -> bytes: ...


@dataclass(frozen=True, order=True)
class RawLinuxNamespaceLink:
    kind: LinuxNamespaceKind
    target: bytes


@dataclass(frozen=True)
class StableLinuxProcessCapture:
    snapshot: StableLinuxProcessSnapshot
    stat_before: bytes
    status: bytes
    cgroup: bytes
    executable_target: bytes
    namespace_links: tuple[RawLinuxNamespaceLink, ...]
    mountinfo: bytes
    stat_after: bytes

    def __post_init__(self) -> None:
        if not isinstance(self.snapshot, StableLinuxProcessSnapshot):
            raise PilotApptainerInvocationLinuxError("snapshot is invalid")
        for field in (
            "stat_before", "status", "cgroup", "executable_target",
            "mountinfo", "stat_after",
        ):
            value = getattr(self, field)
            if not isinstance(value, bytes) or not value:
                raise PilotApptainerInvocationLinuxError(f"{field} is invalid")
        if set(item.kind for item in self.namespace_links) != set(LinuxNamespaceKind):
            raise PilotApptainerInvocationLinuxError("raw namespace accounting is invalid")
        object.__setattr__(self, "namespace_links", tuple(sorted(self.namespace_links)))


@dataclass(frozen=True)
class ExactWitnessProcessDiscovery:
    """One unambiguous witness plus complete stable snapshots of its peers."""

    observed_pids: tuple[int, ...]
    witness: StableLinuxProcessCapture
    non_witnesses: tuple[StableLinuxProcessCapture, ...]

    def __post_init__(self) -> None:
        if (
            not self.observed_pids
            or tuple(sorted(set(self.observed_pids))) != self.observed_pids
            or any(isinstance(pid, bool) or not isinstance(pid, int) or pid < 1
                   for pid in self.observed_pids)
        ):
            raise PilotApptainerInvocationLinuxError("observed PIDs are invalid")
        captures = (self.witness, *self.non_witnesses)
        if not all(isinstance(item, StableLinuxProcessCapture) for item in captures):
            raise PilotApptainerInvocationLinuxError("process captures are invalid")
        captured_pids = tuple(sorted(item.snapshot.pid for item in captures))
        if captured_pids != self.observed_pids:
            raise PilotApptainerInvocationLinuxError(
                "process captures do not account for observed PIDs"
            )
        if tuple(sorted(self.non_witnesses, key=lambda item: item.snapshot.pid)) \
                != self.non_witnesses:
            raise PilotApptainerInvocationLinuxError("non-witnesses are not ordered")


def _uids(payload: bytes) -> tuple[int, int, int, int]:
    try:
        matches = [
            line for line in payload.decode("ascii").splitlines()
            if line.startswith("Uid:")
        ]
        if len(matches) != 1:
            raise ValueError("Uid")
        values = tuple(int(item) for item in matches[0].split()[1:])
    except (UnicodeError, ValueError) as exc:
        raise PilotApptainerInvocationLinuxError("status has invalid user IDs") from exc
    if len(values) != 4 or any(value < 0 for value in values):
        raise PilotApptainerInvocationLinuxError("status has invalid user IDs")
    return values  # type: ignore[return-value]


def _cgroup_path(payload: bytes) -> str:
    try:
        matches = [
            line[3:] for line in payload.decode("ascii").splitlines()
            if line.startswith("0::")
        ]
    except UnicodeError as exc:
        raise PilotApptainerInvocationLinuxError("cgroup is not ASCII") from exc
    if len(matches) != 1:
        raise PilotApptainerInvocationLinuxError("cgroup lacks one unified path")
    path = PurePosixPath(matches[0])
    if not path.is_absolute() or path.as_posix() != matches[0] or ".." in path.parts:
        raise PilotApptainerInvocationLinuxError("cgroup path is invalid")
    return matches[0]


def _inside(path: str, root: str) -> bool:
    child, parent = PurePosixPath(path), PurePosixPath(root)
    return child == parent or parent in child.parents


def _namespace(kind: LinuxNamespaceKind, target: bytes) -> LinuxNamespaceIdentity:
    try:
        text = target.decode("ascii")
        match = re.fullmatch(rf"{re.escape(kind.value)}:\[([1-9][0-9]*)\]", text)
        if match is None:
            raise ValueError("format")
        inode = int(match.group(1))
    except (UnicodeError, ValueError) as exc:
        raise PilotApptainerInvocationLinuxError(
            f"{kind.value} namespace target is invalid"
        ) from exc
    return LinuxNamespaceIdentity(kind, inode)


def collect_stable_process_snapshot(
    *,
    pid: int,
    expected_step_cgroup_path: str,
    system: PilotApptainerInvocationLinuxSystem,
) -> StableLinuxProcessCapture:
    """Collect stable process, cgroup, executable, namespace, and mount evidence."""

    if isinstance(pid, bool) or not isinstance(pid, int) or pid < 1:
        raise PilotApptainerInvocationLinuxError("pid must be positive")
    root = PurePosixPath(expected_step_cgroup_path)
    if not root.is_absolute() or root.as_posix() != expected_step_cgroup_path:
        raise PilotApptainerInvocationLinuxError("step cgroup path is invalid")
    try:
        stat_before = system.read_process_stat(pid)
        before = parse_process_stat_identity(stat_before)
        if before.pid != pid:
            raise PilotApptainerInvocationLinuxError("stat PID disagrees")
        status = system.read_process_status(pid)
        user_ids = _uids(status)
        cgroup = system.read_process_cgroup(pid)
        cgroup_path = _cgroup_path(cgroup)
        if not _inside(cgroup_path, expected_step_cgroup_path):
            raise PilotApptainerInvocationLinuxError("process is outside exact step cgroup")
        cgroup_id = system.read_cgroup_id(cgroup_path)
        executable_target = system.read_process_executable_target(pid)
        executable_sha256 = system.hash_process_executable(pid)
        raw_namespaces = tuple(
            RawLinuxNamespaceLink(kind, system.read_process_namespace(pid, kind))
            for kind in LinuxNamespaceKind
        )
        namespace_identities = tuple(
            _namespace(item.kind, item.target) for item in raw_namespaces
        )
        mountinfo = system.read_process_mountinfo(pid)
        if not mountinfo:
            raise PilotApptainerInvocationLinuxError("mountinfo is empty")
        stat_after = system.read_process_stat(pid)
        after = parse_process_stat_identity(stat_after)
    except PilotApptainerInvocationLinuxError:
        raise
    except (OSError, ValueError) as exc:
        raise PilotApptainerInvocationLinuxError("process observation failed") from exc
    if before != after:
        raise PilotApptainerInvocationLinuxError("process identity changed during capture")
    snapshot = StableLinuxProcessSnapshot(
        system.read_boot_id(),
        pid,
        before.start_ticks,
        user_ids,
        cgroup_path,
        cgroup_id,
        executable_sha256,
        namespace_identities,
        hashlib.sha256(mountinfo).hexdigest(),
    )
    return StableLinuxProcessCapture(
        snapshot,
        stat_before,
        status,
        cgroup,
        executable_target,
        raw_namespaces,
        mountinfo,
        stat_after,
    )


def _cgroup_membership(
    root: str, system: PilotApptainerInvocationLinuxSystem
) -> tuple[int, ...]:
    try:
        paths = system.list_cgroup_paths(root)
    except OSError as exc:
        raise PilotApptainerInvocationLinuxError(
            "cannot enumerate exact step cgroup tree"
        ) from exc
    if not paths or tuple(sorted(set(paths))) != paths or paths[0] != root:
        raise PilotApptainerInvocationLinuxError("cgroup tree enumeration is invalid")
    root_path = PurePosixPath(root)
    pids: set[int] = set()
    for item in paths:
        path = PurePosixPath(item)
        if (
            not path.is_absolute()
            or path.as_posix() != item
            or (path != root_path and root_path not in path.parents)
        ):
            raise PilotApptainerInvocationLinuxError(
                "cgroup tree contains an out-of-scope path"
            )
        try:
            lines = system.read_cgroup_processes(item).decode("ascii").splitlines()
            for line in lines:
                if not re.fullmatch(r"[1-9][0-9]*", line):
                    raise ValueError("PID")
                pids.add(int(line))
        except (OSError, UnicodeError, ValueError) as exc:
            raise PilotApptainerInvocationLinuxError(
                "cgroup process membership is invalid"
            ) from exc
    return tuple(sorted(pids))


def discover_exact_witness_process(
    *,
    expected_step_cgroup_path: str,
    expected_witness_executable_target: bytes,
    system: PilotApptainerInvocationLinuxSystem,
) -> ExactWitnessProcessDiscovery:
    """Locate one witness candidate without prejudging its executable digest.

    The exact step cgroup membership must remain unchanged while every process
    is captured.  A caller may retry this whole operation while the invocation
    is still converging, but an individual result is never assembled from two
    different membership views.  The executable target is only a locator; the
    independently hashed executable is accepted or rejected by qualification.
    """

    root = PurePosixPath(expected_step_cgroup_path)
    if (
        not root.is_absolute()
        or root.as_posix() != expected_step_cgroup_path
        or ".." in root.parts
    ):
        raise PilotApptainerInvocationLinuxError("step cgroup path is invalid")
    if not isinstance(expected_witness_executable_target, bytes):
        raise PilotApptainerInvocationLinuxError("witness executable target is invalid")
    try:
        target_text = expected_witness_executable_target.decode("ascii")
    except UnicodeDecodeError as exc:
        raise PilotApptainerInvocationLinuxError(
            "witness executable target is invalid"
        ) from exc
    target_path = PurePosixPath(target_text)
    if (
        not target_path.is_absolute()
        or target_path.as_posix() != target_text
        or ".." in target_path.parts
        or len(expected_witness_executable_target) > 4096
    ):
        raise PilotApptainerInvocationLinuxError(
            "witness executable target is invalid"
        )
    before = _cgroup_membership(expected_step_cgroup_path, system)
    if not before:
        raise PilotApptainerInvocationLinuxError("step cgroup has no processes")
    captures: list[StableLinuxProcessCapture] = []
    try:
        for pid in before:
            captures.append(
                collect_stable_process_snapshot(
                    pid=pid,
                    expected_step_cgroup_path=expected_step_cgroup_path,
                    system=system,
                )
            )
    except PilotApptainerInvocationLinuxError as exc:
        raise PilotApptainerInvocationLinuxError(
            "a step process was unstable or unreadable during witness discovery"
        ) from exc
    after = _cgroup_membership(expected_step_cgroup_path, system)
    if before != after:
        raise PilotApptainerInvocationLinuxError(
            "step cgroup membership changed during witness discovery"
        )
    matches = tuple(
        item for item in captures
        if item.executable_target == expected_witness_executable_target
    )
    if not matches:
        raise PilotApptainerInvocationLinuxError("no exact witness was discovered")
    if len(matches) != 1:
        raise PilotApptainerInvocationLinuxError(
            "multiple exact witnesses were discovered"
        )
    witness = matches[0]
    others = tuple(
        item for item in captures if item.snapshot.pid != witness.snapshot.pid
    )
    return ExactWitnessProcessDiscovery(before, witness, others)


class ProcfsApptainerInvocationLinuxSystem:
    """Read-only production backend; construction performs no observation."""

    def __init__(
        self,
        *,
        proc_root: Path = Path("/proc"),
        cgroup_root: Path = Path("/sys/fs/cgroup"),
    ) -> None:
        self.proc_root = Path(proc_root)
        self.cgroup_root = Path(cgroup_root)

    def _process(self, pid: int, name: str) -> Path:
        return self.proc_root / str(pid) / name

    def _cgroup(self, path: str) -> Path:
        return self.cgroup_root / path.lstrip("/")

    def list_cgroup_paths(self, root: str) -> tuple[str, ...]:
        root_path = PurePosixPath(root)
        if not root_path.is_absolute() or root_path.as_posix() != root:
            raise OSError("invalid cgroup root")
        physical_root = self._cgroup(root)
        if not physical_root.is_dir() or physical_root.is_symlink():
            raise OSError("cgroup root is not a safe directory")
        paths: list[str] = []
        for directory, names, _files in os.walk(physical_root, followlinks=False):
            names[:] = sorted(
                name for name in names
                if not (Path(directory) / name).is_symlink()
            )
            relative = Path(directory).relative_to(self.cgroup_root)
            paths.append("/" + relative.as_posix())
        return tuple(sorted(paths))

    def read_cgroup_processes(self, path: str) -> bytes:
        return (self._cgroup(path) / "cgroup.procs").read_bytes()

    def read_boot_id(self) -> str:
        return (self.proc_root / "sys/kernel/random/boot_id").read_text().strip()

    def read_process_stat(self, pid: int) -> bytes:
        return self._process(pid, "stat").read_bytes()

    def read_process_status(self, pid: int) -> bytes:
        return self._process(pid, "status").read_bytes()

    def read_process_cgroup(self, pid: int) -> bytes:
        return self._process(pid, "cgroup").read_bytes()

    def read_cgroup_id(self, path: str) -> int:
        return self._cgroup(path).stat().st_ino

    def read_process_executable_target(self, pid: int) -> bytes:
        return os.fsencode(os.readlink(self._process(pid, "exe")))

    def hash_process_executable(self, pid: int) -> str:
        digest = hashlib.sha256()
        with self._process(pid, "exe").open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def read_process_namespace(self, pid: int, kind: LinuxNamespaceKind) -> bytes:
        return os.fsencode(os.readlink(self._process(pid, f"ns/{kind.value}")))

    def read_process_mountinfo(self, pid: int) -> bytes:
        return self._process(pid, "mountinfo").read_bytes()
