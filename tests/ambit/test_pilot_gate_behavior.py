from __future__ import annotations

import hashlib
import os
import shlex
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

import pytest

from src.ambit.schemas.pilot_barrier import (
    PILOT_BARRIER_SCHEMA_V02,
    BarrierCollectorBinding,
    BarrierRecordType,
    BarrierSensorBinding,
    BarrierWorkloadBinding,
    BarrierWriterIdentity,
    BarrierWriterRole,
    PilotBarrierRecord,
)
from src.ambit.storage.pilot_barrier_store import (
    publish_pilot_barrier_record,
    read_pilot_barrier_record,
)


pytestmark = pytest.mark.skipif(
    not sys.platform.startswith("linux"),
    reason="requires Linux /proc, cgroup v2, json-c, and OpenSSL",
)

ROOT = Path(__file__).parents[2]
GATE = ROOT / "src" / "ambit" / "pilot_gate"
SOURCES = [
    GATE / "gate_main_v01.c",
    GATE / "gate_identity_linux_v01.c",
    GATE / "gate_json_v01.c",
    GATE / "gate_store_v01.c",
    GATE / "gate_wait_v01.c",
]
NONCE = "a" * 64
RUN_ID = "pilot-gate-behavior-001"
CLUSTER = "white-lion"


def run(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, check=False, capture_output=True, text=True)


@pytest.fixture(scope="module")
def gate_executable(tmp_path_factory: pytest.TempPathFactory) -> Path:
    build = tmp_path_factory.mktemp("pilot_gate_behavior")
    dependencies = run(["pkg-config", "--cflags", "--libs", "json-c", "openssl"])
    assert dependencies.returncode == 0, dependencies.stderr
    executable = build / "ambit-pilot-gate-v01"
    compiled = run(
        [
            "cc",
            "-std=c11",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-pedantic",
            "-D_POSIX_C_SOURCE=200809L",
            "-I",
            str(GATE),
            *(str(source) for source in SOURCES),
            "-o",
            str(executable),
            *shlex.split(dependencies.stdout),
        ]
    )
    assert compiled.returncode == 0, compiled.stderr
    return executable


@contextmanager
def started_gate(
    gate_executable: Path,
    arguments: list[str],
    *,
    job_id: int,
    step_id: str | None,
) -> Iterator[subprocess.Popen[str]]:
    environment = os.environ.copy()
    environment["SLURM_JOB_ID"] = str(job_id)
    if step_id is None:
        environment.pop("SLURM_STEP_ID", None)
    else:
        environment["SLURM_STEP_ID"] = step_id
    process = subprocess.Popen(
        [str(gate_executable), *arguments],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=environment,
    )
    try:
        yield process
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=2)


def await_ready(root: Path, record_type: BarrierRecordType) -> PilotBarrierRecord:
    deadline = time.monotonic() + 5
    name = {
        BarrierRecordType.JOB_READY: "job-ready.json",
        BarrierRecordType.STEP_READY: "step-ready.json",
    }[record_type]
    while not (root / name).exists():
        assert time.monotonic() < deadline, "compiled gate did not publish ready record"
        time.sleep(0.01)
    return read_pilot_barrier_record(
        root,
        expected_type=record_type,
        expected_run_id=RUN_ID,
        expected_nonce=NONCE,
    )


def admin_writer() -> BarrierWriterIdentity:
    return BarrierWriterIdentity(
        role=BarrierWriterRole.ADMIN_HARNESS,
        host_name="white-lion-login",
        boot_id="11111111-2222-3333-4444-555555555555",
        pid=1234,
        process_start_ticks=5678,
    )


def base_arguments(mode: str, root: Path) -> list[str]:
    return [
        "--mode",
        mode,
        "--coordination-root",
        str(root),
        "--run-id",
        RUN_ID,
        "--nonce",
        NONCE,
        "--cluster-name",
        CLUSTER,
    ]


def publish_job_release(
    root: Path,
    ready: PilotBarrierRecord,
    *,
    dual_sensor: bool = False,
) -> None:
    process = BarrierCollectorBinding(
        sensor_instance_id="process-sensor:behavior-test",
        durable_context_sha256="b" * 64,
    )
    publish_pilot_barrier_record(
        root,
        PilotBarrierRecord(
            run_id=RUN_ID,
            nonce=NONCE,
            record_type=BarrierRecordType.JOB_RELEASE,
            created_at_utc=datetime.now(timezone.utc),
            writer=admin_writer(),
            subject=ready.subject,
            collector_binding=process,
            schema_version=(
                PILOT_BARRIER_SCHEMA_V02 if dual_sensor else ready.schema_version
            ),
            sensor_bindings=(
                (
                    BarrierSensorBinding(
                        channel="filesystem",
                        sensor_instance_id="filesystem-sensor:behavior-test",
                        durable_context_sha256="c" * 64,
                    ),
                    BarrierSensorBinding(
                        channel="process-lifecycle",
                        sensor_instance_id=process.sensor_instance_id,
                        durable_context_sha256=process.durable_context_sha256,
                    ),
                )
                if dual_sensor
                else ()
            ),
        ),
    )


