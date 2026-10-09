"""Privileged one-cell Linux executor for filesystem sensor qualification."""

from __future__ import annotations

import hashlib
import json
import os
import select
import shutil
import signal
import socket
import subprocess
import tempfile
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .filesystem_sensor_abi import FILESYSTEM_SENSOR_PATH_CAPACITY_V01
from .filesystem_sensor_capture import finalize_filesystem_sensor_capture
from .filesystem_sensor_qualification_validator import (
    validate_filesystem_qualification_cell,
)
from .process_sensor_calibration_linux_system import (
    parse_bpf_inventory,
    parse_cgroup_identity,
)
from .schemas.filesystem_sensor_qualification import (
    FilesystemQualificationCell,
    FilesystemQualificationDisposition,
    FilesystemQualificationProfile,
    build_filesystem_qualification_matrix,
)
from .schemas.filesystem_sensor_records import (
    FilesystemSensorContext,
    FilesystemSensorScopeMatch,
    FilesystemSensorScopeType,
)
from .storage.json_filesystem_sensor_qualification import (
    read_filesystem_qualification_workload,
    write_filesystem_qualification_cell,
    write_filesystem_qualification_result,
)
from .storage.jsonl_filesystem_sensor_records import read_filesystem_sensor_stream


class FilesystemLinuxQualificationError(RuntimeError):
    """Raised when a privileged qualification cell cannot be sealed safely."""


