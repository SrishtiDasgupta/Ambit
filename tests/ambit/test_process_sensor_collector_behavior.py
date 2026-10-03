"""Privileged end-to-end calibration contract for the process collector."""

from __future__ import annotations

import hashlib
import json
import os
import re
import select
import shlex
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

import pytest

from src.ambit.schemas.process_sensor_records import (
    ExecEvent,
    ExitEvent,
    ForkEvent,
    ProcessEventKind,
    ProcessLifecycleEvent,
    ProcessSensorContext,
    ProcessSensorHealth,
    ProcessSensorScopeMatch,
    ProcessSensorStatus,
)
from src.ambit.storage.jsonl_process_sensor_records import read_process_sensor_stream


pytestmark = pytest.mark.skipif(
    not sys.platform.startswith("linux"),
    reason="requires Linux cgroup v2 and the libbpf toolchain",
)

OPT_IN = "AMBIT_RUN_PRIVILEGED_COLLECTOR_CALIBRATION"
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SENSOR_DIR = REPOSITORY_ROOT / "src/ambit/sensors/process_lifecycle"
BPF_SOURCE = SENSOR_DIR / "process_lifecycle_v01.bpf.c"
WORKLOAD_SOURCE = SENSOR_DIR / "collector_calibration_workload_v01.c"

COLLECTOR_SOURCES = [
    SENSOR_DIR / "collector_main_v01.c",
    SENSOR_DIR / "readiness_v01.c",
    SENSOR_DIR / "collector_v01.c",
    SENSOR_DIR / "linux_metadata_system_provider_v01.c",
    SENSOR_DIR / "linux_metadata_system_v01.c",
    SENSOR_DIR / "linux_metadata_v01.c",
    SENSOR_DIR / "metadata_v01.c",
    SENSOR_DIR / "bpf_runtime_v01.c",
    SENSOR_DIR / "bpf_load_v01.c",
    SENSOR_DIR / "decoder_v01.c",
    SENSOR_DIR / "health_builder_v01.c",
    SENSOR_DIR / "stream_writer_v01.c",
    SENSOR_DIR / "control_jsonl_v01.c",
    SENSOR_DIR / "event_jsonl_v01.c",
    SENSOR_DIR / "json_writer_v01.c",
]

WORKLOAD_OUTPUT = re.compile(r"^launcher_pid=([0-9]+) payload_pid=([0-9]+)$")
PROGRAM_NAMES = {"on_process_fork", "on_process_exec", "on_process_exit"}


def run(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, check=False, capture_output=True, text=True)


def required_file(variable: str, *, skip_if_unset: bool = False) -> Path:
    configured = os.environ.get(variable)
    if not configured:
        if skip_if_unset:
            pytest.skip(f"set {variable} for the White Lion calibration build")
        pytest.fail(f"set {variable} for privileged White Lion calibration")
    path = Path(configured)
    if not path.is_file():
        pytest.fail(f"{variable} is not a readable file: {path}")
    return path.resolve()


def artifact_directory(tmp_path: Path) -> Path:
    configured = os.environ.get("AMBIT_BPF_ARTIFACT_DIR")
    directory = Path(configured) if configured else tmp_path
    directory.mkdir(parents=True, exist_ok=True)
    return directory.resolve()


def test_privileged_collector_calibration_artifacts_build(tmp_path: Path) -> None:
    header = required_file("AMBIT_VMLINUX_H", skip_if_unset=True)
    artifacts = artifact_directory(tmp_path)
    generated_header = artifacts / "vmlinux.h"
    if generated_header.exists() or generated_header.is_symlink():
        generated_header.unlink()
    generated_header.symlink_to(header)

    bpf_object = artifacts / "process_lifecycle_collector_v01.bpf.o"
    compiled_bpf = run(
        [
            "clang",
            "-g",
            "-O2",
            "-target",
            "bpf",
            "-D__TARGET_ARCH_x86",
            "-Wall",
            "-Werror",
            "-I",
            str(artifacts),
            "-I",
            str(SENSOR_DIR),
            "-c",
            str(BPF_SOURCE),
            "-o",
            str(bpf_object),
        ]
    )
    assert compiled_bpf.returncode == 0, compiled_bpf.stderr

    pkg_config = run(["pkg-config", "--cflags", "--libs", "libbpf"])
    assert pkg_config.returncode == 0, pkg_config.stderr
    collector = artifacts / "ambit-process-collector-v01"
    compiled_collector = run(
        [
            "cc",
            "-std=c11",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-I",
            str(SENSOR_DIR),
            *(str(source) for source in COLLECTOR_SOURCES),
            "-o",
            str(collector),
            *shlex.split(pkg_config.stdout),
            "-lcrypto",
        ]
    )
    assert compiled_collector.returncode == 0, compiled_collector.stderr

    workload = artifacts / "collector-calibration-workload-v01"
    compiled_workload = run(
        [
            "cc",
            "-std=c11",
            "-Wall",
            "-Wextra",
            "-Werror",
            str(WORKLOAD_SOURCE),
            "-o",
            str(workload),
        ]
    )
    assert compiled_workload.returncode == 0, compiled_workload.stderr
    assert bpf_object.is_file()
    assert collector.is_file()
    assert workload.is_file()


