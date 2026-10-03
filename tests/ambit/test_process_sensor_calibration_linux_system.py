from __future__ import annotations

import json
import os
import stat
import textwrap
from datetime import datetime, timezone
from dataclasses import replace
from pathlib import Path

import pytest

import src.ambit.process_sensor_calibration_linux_system as linux_system

from src.ambit.process_sensor_calibration_linux import (
    CollectorLaunchRequest,
    LinuxCalibrationConfiguration,
    WorkloadLaunchRequest,
    make_linux_calibration_executor,
)
from src.ambit.process_sensor_calibration_linux_system import (
    LinuxCalibrationSystemError,
    SystemCollectorHandle,
    SystemLinuxCalibrationBackend,
    SystemLinuxBackendConfiguration,
    build_collector_command,
    build_workload_command,
    parse_bpf_inventory,
    parse_cgroup_identity,
    parse_launch_status,
)
from src.ambit.schemas.process_sensor_calibration import (
    CalibrationTraceDisposition,
    PeakEventCounts,
    ProcessSensorCalibrationResult,
    ProcessSensorCalibrationCell,
    CalibrationStage,
    ProcessStressWorkload,
    StressWorkloadProfile,
)
from src.ambit.process_sensor_calibration_run import CalibrationExecutionContext
from src.ambit.schemas.run_artifacts import (
    ControllerKind,
    FrozenInput,
    RunPlan,
    VersionedReference,
)
from src.ambit.storage.json_process_sensor_calibration import calibration_cell_sha256
from src.ambit.schemas.process_sensor_records import ProcessSensorScopeMatch


LAUNCHER = Path("/opt/ambit/ambit-calibration-launch-v01")


def collector_request() -> CollectorLaunchRequest:
    return CollectorLaunchRequest(
        executable=Path("/opt/ambit/ambit-process-collector-v01"),
        bpf_object=Path("/opt/ambit/process-lifecycle-v01.bpf.o"),
        cluster_name="white-lion",
        target_cgroup=Path("/sys/fs/cgroup/ambit/run-001"),
        scope_match=ProcessSensorScopeMatch.EXACT,
        ring_capacity_bytes=1 << 20,
        drain_interval_microseconds=10_000,
        cpu=1,
        process_stream_path=Path("/var/tmp/run-001/raw/process.jsonl"),
        stderr_path=Path("/var/tmp/run-001/raw/collector.stderr"),
    )


def workload_request(
    workload: ProcessStressWorkload | None = None,
) -> WorkloadLaunchRequest:
    return WorkloadLaunchRequest(
        executable=Path("/opt/ambit/process-stress-workload-v01"),
        workload=workload
        or ProcessStressWorkload(
            profile=StressWorkloadProfile.SEQUENTIAL,
            operation_count=3,
        ),
        workload_cgroup=Path("/sys/fs/cgroup/ambit/run-001"),
        cpu=0,
        timeout_seconds=30,
        stdout_path=Path("/var/tmp/run-001/raw/workload.json"),
        stderr_path=Path("/var/tmp/run-001/raw/workload.stderr"),
    )


def test_collector_command_contains_only_frozen_inputs_and_control_fds() -> None:
    command = build_collector_command(
        collector_request(),
        launcher_executable=LAUNCHER,
        launch_status_fd=8,
        collector_ready_fd=9,
    )

    assert command == (
        str(LAUNCHER),
        "--cpu",
        "1",
        "--status-fd",
        "8",
        "--",
        "/opt/ambit/ambit-process-collector-v01",
        "--bpf-object",
        "/opt/ambit/process-lifecycle-v01.bpf.o",
        "--cluster",
        "white-lion",
        "--target-cgroup",
        "/sys/fs/cgroup/ambit/run-001",
        "--scope",
        "exact",
        "--ring-capacity-bytes",
        "1048576",
        "--drain-interval-us",
        "10000",
        "--ready-fd",
        "9",
        "--output-directory",
        "/var/tmp/run-001/raw",
        "--partial-name",
        "process.partial",
        "--final-name",
        "process.jsonl",
    )


