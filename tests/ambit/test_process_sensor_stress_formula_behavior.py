"""Real-kernel calibration of deterministic stress-workload event formulas."""

from __future__ import annotations

from collections import Counter
import hashlib
import json
import os
import select
import shlex
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any

import pytest

from src.ambit.schemas.process_sensor_records import (
    ExitEvent,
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

OPT_IN = "AMBIT_RUN_PRIVILEGED_STRESS_FORMULA_CALIBRATION"
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SENSOR_DIR = REPOSITORY_ROOT / "src/ambit/sensors/process_lifecycle"
BPF_SOURCE = SENSOR_DIR / "process_lifecycle_v01.bpf.c"
WORKLOAD_SOURCE = SENSOR_DIR / "process_stress_workload_v01.c"
WORKLOAD_SCHEMA = "ambit.process-stress-workload/v0.1"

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

PROGRAM_NAMES = {"on_process_fork", "on_process_exec", "on_process_exit"}

CASES = (
    {
        "profile": "sequential",
        "arguments": ("--operations", "3"),
        "expected": {"fork": 3, "exec": 3, "exit": 4},
    },
    {
        "profile": "burst",
        "arguments": ("--operations", "5", "--burst-size", "3"),
        "expected": {"fork": 5, "exec": 5, "exit": 6},
    },
    {
        "profile": "exec-heavy",
        "arguments": ("--workers", "2", "--execs-per-worker", "3"),
        "expected": {"fork": 2, "exec": 6, "exit": 3},
    },
)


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
    configured = os.environ.get("AMBIT_STRESS_FORMULA_ARTIFACT_DIR")
    directory = Path(configured) if configured else tmp_path
    directory.mkdir(parents=True, exist_ok=True)
    return directory.resolve()


def test_stress_formula_calibration_artifacts_build(tmp_path: Path) -> None:
    header = required_file("AMBIT_VMLINUX_H", skip_if_unset=True)
    artifacts = artifact_directory(tmp_path)
    generated_header = artifacts / "vmlinux.h"
    if generated_header.exists() or generated_header.is_symlink():
        generated_header.unlink()
    generated_header.symlink_to(header)

    bpf_object = artifacts / "process_lifecycle_stress_formula_v01.bpf.o"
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

    workload = artifacts / "process-stress-workload-v01"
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


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


READY_TOKEN = b"ambit-process-collector-ready-v0.1\n"


def wait_until_active(process: subprocess.Popen[str], ready_fd: int) -> None:
    readable, _, _ = select.select([ready_fd], [], [], 10.0)
    if not readable:
        process.terminate()
        _, stderr = process.communicate(timeout=10)
        pytest.fail(f"collector did not announce ACTIVE: {stderr}")
    assert os.read(ready_fd, len(READY_TOKEN)) == READY_TOKEN
    assert os.read(ready_fd, 1) == b""


def expected_total(expected: dict[str, int]) -> int:
    return expected["fork"] + expected["exec"] + expected["exit"]


def assert_workload_summary(
    summary: dict[str, Any], case: dict[str, Any]
) -> None:
    expected = case["expected"]
    assert summary["schema_version"] == WORKLOAD_SCHEMA
    assert summary["profile"] == case["profile"]
    assert summary["status"] == "completed"
    assert summary["expected_fork_events"] == expected["fork"]
    assert summary["expected_exec_events"] == expected["exec"]
    assert summary["expected_exit_events"] == expected["exit"]
    assert summary["expected_total_events"] == expected_total(expected)
    assert summary["finished_monotonic_ns"] >= summary["started_monotonic_ns"]
    if case["profile"] in ("sequential", "burst"):
        assert summary["completed_operations"] == summary["operation_count"]
    else:
        assert summary["completed_workers"] == summary["worker_count"]


def exercise_case(
    *,
    collector: Path,
    bpf_object: Path,
    workload: Path,
    cgroup: Path,
    output_root: Path,
    case: dict[str, Any],
) -> Path:
    profile = case["profile"]
    expected = case["expected"]
    output = output_root / f"{profile}-{uuid.uuid4().hex}"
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
        str(cgroup),
        "--scope",
        "exact",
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
        workload_result = run(
            [
                str(workload),
                "--cgroup",
                str(cgroup),
                "--profile",
                profile,
                *case["arguments"],
            ]
        )
        assert workload_result.returncode == 0, workload_result.stderr
        assert workload_result.stderr == ""
        summary = json.loads(workload_result.stdout)
        assert_workload_summary(summary, case)
        process.send_signal(signal.SIGTERM)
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
    terminal = records[-1]
    events = [
        record for record in records if isinstance(record, ProcessLifecycleEvent)
    ]

    assert isinstance(context, ProcessSensorContext)
    assert context.cluster_name == "white-lion"
    assert context.node_name == socket.gethostname()
    assert context.collector_pid == process.pid
    assert context.collector_euid == 0
    assert context.sensor_binary_sha256 == sha256(collector)
    assert context.scope_match is ProcessSensorScopeMatch.EXACT
    assert context.target_cgroup_path == str(cgroup)
    assert context.ring_buffer_capacity_bytes == 1_048_576
    assert context.drain_interval_microseconds == 10_000
    assert len(events) == expected_total(expected)
    assert [event.common.sequence for event in events] == list(
        range(1, expected_total(expected) + 1)
    )
    assert {event.common.cgroup_id for event in events} == {
        context.target_cgroup_id
    }
    counts = Counter(event.event_kind for event in events)
    assert counts == {
        ProcessEventKind.FORK: expected["fork"],
        ProcessEventKind.EXEC: expected["exec"],
        ProcessEventKind.EXIT: expected["exit"],
    }
    coordinator_pid = int(summary["coordinator_pid"])
    assert sum(
        1
        for event in events
        if event.event_kind is ProcessEventKind.EXIT
        and isinstance(event.event, ExitEvent)
        and event.event.pid == coordinator_pid
    ) == 1
    assert isinstance(terminal, ProcessSensorHealth)
    assert terminal.status is ProcessSensorStatus.STOPPED
    assert terminal.kernel_events_observed == expected_total(expected)
    assert terminal.ring_events_submitted == expected_total(expected)
    assert terminal.ring_reservation_failures == 0
    assert terminal.userspace_events_received == expected_total(expected)
    assert terminal.abi_records_rejected == 0
    assert terminal.events_written == expected_total(expected)
    assert terminal.userspace_write_failures == 0
    return final


def test_real_sensor_matches_all_predeclared_stress_formulas() -> None:
    if os.environ.get(OPT_IN) != "1":
        pytest.skip(f"set {OPT_IN}=1 only for the privileged calibration run")
    assert os.geteuid() == 0, "privileged formula calibration must run as root"

    collector = required_file("AMBIT_STRESS_FORMULA_COLLECTOR")
    bpf_object = required_file("AMBIT_STRESS_FORMULA_OBJECT")
    workload = required_file("AMBIT_STRESS_FORMULA_WORKLOAD")
    bpftool = required_file("AMBIT_BPFTOOL")
    output_root = Path(
        os.environ.get("AMBIT_STRESS_FORMULA_OUTPUT_ROOT", "/var/tmp")
    ).resolve()
    assert output_root.is_dir()
    retained = Path(
        tempfile.mkdtemp(prefix="ambit-stress-formula-", dir=output_root)
    )
    before = bpf_inventory(bpftool)
    cgroups: list[Path] = []
    finals: list[Path] = []

    try:
        for case in CASES:
            cgroup = Path(
                "/sys/fs/cgroup/"
                f"ambit-stress-{case['profile']}-{os.getpid()}-"
                f"{uuid.uuid4().hex[:8]}"
            )
            cgroup.mkdir(mode=0o700)
            cgroups.append(cgroup)
            finals.append(
                exercise_case(
                    collector=collector,
                    bpf_object=bpf_object,
                    workload=workload,
                    cgroup=cgroup,
                    output_root=retained,
                    case=case,
                )
            )
            cgroup.rmdir()
            cgroups.remove(cgroup)
    finally:
        for cgroup in reversed(cgroups):
            if cgroup.exists():
                cgroup.rmdir()

    assert bpf_inventory(bpftool) == before
    assert len(finals) == len(CASES)
    print(f"retained stress-formula evidence: {retained}")