def bpf_inventory(bpftool: Path) -> tuple[tuple[str, int, str], ...]:
    selected: list[tuple[str, int, str]] = []
    for kind in ("prog", "map"):
        completed = run([str(bpftool), "-j", kind, "show"])
        assert completed.returncode == 0, completed.stderr
        for item in json.loads(completed.stdout):
            name = item.get("name", "")
            if name in PROGRAM_NAMES or name.startswith("ambit_"):
                selected.append((kind, int(item["id"]), name))
    return tuple(sorted(selected))


READY_TOKEN = b"ambit-process-collector-ready-v0.1\n"


def wait_until_active(process: subprocess.Popen[str], ready_fd: int) -> None:
    readable, _, _ = select.select([ready_fd], [], [], 10.0)
    if not readable:
        process.terminate()
        _, stderr = process.communicate(timeout=10)
        pytest.fail(f"collector did not announce ACTIVE: {stderr}")
    assert os.read(ready_fd, len(READY_TOKEN)) == READY_TOKEN
    assert os.read(ready_fd, 1) == b""


def run_workload(executable: Path, cgroup: Path | None) -> tuple[int, int]:
    target = "outside" if cgroup is None else str(cgroup)
    completed = run([str(executable), target])
    assert completed.returncode == 0, completed.stderr
    matched = WORKLOAD_OUTPUT.fullmatch(completed.stdout.strip())
    assert matched is not None, completed.stdout
    return int(matched.group(1)), int(matched.group(2))


def workload_event_counts(
    events: list[ProcessLifecycleEvent], launcher: int, payload: int
) -> tuple[int, int, int, int]:
    forks = 0
    execs = 0
    payload_exits = 0
    launcher_exits = 0
    for event in events:
        if event.event_kind is ProcessEventKind.FORK:
            assert isinstance(event.event, ForkEvent)
            if event.event.parent_pid == launcher and event.event.child_pid == payload:
                forks += 1
        elif event.event_kind is ProcessEventKind.EXEC:
            assert isinstance(event.event, ExecEvent)
            if event.event.pid == payload:
                execs += 1
        else:
            assert isinstance(event.event, ExitEvent)
            if event.event.pid == payload:
                payload_exits += 1
            elif event.event.pid == launcher:
                launcher_exits += 1
    return forks, execs, payload_exits, launcher_exits


def assert_workload_present(
    events: list[ProcessLifecycleEvent], launcher: int, payload: int
) -> None:
    assert workload_event_counts(events, launcher, payload) == (1, 1, 1, 1)