@pytest.mark.parametrize(
    ("workload", "arguments"),
    [
        (
            ProcessStressWorkload(
                profile=StressWorkloadProfile.SEQUENTIAL,
                operation_count=3,
            ),
            ("--profile", "sequential", "--operations", "3"),
        ),
        (
            ProcessStressWorkload(
                profile=StressWorkloadProfile.BURST,
                operation_count=5,
                burst_size=3,
            ),
            (
                "--profile",
                "burst",
                "--operations",
                "5",
                "--burst-size",
                "3",
            ),
        ),
        (
            ProcessStressWorkload(
                profile=StressWorkloadProfile.EXEC_HEAVY,
                worker_count=2,
                execs_per_worker=3,
            ),
            (
                "--profile",
                "exec-heavy",
                "--workers",
                "2",
                "--execs-per-worker",
                "3",
            ),
        ),
    ],
)
def test_workload_command_is_derived_from_each_frozen_profile(
    workload: ProcessStressWorkload, arguments: tuple[str, ...]
) -> None:
    request = workload_request(workload)

    command = build_workload_command(
        request,
        launcher_executable=LAUNCHER,
        launch_status_fd=10,
    )

    assert command == (
        str(LAUNCHER),
        "--cpu",
        "0",
        "--status-fd",
        "10",
        "--",
        "/opt/ambit/process-stress-workload-v01",
        "--cgroup",
        "/sys/fs/cgroup/ambit/run-001",
        *arguments,
    )


def test_descendant_scope_uses_versioned_collector_spelling() -> None:
    request = replace(
        collector_request(),
        scope_match=ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS,
    )

    command = build_collector_command(
        request,
        launcher_executable=LAUNCHER,
        launch_status_fd=8,
        collector_ready_fd=9,
    )

    assert command[command.index("--scope") + 1] == "descendants"


def test_launch_status_is_exact_and_bound_to_the_requested_cpu() -> None:
    assert parse_launch_status(
        b"ambit-calibration-launch-ready-v0.1 cpu=7\n", requested_cpu=7
    ) == (7,)

    for payload in (
        b"ambit-calibration-launch-ready-v0.1 cpu=8\n",
        b"ambit-calibration-launch-ready-v0.1 cpu=7\ntrailing",
        b"ACTIVE\n",
    ):
        with pytest.raises(LinuxCalibrationSystemError):
            parse_launch_status(payload, requested_cpu=7)


def test_cgroup_identity_is_strict_positive_decimal() -> None:
    assert parse_cgroup_identity(b"ambit-cgroup-id-v0.1 12345\n") == 12_345
    for payload in (
        b"ambit-cgroup-id-v0.1 0\n",
        b"ambit-cgroup-id-v0.1 -1\n",
        b"12345\n",
        b"ambit-cgroup-id-v0.1 12345\nextra",
    ):
        with pytest.raises(LinuxCalibrationSystemError):
            parse_cgroup_identity(payload)


def test_bpf_inventory_is_order_independent_and_filters_to_ambit_objects() -> None:
    programs = json.dumps(
        [
            {"id": 9, "name": "unrelated"},
            {"id": 3, "name": "on_process_exit"},
            {"id": 2, "name": "ambit_extra"},
        ]
    ).encode("utf-8")
    maps = json.dumps(
        [
            {"id": 8, "name": "unrelated_map"},
            {"id": 4, "name": "ambit_scope"},
        ]
    ).encode("utf-8")

    assert parse_bpf_inventory(programs, maps) == (
        "map:4:ambit_scope",
        "prog:2:ambit_extra",
        "prog:3:on_process_exit",
    )