@dataclass(frozen=True)
class FilesystemLinuxQualificationConfiguration:
    collector: Path
    bpf_object: Path
    workload: Path
    cgroup_probe: Path
    bpftool: Path
    cgroup_parent: Path
    output_parent: Path
    workspace_parent: Path
    cluster_name: str
    workload_uid: int
    workload_gid: int
    readiness_timeout_seconds: int = 10
    workload_timeout_seconds: int = 30
    collector_stop_timeout_seconds: int = 15

    def __post_init__(self) -> None:
        for field in (
            "collector",
            "bpf_object",
            "workload",
            "cgroup_probe",
            "bpftool",
            "cgroup_parent",
            "output_parent",
            "workspace_parent",
        ):
            value = getattr(self, field)
            if not isinstance(value, Path) or not value.is_absolute():
                raise FilesystemLinuxQualificationError(
                    f"{field} must be an absolute Path"
                )
        for field in ("collector", "bpf_object", "workload", "cgroup_probe", "bpftool"):
            value = getattr(self, field)
            if value.is_symlink() or not value.is_file():
                raise FilesystemLinuxQualificationError(
                    f"{field} must be a regular non-symlink file"
                )
        for field in ("cgroup_parent", "output_parent", "workspace_parent"):
            value = getattr(self, field)
            if value.is_symlink() or not value.is_dir():
                raise FilesystemLinuxQualificationError(
                    f"{field} must be a real directory"
                )
        if not self.cluster_name or self.cluster_name != self.cluster_name.strip():
            raise FilesystemLinuxQualificationError(
                "cluster_name must be canonical non-empty text"
            )
        for field in ("workload_uid", "workload_gid"):
            value = getattr(self, field)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise FilesystemLinuxQualificationError(
                    f"{field} must be a positive integer"
                )
        for field in (
            "readiness_timeout_seconds",
            "workload_timeout_seconds",
            "collector_stop_timeout_seconds",
        ):
            value = getattr(self, field)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise FilesystemLinuxQualificationError(
                    f"{field} must be a positive integer"
                )


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _run(command: tuple[str, ...], timeout: int = 10) -> bytes:
    try:
        result = subprocess.run(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise FilesystemLinuxQualificationError(
            f"command could not run: {command[0]}"
        ) from exc
    if result.returncode != 0 or result.stderr:
        raise FilesystemLinuxQualificationError(
            f"command failed: {command[0]}: "
            f"{result.stderr.decode('utf-8', errors='replace').strip()}"
        )
    return result.stdout


def _inventory(bpftool: Path) -> tuple[str, ...]:
    executable = str(bpftool)
    return parse_bpf_inventory(
        _run((executable, "-j", "prog", "show")),
        _run((executable, "-j", "map", "show")),
    )


def _read_token(descriptor: int, timeout_seconds: int) -> bytes:
    deadline = time.monotonic() + timeout_seconds
    chunks: list[bytes] = []
    try:
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise FilesystemLinuxQualificationError("readiness token timed out")
            readable, _, _ = select.select((descriptor,), (), (), remaining)
            if not readable:
                raise FilesystemLinuxQualificationError("readiness token timed out")
            chunk = os.read(descriptor, 16)
            if not chunk:
                return b"".join(chunks)
            chunks.append(chunk)
            if sum(map(len, chunks)) > 16:
                raise FilesystemLinuxQualificationError("readiness token is too large")
    finally:
        os.close(descriptor)


def _make_cgroup(path: Path) -> None:
    try:
        path.mkdir(mode=0o755)
    except OSError as exc:
        raise FilesystemLinuxQualificationError(f"cannot create cgroup: {path}") from exc


def _cgroup_id(executable: Path, path: Path) -> int:
    return parse_cgroup_identity(
        _run((str(executable), "--cgroup", str(path)))
    )


def _prepare_target(
    cell: FilesystemQualificationCell,
    workspace: Path,
    uid: int,
    gid: int,
) -> tuple[Path, int]:
    profile = cell.profile
    os.chown(workspace, uid, gid)
    if profile is FilesystemQualificationProfile.MISSING_FAILURE:
        return workspace / "does-not-exist", 2
    if profile is FilesystemQualificationProfile.PERMISSION_DENIED:
        protected = workspace / "protected"
        protected.mkdir(mode=0o711)
        target = protected / "root-only.txt"
        descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.write(descriptor, b"denied\n")
        os.close(descriptor)
        return target, 13
    if profile is FilesystemQualificationProfile.LONG_PATH_TRUNCATION:
        directory = workspace
        for index in range(4):
            directory = directory / (f"segment-{index}-" + "x" * 70)
            directory.mkdir(mode=0o755)
            os.chown(directory, uid, gid)
        target = directory / "input.txt"
    elif profile is FilesystemQualificationProfile.INTERRUPTED_INFLIGHT:
        target = workspace / "blocking.fifo"
        os.mkfifo(target, 0o600)
        os.chown(target, uid, gid)
        return target, 0
    else:
        target = workspace / "input.txt"
    descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.write(descriptor, b"ambit-filesystem-qualification\n")
    os.close(descriptor)
    os.chown(target, uid, gid)
    return target, 0


def _collector_command(
    configuration: FilesystemLinuxQualificationConfiguration,
    cell: FilesystemQualificationCell,
    target_cgroup: Path,
    target_cgroup_id: int,
    raw: Path,
    terminal: Path,
    ready_fd: int,
) -> tuple[str, ...]:
    return (
        str(configuration.collector),
        str(configuration.bpf_object),
        str(target_cgroup),
        str(target_cgroup_id),
        (
            "exact"
            if cell.scope_match is FilesystemSensorScopeMatch.EXACT
            else "target-and-descendants"
        ),
        str(cell.ring_capacity_bytes),
        str(cell.drain_interval_microseconds),
        str(raw),
        str(terminal),
        str(ready_fd),
    )


def _workload_command(
    configuration: FilesystemLinuxQualificationConfiguration,
    cell: FilesystemQualificationCell,
    target: Path,
    workload_cgroup: Path,
    expected_errno: int,
    ready_fd: int,
    result: Path,
) -> tuple[str, ...]:
    return (
        str(configuration.workload),
        cell.profile.value,
        str(target),
        str(workload_cgroup),
        str(cell.expected_attempts),
        str(expected_errno),
        str(configuration.workload_uid),
        str(configuration.workload_gid),
        str(ready_fd),
        str(result),
    )


def _stop_collector(process: subprocess.Popen[bytes], timeout: int) -> int:
    if process.poll() is None:
        process.send_signal(signal.SIGTERM)
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        process.kill()
        process.wait()
        raise FilesystemLinuxQualificationError("collector stop timed out") from exc
    return int(process.returncode)


def _remove_cgroups(paths: list[Path]) -> None:
    failures: list[str] = []
    for path in reversed(paths):
        try:
            path.rmdir()
        except OSError:
            failures.append(str(path))
    if failures:
        raise FilesystemLinuxQualificationError(
            "qualification cgroup cleanup failed: " + ",".join(failures)
        )
    paths.clear()


def _write_evidence_checksums(directory: Path) -> None:
    entries: list[str] = []
    for path in sorted(directory.iterdir(), key=lambda item: item.name):
        if path.name == "SHA256SUMS":
            continue
        if path.is_symlink() or not path.is_file():
            raise FilesystemLinuxQualificationError(
                f"unexpected cell evidence entry: {path.name}"
            )
        entries.append(f"{_sha256(path)}  {path.name}\n")
    destination = directory / "SHA256SUMS"
    descriptor = os.open(
        destination,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
        0o400,
    )
    try:
        payload = "".join(entries).encode("ascii")
        offset = 0
        while offset < len(payload):
            written = os.write(descriptor, payload[offset:])
            if written < 1:
                raise FilesystemLinuxQualificationError(
                    "cell checksum manifest write was incomplete"
                )
            offset += written
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _require_frozen_cell(cell: FilesystemQualificationCell) -> None:
    frozen = {item.cell_id: item for item in build_filesystem_qualification_matrix()}
    if frozen.get(cell.cell_id) != cell:
        raise FilesystemLinuxQualificationError(
            "qualification cell does not equal the frozen v0.1 matrix entry"
        )


def execute_filesystem_qualification_cell(
    *,
    cell: FilesystemQualificationCell,
    configuration: FilesystemLinuxQualificationConfiguration,
) -> Path:
    """Execute and atomically seal one real Linux qualification cell."""

    _require_frozen_cell(cell)
    if os.geteuid() != 0:
        raise FilesystemLinuxQualificationError("qualification executor requires root")
    final = configuration.output_parent / cell.cell_id
    partial = configuration.output_parent / f".{cell.cell_id}.partial"
    if final.exists() or final.is_symlink() or partial.exists() or partial.is_symlink():
        raise FilesystemLinuxQualificationError("cell evidence path already exists")
    partial.mkdir(mode=0o700)
    workspace = Path(
        tempfile.mkdtemp(
            prefix=f"ambit-fsqual-{cell.cell_id}-",
            dir=configuration.workspace_parent,
        )
    )
    target_cgroup = configuration.cgroup_parent / f"ambit-fsqual-{uuid.uuid4().hex}"
    workload_cgroup = target_cgroup
    extra_cgroup: Path | None = None
    collector: subprocess.Popen[bytes] | None = None
    workload: subprocess.Popen[bytes] | None = None
    collector_stopped = False
    created_cgroups: list[Path] = []
    inventory_before = _inventory(configuration.bpftool)
    started_at = datetime.now(timezone.utc)
    started_boot_ns = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
    sensor_instance_id = f"filesystem-sensor:{uuid.uuid4()}"
    raw = partial / "filesystem.raw"
    terminal = partial / "collector-terminal.json"
    workload_result = partial / "workload.json.partial"
    collector_stderr = (partial / "collector.stderr").open("xb")
    workload_stderr = (partial / "workload.stderr").open("xb")
    try:
        write_filesystem_qualification_cell(partial / "cell.json", cell)
        target, expected_errno = _prepare_target(
            cell,
            workspace,
            configuration.workload_uid,
            configuration.workload_gid,
        )
        _make_cgroup(target_cgroup)
        created_cgroups.append(target_cgroup)
        if cell.profile is FilesystemQualificationProfile.DESCENDANT_SCOPE:
            workload_cgroup = target_cgroup / "worker"
            _make_cgroup(workload_cgroup)
            created_cgroups.append(workload_cgroup)
        elif cell.profile is FilesystemQualificationProfile.OUTSIDE_SCOPE:
            extra_cgroup = configuration.cgroup_parent / f"ambit-fsqual-out-{uuid.uuid4().hex}"
            _make_cgroup(extra_cgroup)
            created_cgroups.append(extra_cgroup)
            workload_cgroup = extra_cgroup
        target_id = _cgroup_id(configuration.cgroup_probe, target_cgroup)
        collector_read, collector_write = os.pipe()
        collector = subprocess.Popen(
            _collector_command(
                configuration,
                cell,
                target_cgroup,
                target_id,
                raw,
                terminal,
                collector_write,
            ),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=collector_stderr,
            pass_fds=(collector_write,),
        )
        os.close(collector_write)
        if _read_token(collector_read, configuration.readiness_timeout_seconds) != b"1":
            raise FilesystemLinuxQualificationError("collector readiness token is invalid")

        workload_read, workload_write = os.pipe()
        workload = subprocess.Popen(
            _workload_command(
                configuration,
                cell,
                target,
                workload_cgroup,
                expected_errno,
                workload_write,
                workload_result,
            ),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=workload_stderr,
            pass_fds=(workload_write,),
        )
        os.close(workload_write)
        if _read_token(workload_read, configuration.readiness_timeout_seconds) != b"1":
            raise FilesystemLinuxQualificationError("workload readiness token is invalid")
        if cell.profile is FilesystemQualificationProfile.INTERRUPTED_INFLIGHT:
            time.sleep(0.1)
            collector_returncode = _stop_collector(
                collector, configuration.collector_stop_timeout_seconds
            )
            collector_stopped = True
            workload.kill()
            workload.wait(timeout=configuration.workload_timeout_seconds)
            workload_value = None
        else:
            try:
                workload_returncode = workload.wait(
                    timeout=configuration.workload_timeout_seconds
                )
            except subprocess.TimeoutExpired as exc:
                workload.kill()
                workload.wait()
                raise FilesystemLinuxQualificationError("workload timed out") from exc
            if workload_returncode != 0:
                raise FilesystemLinuxQualificationError(
                    f"workload failed with status {workload_returncode}"
                )
            workload_result.rename(partial / "workload.json")
            workload_value = read_filesystem_qualification_workload(
                partial / "workload.json"
            )
            collector_returncode = _stop_collector(
                collector, configuration.collector_stop_timeout_seconds
            )
            collector_stopped = True

        expected_collector_status = (
            1
            if cell.profile
            in {
                FilesystemQualificationProfile.LOSS_SENTINEL,
                FilesystemQualificationProfile.INTERRUPTED_INFLIGHT,
            }
            else 0
        )
        if collector_returncode != expected_collector_status:
            raise FilesystemLinuxQualificationError(
                f"collector status {collector_returncode} disagrees with cell"
            )
        context = FilesystemSensorContext(
            sensor_instance_id=sensor_instance_id,
            cluster_name=configuration.cluster_name,
            node_name=socket.gethostname(),
            collector_pid=collector.pid,
            collector_euid=0,
            boot_id=Path("/proc/sys/kernel/random/boot_id").read_text(
                encoding="ascii"
            ).strip(),
            sensor_name="ambit-filesystem-collector",
            sensor_version="0.1",
            sensor_binary_sha256=_sha256(configuration.collector),
            kernel_release=os.uname().release,
            btf_sha256=_sha256(Path("/sys/kernel/btf/vmlinux")),
            capture_contract="ambit.filesystem-capture/v0.1",
            scope_type=FilesystemSensorScopeType.CGROUP_V2,
            scope_match=cell.scope_match,
            ring_buffer_capacity_bytes=cell.ring_capacity_bytes,
            drain_interval_microseconds=cell.drain_interval_microseconds,
            maximum_path_bytes=FILESYSTEM_SENSOR_PATH_CAPACITY_V01,
            target_cgroup_id=target_id,
            target_cgroup_path=str(target_cgroup),
            started_at_utc=started_at,
            started_boot_ns=started_boot_ns,
        )
        stream_path = partial / "filesystem.jsonl"
        finalize_filesystem_sensor_capture(raw, terminal, context, stream_path)
        records = read_filesystem_sensor_stream(stream_path)
        result = validate_filesystem_qualification_cell(cell, records, workload_value)
        write_filesystem_qualification_result(partial / "qualification-result.json", result)
        if result.disposition is not FilesystemQualificationDisposition.PASS:
            raise FilesystemLinuxQualificationError(
                "qualification cell failed: " + ",".join(result.failures)
            )
        collector_stderr.close()
        workload_stderr.close()
        _remove_cgroups(created_cgroups)
        inventory_after = _inventory(configuration.bpftool)
        if inventory_after != inventory_before:
            raise FilesystemLinuxQualificationError("AMBIT BPF inventory changed")
        provenance = {
            "schema_version": "ambit.filesystem-linux-qualification-provenance/v0.1",
            "cell_id": cell.cell_id,
            "node_name": socket.gethostname(),
            "collector_sha256": _sha256(configuration.collector),
            "bpf_object_sha256": _sha256(configuration.bpf_object),
            "workload_sha256": _sha256(configuration.workload),
            "target_cgroup_id": target_id,
            "workload_uid": configuration.workload_uid,
            "workload_gid": configuration.workload_gid,
        }
        (partial / "provenance.json").write_text(
            json.dumps(provenance, sort_keys=True, separators=(",", ":")) + "\n",
            encoding="utf-8",
        )
        _write_evidence_checksums(partial)
        for path in partial.iterdir():
            if path.is_file():
                path.chmod(0o400)
        partial.rename(final)
        return final
    finally:
        collector_stderr.close()
        workload_stderr.close()
        if workload is not None and workload.poll() is None:
            workload.kill()
            workload.wait()
        if collector is not None and not collector_stopped:
            try:
                _stop_collector(collector, configuration.collector_stop_timeout_seconds)
            except Exception:
                pass
        for path in reversed(created_cgroups):
            try:
                path.rmdir()
            except OSError:
                pass
        shutil.rmtree(workspace, ignore_errors=True)