def publish_workload_release(
    root: Path,
    ready: PilotBarrierRecord,
    *,
    sif_sha256: str,
    command: tuple[str, ...],
) -> None:
    publish_pilot_barrier_record(
        root,
        PilotBarrierRecord(
            run_id=RUN_ID,
            nonce=NONCE,
            record_type=BarrierRecordType.WORKLOAD_RELEASE,
            created_at_utc=datetime.now(timezone.utc),
            writer=admin_writer(),
            subject=ready.subject,
            workload_binding=BarrierWorkloadBinding(
                sif_sha256=sif_sha256,
                command_argv=command,
            ),
        ),
    )


def test_job_gate_publishes_canonical_identity_and_accepts_bound_release(
    gate_executable: Path,
    tmp_path: Path,
) -> None:
    root = tmp_path / "job-coordination"
    root.mkdir(mode=0o700)
    arguments = [*base_arguments("job", root), "--", "/usr/bin/true"]

    with started_gate(gate_executable, arguments, job_id=4242, step_id=None) as gate:
        ready = await_ready(root, BarrierRecordType.JOB_READY)
        assert ready.writer.role is BarrierWriterRole.BATCH_GATE
        assert ready.subject.cluster_name == CLUSTER
        assert ready.subject.job_id == 4242
        assert ready.subject.step_id is None
        assert ready.subject.pid == ready.writer.pid == gate.pid
        assert ready.subject.boot_id == ready.writer.boot_id
        assert ready.subject.process_start_ticks == ready.writer.process_start_ticks
        publish_job_release(root, ready)
        stdout, stderr = gate.communicate(timeout=5)

    assert gate.returncode == 0, stderr
    assert stdout == ""
    assert stderr == ""


def test_job_gate_accepts_only_a_complete_dual_sensor_v02_release(
    gate_executable: Path,
    tmp_path: Path,
) -> None:
    root = tmp_path / "dual-sensor-job-coordination"
    root.mkdir(mode=0o700)
    arguments = [*base_arguments("job", root), "--", "/usr/bin/true"]

    with started_gate(gate_executable, arguments, job_id=4246, step_id=None) as gate:
        ready = await_ready(root, BarrierRecordType.JOB_READY)
        publish_job_release(root, ready, dual_sensor=True)
        stdout, stderr = gate.communicate(timeout=5)

    assert gate.returncode == 0, stderr
    assert stdout == ""
    assert stderr == ""


def test_step_gate_accepts_only_the_released_command_and_exact_sif(
    gate_executable: Path,
    tmp_path: Path,
) -> None:
    root = tmp_path / "step-coordination"
    root.mkdir(mode=0o700)
    sif = tmp_path / "pilot.sif"
    sif.write_bytes(b"frozen-pilot-sif\n")
    digest = hashlib.sha256(sif.read_bytes()).hexdigest()
    marker = tmp_path / "executed"
    command = ("/usr/bin/touch", str(marker))
    arguments = [
        *base_arguments("step", root),
        "--sif-path",
        str(sif),
        "--sif-sha256",
        digest,
        "--",
        *command,
    ]

    with started_gate(gate_executable, arguments, job_id=4243, step_id="0") as gate:
        ready = await_ready(root, BarrierRecordType.STEP_READY)
        assert ready.writer.role is BarrierWriterRole.STEP_GATE
        assert ready.subject.step_id == "4243.0"
        publish_workload_release(root, ready, sif_sha256=digest, command=command)
        stdout, stderr = gate.communicate(timeout=5)

    assert gate.returncode == 0, stderr
    assert stdout == ""
    assert stderr == ""
    assert marker.is_file()


def test_step_gate_rejects_a_release_for_a_different_command(
    gate_executable: Path,
    tmp_path: Path,
) -> None:
    root = tmp_path / "changed-command-coordination"
    root.mkdir(mode=0o700)
    sif = tmp_path / "changed-command.sif"
    sif.write_bytes(b"frozen-pilot-sif\n")
    digest = hashlib.sha256(sif.read_bytes()).hexdigest()
    marker = tmp_path / "must-not-exist"
    actual_command = ("/usr/bin/touch", str(marker))
    arguments = [
        *base_arguments("step", root),
        "--sif-path",
        str(sif),
        "--sif-sha256",
        digest,
        "--",
        *actual_command,
    ]

    with started_gate(gate_executable, arguments, job_id=4244, step_id="0") as gate:
        ready = await_ready(root, BarrierRecordType.STEP_READY)
        publish_workload_release(
            root,
            ready,
            sif_sha256=digest,
            command=("/usr/bin/false",),
        )
        stdout, stderr = gate.communicate(timeout=5)

    assert gate.returncode != 0
    assert stdout == ""
    assert not marker.exists()


def test_step_gate_rejects_a_sif_that_does_not_match_the_declared_digest(
    gate_executable: Path,
    tmp_path: Path,
) -> None:
    root = tmp_path / "changed-sif-coordination"
    root.mkdir(mode=0o700)
    sif = tmp_path / "changed.sif"
    sif.write_bytes(b"changed-image\n")
    declared_digest = "d" * 64
    marker = tmp_path / "must-not-exist"
    command = ("/usr/bin/touch", str(marker))
    arguments = [
        *base_arguments("step", root),
        "--sif-path",
        str(sif),
        "--sif-sha256",
        declared_digest,
        "--",
        *command,
    ]

    with started_gate(gate_executable, arguments, job_id=4245, step_id="0") as gate:
        stdout, stderr = gate.communicate(timeout=5)

    assert gate.returncode != 0
    assert stdout == ""
    assert not marker.exists()
    assert list(root.iterdir()) == []