def test_bpf_inventory_ignores_legitimate_unnamed_platform_objects() -> None:
    programs = json.dumps(
        [
            {"id": 3, "type": "cgroup_device"},
            {"id": 4, "type": "cgroup_skb"},
        ]
    ).encode("utf-8")

    assert parse_bpf_inventory(programs, b"[]") == ()


@pytest.mark.parametrize(
    "payload",
    [b"not-json", b"{}", b'[{"name":"ambit_scope"}]', b"[1]"],
)
def test_bpf_inventory_rejects_malformed_or_incomplete_entries(payload: bytes) -> None:
    with pytest.raises(LinuxCalibrationSystemError):
        parse_bpf_inventory(payload, b"[]")


class FinishedCollectorProcess:
    def __init__(self, returncode: int, stdout: bytes = b"") -> None:
        self.returncode = returncode
        self.stdout = stdout
        self.signals: list[int] = []

    def poll(self) -> int:
        return self.returncode

    def send_signal(self, selected: int) -> None:
        self.signals.append(selected)

    def communicate(self, timeout: int) -> tuple[bytes, bytes]:
        assert timeout == 15
        return self.stdout, b""


def stop_backend() -> SystemLinuxCalibrationBackend:
    return SystemLinuxCalibrationBackend(
        SystemLinuxBackendConfiguration(
            launcher_executable=Path("/opt/ambit/launcher"),
            cgroup_probe_executable=Path("/opt/ambit/cgroup-probe"),
            bpftool_executable=Path("/opt/ambit/bpftool"),
            boot_id_path=Path("/proc/sys/kernel/random/boot_id"),
            kernel_btf_path=Path("/sys/kernel/btf/vmlinux"),
            launch_timeout_seconds=10,
        )
    )


@pytest.mark.parametrize("returncode", [0, 4])
def test_collector_stop_accepts_both_finalized_exit_codes(returncode: int) -> None:
    process = FinishedCollectorProcess(returncode)
    handle = SystemCollectorHandle(
        process=process,  # type: ignore[arg-type]
        ready_read_fd=-1,
        actual_affinity=(1,),
    )

    assert stop_backend().stop_collector(handle, timeout_seconds=15)
    assert process.signals == []


@pytest.mark.parametrize("returncode", [2, 3, 5, -9])
def test_collector_stop_rejects_nonfinalized_or_unexpected_exit_codes(
    returncode: int,
) -> None:
    process = FinishedCollectorProcess(returncode)
    handle = SystemCollectorHandle(
        process=process,  # type: ignore[arg-type]
        ready_read_fd=-1,
        actual_affinity=(1,),
    )

    assert not stop_backend().stop_collector(handle, timeout_seconds=15)


@pytest.mark.parametrize("returncode", [0, 4])
def test_collector_stop_rejects_stdout_even_after_finalization(returncode: int) -> None:
    process = FinishedCollectorProcess(returncode, stdout=b"unexpected\n")
    handle = SystemCollectorHandle(
        process=process,  # type: ignore[arg-type]
        ready_read_fd=-1,
        actual_affinity=(1,),
    )

    assert not stop_backend().stop_collector(handle, timeout_seconds=15)


def executable(path: Path, body: str) -> Path:
    path.write_text("#!/usr/bin/env python3\n" + textwrap.dedent(body), encoding="utf-8")
    path.chmod(0o700)
    return path


def ref(identifier: str) -> VersionedReference:
    return VersionedReference(identifier, "0.1")


def integration_cell() -> ProcessSensorCalibrationCell:
    workload = ProcessStressWorkload(
        profile=StressWorkloadProfile.SEQUENTIAL,
        operation_count=3,
    )
    return ProcessSensorCalibrationCell(
        cell_id="system-backend-integration",
        stage=CalibrationStage.CORRECTNESS,
        workload=workload,
        scope_match=ProcessSensorScopeMatch.EXACT,
        ring_capacity_bytes=1 << 20,
        drain_interval_microseconds=10_000,
        workload_cpu=0,
        collector_cpu=1,
        timeout_seconds=5,
        expected_events=workload.expected_events,
    )