def assert_workload_absent(
    events: list[ProcessLifecycleEvent], launcher: int, payload: int
) -> None:
    pids = {launcher, payload}
    for event in events:
        assert event.common.pid not in pids
        if isinstance(event.event, ForkEvent):
            assert event.event.parent_pid not in pids
            assert event.event.child_pid not in pids
        elif isinstance(event.event, (ExecEvent, ExitEvent)):
            assert event.event.pid not in pids


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def exercise_mode(
    *,
    collector: Path,
    bpf_object: Path,
    workload: Path,
    cgroup_root: Path,
    cgroup_child: Path,
    mode: str,
    stop_signal: signal.Signals,
    output_root: Path,
) -> Path:
    output = output_root / f"{mode}-{uuid.uuid4().hex}"
    output.mkdir(mode=0o700)
    partial_name = "process.partial"
    final_name = "process.jsonl"
    ready_read, ready_write = os.pipe()
    command = [
        str(collector),
        "--bpf-object",
        str(bpf_object),
        "--cluster",
        "white-lion",
        "--target-cgroup",
        str(cgroup_root),
        "--scope",
        mode,
        "--ring-capacity-bytes",
        "1048576",
        "--drain-interval-us",
        "10000",
        "--ready-fd",
        str(ready_write),
        "--output-directory",
        str(output),
        "--partial-name",
        partial_name,
        "--final-name",
        final_name,
    ]
    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        pass_fds=(ready_write,),
    )
    os.close(ready_write)
    try:
        wait_until_active(process, ready_read)
        outside = run_workload(workload, None)
        root = run_workload(workload, cgroup_root)
        child = run_workload(workload, cgroup_child)
        process.send_signal(stop_signal)
        stdout, stderr = process.communicate(timeout=15)
        assert process.returncode == 0, stderr
        assert stdout == ""
    finally:
        os.close(ready_read)
        if process.poll() is None:
            process.kill()
            process.communicate(timeout=10)

    final = output / final_name
    assert final.is_file()
    assert not (output / partial_name).exists()
    assert stat.S_IMODE(final.stat().st_mode) == 0o600
    records = read_process_sensor_stream(final)
    context = records[0]
    started = records[1]
    terminal = records[-1]
    events = [
        record for record in records if isinstance(record, ProcessLifecycleEvent)
    ]
    expected_events = 4 if mode == "exact" else 8

    assert isinstance(context, ProcessSensorContext)
    assert context.cluster_name == "white-lion"
    assert context.node_name == socket.gethostname()
    assert context.collector_pid == process.pid
    assert context.collector_euid == 0
    assert context.sensor_binary_sha256 == sha256(collector)
    assert context.target_cgroup_path == str(cgroup_root)
    assert context.ring_buffer_capacity_bytes == 1_048_576
    assert context.drain_interval_microseconds == 10_000
    assert context.scope_match is (
        ProcessSensorScopeMatch.EXACT
        if mode == "exact"
        else ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS
    )
    assert isinstance(started, ProcessSensorHealth)
    assert started.status is ProcessSensorStatus.STARTED
    assert [event.common.sequence for event in events] == list(
        range(1, expected_events + 1)
    )
    assert len(events) == expected_events
    assert_workload_present(events, *root)
    root_pids = set(root)
    root_events = [event for event in events if event.common.pid in root_pids]
    assert len(root_events) == 4
    assert {event.common.cgroup_id for event in root_events} == {
        context.target_cgroup_id
    }
    if mode == "exact":
        assert_workload_absent(events, *child)
    else:
        assert_workload_present(events, *child)
        child_pids = set(child)
        child_events = [event for event in events if event.common.pid in child_pids]
        assert len(child_events) == 4
        child_cgroup_ids = {event.common.cgroup_id for event in child_events}
        assert len(child_cgroup_ids) == 1
        assert context.target_cgroup_id not in child_cgroup_ids
    assert_workload_absent(events, *outside)
    assert isinstance(terminal, ProcessSensorHealth)
    assert terminal.status is ProcessSensorStatus.STOPPED
    assert terminal.kernel_events_observed == expected_events
    assert terminal.ring_events_submitted == expected_events
    assert terminal.ring_reservation_failures == 0
    assert terminal.userspace_events_received == expected_events
    assert terminal.abi_records_rejected == 0
    assert terminal.events_written == expected_events
    assert terminal.userspace_write_failures == 0
    return final


def test_real_collector_exact_and_descendant_modes_seal_clean_evidence() -> None:
    if os.environ.get(OPT_IN) != "1":
        pytest.skip(f"set {OPT_IN}=1 only for the privileged calibration run")
    assert os.geteuid() == 0, "privileged collector calibration must run as root"

    collector = required_file("AMBIT_COLLECTOR_CALIBRATION_EXECUTABLE")
    bpf_object = required_file("AMBIT_COLLECTOR_CALIBRATION_OBJECT")
    workload = required_file("AMBIT_COLLECTOR_CALIBRATION_WORKLOAD")
    bpftool = required_file("AMBIT_BPFTOOL")
    output_root = Path(
        os.environ.get("AMBIT_COLLECTOR_CALIBRATION_OUTPUT_ROOT", "/var/tmp")
    ).resolve()
    assert output_root.is_dir()
    retained = Path(
        tempfile.mkdtemp(prefix="ambit-collector-calibration-", dir=output_root)
    )
    cgroup_root = Path(
        f"/sys/fs/cgroup/ambit-collector-{os.getpid()}-{uuid.uuid4().hex[:8]}"
    )
    cgroup_child = cgroup_root / "descendant"
    before = bpf_inventory(bpftool)
    finals: list[Path] = []

    try:
        cgroup_root.mkdir(mode=0o700)
        cgroup_child.mkdir(mode=0o700)
        finals.append(
            exercise_mode(
                collector=collector,
                bpf_object=bpf_object,
                workload=workload,
                cgroup_root=cgroup_root,
                cgroup_child=cgroup_child,
                mode="exact",
                stop_signal=signal.SIGTERM,
                output_root=retained,
            )
        )
        finals.append(
            exercise_mode(
                collector=collector,
                bpf_object=bpf_object,
                workload=workload,
                cgroup_root=cgroup_root,
                cgroup_child=cgroup_child,
                mode="descendants",
                stop_signal=signal.SIGINT,
                output_root=retained,
            )
        )
    finally:
        if cgroup_child.exists():
            cgroup_child.rmdir()
        if cgroup_root.exists():
            cgroup_root.rmdir()

    assert not cgroup_root.exists()
    assert bpf_inventory(bpftool) == before
    assert len(finals) == 2
    print(f"retained calibration evidence: {retained}")