def integration_context(
    tmp_path: Path, selected: ProcessSensorCalibrationCell
) -> CalibrationExecutionContext:
    run_directory = tmp_path / "run.partial"
    (run_directory / "raw").mkdir(parents=True)
    plan = RunPlan(
        run_id="run-001",
        run_label="system_backend_integration",
        created_at_utc=datetime(2026, 10, 3, 12, 0, tzinfo=timezone.utc),
        task=ref("calibration"),
        contract=ref("calibration-contract"),
        result_validator=ref("calibration-validator"),
        controller_kind=ControllerKind.DETERMINISTIC,
        decision_policy=ref("fixed-cell"),
        runtime_profile=ref("fake-linux"),
        inputs=(
            FrozenInput(
                logical_name="calibration_cell",
                relative_path="input/calibration-cell.json",
                sha256=calibration_cell_sha256(selected),
            ),
        ),
        component_versions=(ref("collector"), ref("workload")),
        experimental_repeat=1,
    )
    return CalibrationExecutionContext(
        run_directory=run_directory,
        process_stream_path=run_directory / "raw/process.jsonl",
        workload_record_path=run_directory / "raw/workload.json",
        collector_stderr_path=run_directory / "raw/collector.stderr",
        workload_stderr_path=run_directory / "raw/workload.stderr",
        plan=plan,
        cell=selected,
    )


def test_system_backend_composes_real_pipes_processes_and_private_files(
    tmp_path: Path,
) -> None:
    launcher = executable(
        tmp_path / "launcher",
        """
        import os, sys
        cpu = int(sys.argv[sys.argv.index("--cpu") + 1])
        fd = int(sys.argv[sys.argv.index("--status-fd") + 1])
        split = sys.argv.index("--")
        os.write(fd, f"ambit-calibration-launch-ready-v0.1 cpu={cpu}\\n".encode())
        os.close(fd)
        os.execv(sys.argv[split + 1], sys.argv[split + 1:])
        """,
    )
    collector = executable(
        tmp_path / "collector",
        """
        import os, signal, sys, time
        def value(name): return sys.argv[sys.argv.index(name) + 1]
        output = value("--output-directory")
        partial = os.path.join(output, value("--partial-name"))
        final = os.path.join(output, value("--final-name"))
        fd = os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.write(fd, b"{}\\n")
        os.close(fd)
        def stop(signum, frame):
            os.rename(partial, final)
            raise SystemExit(0)
        signal.signal(signal.SIGTERM, stop)
        ready = int(value("--ready-fd"))
        os.write(ready, b"ambit-process-collector-ready-v0.1\\n")
        os.close(ready)
        while True: time.sleep(0.05)
        """,
    )
    workload = executable(
        tmp_path / "workload",
        """
        print('{"schema_version":"fake-workload"}', flush=True)
        """,
    )
    probe = executable(
        tmp_path / "probe",
        """
        import sys
        path = sys.argv[sys.argv.index("--cgroup") + 1]
        print("ambit-cgroup-id-v0.1", 12346 if path.endswith("worker") else 12345)
        """,
    )
    bpftool = executable(
        tmp_path / "bpftool",
        """
        print("[]")
        """,
    )
    boot_id = tmp_path / "boot_id"
    boot_id.write_text("292742ba-1227-4ef5-972e-12856c2032cd\n", encoding="ascii")
    btf = tmp_path / "vmlinux"
    btf.write_bytes(b"fake-btf")
    cgroup_parent = tmp_path / "cgroups"
    cgroup_parent.mkdir()
    selected = integration_cell()
    execution_context = integration_context(tmp_path, selected)
    captured: dict[str, object] = {}

    def validator(**kwargs: object) -> ProcessSensorCalibrationResult:
        captured.update(kwargs)
        return ProcessSensorCalibrationResult(
            run_id="run-001",
            calibration_cell_sha256=calibration_cell_sha256(selected),
            workload_completed=True,
            trace_disposition=CalibrationTraceDisposition.CLEAN,
            observed_events=selected.expected_events,
            event_span_nanoseconds=1,
            peak_event_counts=PeakEventCounts(1, 1, 1),
            failures=(),
        )

    backend = SystemLinuxCalibrationBackend(
        SystemLinuxBackendConfiguration(
            launcher_executable=launcher,
            cgroup_probe_executable=probe,
            bpftool_executable=bpftool,
            boot_id_path=boot_id,
            kernel_btf_path=btf,
            launch_timeout_seconds=2,
        )
    )
    executor = make_linux_calibration_executor(
        LinuxCalibrationConfiguration(
            collector_executable=collector,
            bpf_object=btf,
            workload_executable=workload,
            cgroup_parent=cgroup_parent,
            cluster_name="white-lion",
            readiness_timeout_seconds=2,
            stop_timeout_seconds=2,
            collector_version=ref("collector"),
            validator_version=ref("validator"),
        ),
        backend=backend,
        validator=validator,
        clock=lambda: datetime(2026, 10, 3, 12, 1, tzinfo=timezone.utc),
    )

    output = executor(execution_context)

    assert output.validation_result.trace_disposition is CalibrationTraceDisposition.CLEAN
    assert captured["execution_failures"] == ()
    assert not (cgroup_parent / "run-001").exists()
    for path in (
        execution_context.process_stream_path,
        execution_context.workload_record_path,
        execution_context.collector_stderr_path,
        execution_context.workload_stderr_path,
    ):
        assert path.is_file()
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert execution_context.collector_stderr_path.read_bytes() == b""
    assert execution_context.workload_stderr_path.read_bytes() == b""
    assert output.provenance.actual_collector_affinity == (1,)
    assert output.provenance.actual_workload_affinity == (0,)


@pytest.mark.parametrize("operation", ["collector", "workload"])
def test_spawn_failure_closes_every_owned_control_descriptor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    launcher = executable(tmp_path / "launcher", "raise SystemExit(0)\n")
    probe = executable(tmp_path / "probe", "raise SystemExit(0)\n")
    bpftool = executable(tmp_path / "bpftool", "print('[]')\n")
    boot_id = tmp_path / "boot_id"
    boot_id.write_text("292742ba-1227-4ef5-972e-12856c2032cd\n", encoding="ascii")
    btf = tmp_path / "vmlinux"
    btf.write_bytes(b"fake-btf")
    backend = SystemLinuxCalibrationBackend(
        SystemLinuxBackendConfiguration(
            launcher_executable=launcher,
            cgroup_probe_executable=probe,
            bpftool_executable=bpftool,
            boot_id_path=boot_id,
            kernel_btf_path=btf,
            launch_timeout_seconds=1,
        )
    )
    supplied = [(101, 102), (103, 104)]
    closed: list[int] = []
    monkeypatch.setattr(linux_system.os, "pipe", lambda: supplied.pop(0))
    monkeypatch.setattr(linux_system.os, "close", closed.append)

    def fail_spawn(*args: object, **kwargs: object) -> None:
        raise OSError("spawn failed")

    monkeypatch.setattr(linux_system.subprocess, "Popen", fail_spawn)
    expected = [101, 102, 103, 104] if operation == "collector" else [101, 102]

    with pytest.raises(LinuxCalibrationSystemError, match="cannot start"):
        if operation == "collector":
            backend.start_collector(
                replace(
                    collector_request(),
                    process_stream_path=tmp_path / "process.jsonl",
                    stderr_path=tmp_path / "collector.stderr",
                )
            )
        else:
            backend.run_workload(
                replace(
                    workload_request(),
                    stdout_path=tmp_path / "workload.json",
                    stderr_path=tmp_path / "workload.stderr",
                )
            )

    assert sorted(closed) == expected
