from __future__ import annotations

import os
import sys
import tempfile
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.ambit.process_sensor_calibration_linux import (
    LinuxCalibrationConfiguration,
    make_linux_calibration_executor,
)
from src.ambit.process_sensor_calibration_linux_system import (
    SystemLinuxBackendConfiguration,
    SystemLinuxCalibrationBackend,
)
from src.ambit.process_sensor_calibration_run import execute_calibration_run
from src.ambit.schemas.process_sensor_calibration import (
    CalibrationFailure,
    CalibrationStage,
    CalibrationTraceDisposition,
    ProcessSensorCalibrationCell,
    ProcessStressWorkload,
    StressWorkloadProfile,
)
from src.ambit.schemas.process_sensor_records import ProcessSensorScopeMatch
from src.ambit.schemas.run_artifacts import (
    ControllerKind,
    ControllerTermination,
    FrozenInput,
    RunPlan,
    TaskResult,
    TraceQuality,
    VersionedReference,
)
from src.ambit.storage.json_process_sensor_calibration import (
    calibration_cell_sha256,
    read_calibration_provenance,
    read_calibration_result,
)
from src.ambit.storage.json_run_artifacts import read_run_outcome


pytestmark = pytest.mark.skipif(
    not sys.platform.startswith("linux"),
    reason="requires the privileged Linux/libbpf calibration environment",
)

OPT_IN = "AMBIT_RUN_PRIVILEGED_LINUX_EXECUTOR_CALIBRATION"


def required_file(variable: str) -> Path:
    configured = os.environ.get(variable)
    if not configured:
        pytest.fail(f"set {variable} for privileged Linux executor calibration")
    path = Path(configured).resolve()
    if not path.is_file():
        pytest.fail(f"{variable} is not a file: {path}")
    return path


def ref(identifier: str) -> VersionedReference:
    return VersionedReference(identifier, "0.1")


class Clock:
    def __init__(self) -> None:
        self.value = datetime.now(timezone.utc)

    def __call__(self) -> datetime:
        current = self.value
        self.value += timedelta(microseconds=1)
        return current


def calibration_cell(scope: ProcessSensorScopeMatch) -> ProcessSensorCalibrationCell:
    workload = ProcessStressWorkload(
        profile=StressWorkloadProfile.SEQUENTIAL,
        operation_count=3,
    )
    return ProcessSensorCalibrationCell(
        cell_id=f"white-lion-small-{scope.value}",
        stage=CalibrationStage.CORRECTNESS,
        workload=workload,
        scope_match=scope,
        ring_capacity_bytes=1 << 20,
        drain_interval_microseconds=10_000,
        workload_cpu=0,
        collector_cpu=1,
        timeout_seconds=30,
        expected_events=workload.expected_events,
    )


def deliberately_inadequate_cell() -> ProcessSensorCalibrationCell:
    workload = ProcessStressWorkload(
        profile=StressWorkloadProfile.BURST,
        operation_count=256,
        burst_size=256,
    )
    return ProcessSensorCalibrationCell(
        cell_id="white-lion-deliberate-loss",
        stage=CalibrationStage.BOUNDARY,
        workload=workload,
        scope_match=ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS,
        ring_capacity_bytes=4096,
        drain_interval_microseconds=1_000_000,
        workload_cpu=0,
        collector_cpu=1,
        timeout_seconds=30,
        expected_events=workload.expected_events,
    )


def run_plan(
    run_id: str,
    selected: ProcessSensorCalibrationCell,
    repeat: int,
    created_at_utc: datetime,
) -> RunPlan:
    return RunPlan(
        run_id=run_id,
        run_label=f"white_lion_linux_executor_{selected.scope_match.value}",
        created_at_utc=created_at_utc,
        task=ref("process-sensor-calibration-cell"),
        contract=ref("process-sensor-calibration-contract"),
        result_validator=ref("process-sensor-calibration-validator"),
        controller_kind=ControllerKind.DETERMINISTIC,
        decision_policy=ref("fixed-calibration-cell"),
        runtime_profile=ref("white-lion-direct-root-calibration"),
        inputs=(
            FrozenInput(
                logical_name="calibration_cell",
                relative_path="input/calibration-cell.json",
                sha256=calibration_cell_sha256(selected),
            ),
        ),
        component_versions=(
            ref("process-lifecycle-collector"),
            ref("process-stress-workload"),
            ref("linux-calibration-launcher"),
            ref("linux-cgroup-identity-probe"),
        ),
        experimental_repeat=repeat,
    )


def test_real_linux_executor_seals_exact_and_descendant_runs() -> None:
    if os.environ.get(OPT_IN) != "1":
        pytest.skip(f"set {OPT_IN}=1 only for the privileged calibration run")
    assert os.geteuid() == 0, "privileged Linux executor calibration must run as root"

    collector = required_file("AMBIT_LINUX_CALIBRATION_COLLECTOR")
    bpf_object = required_file("AMBIT_LINUX_CALIBRATION_BPF_OBJECT")
    workload = required_file("AMBIT_LINUX_CALIBRATION_WORKLOAD")
    launcher = required_file("AMBIT_LINUX_CALIBRATION_LAUNCHER")
    cgroup_probe = required_file("AMBIT_LINUX_CALIBRATION_CGROUP_PROBE")
    bpftool = required_file("AMBIT_BPFTOOL")
    output_parent = Path(
        os.environ.get("AMBIT_LINUX_CALIBRATION_OUTPUT_ROOT", "/var/tmp")
    ).resolve()
    assert output_parent.is_dir()
    retained = Path(
        tempfile.mkdtemp(prefix="ambit-linux-executor-", dir=output_parent)
    )
    print(f"retained Linux executor evidence: {retained}")

    backend = SystemLinuxCalibrationBackend(
        SystemLinuxBackendConfiguration(
            launcher_executable=launcher,
            cgroup_probe_executable=cgroup_probe,
            bpftool_executable=bpftool,
            boot_id_path=Path("/proc/sys/kernel/random/boot_id"),
            kernel_btf_path=Path("/sys/kernel/btf/vmlinux"),
            launch_timeout_seconds=10,
        )
    )
    clock = Clock()
    executor = make_linux_calibration_executor(
        LinuxCalibrationConfiguration(
            collector_executable=collector,
            bpf_object=bpf_object,
            workload_executable=workload,
            cgroup_parent=Path("/sys/fs/cgroup"),
            cluster_name="white-lion",
            readiness_timeout_seconds=10,
            stop_timeout_seconds=15,
            collector_version=ref("process-lifecycle-collector"),
            validator_version=ref("process-sensor-calibration-validator"),
        ),
        backend=backend,
        clock=clock,
    )

    for repeat, scope in enumerate(
        (
            ProcessSensorScopeMatch.EXACT,
            ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS,
        ),
        start=1,
    ):
        selected = calibration_cell(scope)
        run_id = f"ambit-calibration-{scope.value}-{uuid.uuid4().hex}"
        final = execute_calibration_run(
            root=retained,
            plan=run_plan(run_id, selected, repeat, clock()),
            cell=selected,
            executor=executor,
            clock=clock,
        )

        result = read_calibration_result(
            final / "derived/calibration-validation.json"
        )
        provenance = read_calibration_provenance(final / "raw/provenance.json")
        assert result.trace_disposition is CalibrationTraceDisposition.CLEAN
        assert result.observed_events == selected.expected_events
        assert result.failures == ()
        assert not Path(provenance.target_cgroup_path).exists()
        if scope is ProcessSensorScopeMatch.EXACT:
            assert provenance.workload_cgroup_path == provenance.target_cgroup_path
            assert provenance.workload_cgroup_id == provenance.target_cgroup_id
        else:
            assert Path(provenance.workload_cgroup_path).parent == Path(
                provenance.target_cgroup_path
            )
            assert provenance.workload_cgroup_id != provenance.target_cgroup_id


def test_real_linux_executor_detects_and_seals_deliberate_loss() -> None:
    if os.environ.get(OPT_IN) != "1":
        pytest.skip(f"set {OPT_IN}=1 only for the privileged calibration run")
    assert os.geteuid() == 0, "privileged Linux executor calibration must run as root"

    collector = required_file("AMBIT_LINUX_CALIBRATION_COLLECTOR")
    bpf_object = required_file("AMBIT_LINUX_CALIBRATION_BPF_OBJECT")
    workload = required_file("AMBIT_LINUX_CALIBRATION_WORKLOAD")
    launcher = required_file("AMBIT_LINUX_CALIBRATION_LAUNCHER")
    cgroup_probe = required_file("AMBIT_LINUX_CALIBRATION_CGROUP_PROBE")
    bpftool = required_file("AMBIT_BPFTOOL")
    output_parent = Path(
        os.environ.get("AMBIT_LINUX_CALIBRATION_OUTPUT_ROOT", "/var/tmp")
    ).resolve()
    assert output_parent.is_dir()
    retained = Path(
        tempfile.mkdtemp(prefix="ambit-linux-loss-detection-", dir=output_parent)
    )
    print(f"retained Linux loss-detection evidence: {retained}")

    backend = SystemLinuxCalibrationBackend(
        SystemLinuxBackendConfiguration(
            launcher_executable=launcher,
            cgroup_probe_executable=cgroup_probe,
            bpftool_executable=bpftool,
            boot_id_path=Path("/proc/sys/kernel/random/boot_id"),
            kernel_btf_path=Path("/sys/kernel/btf/vmlinux"),
            launch_timeout_seconds=10,
        )
    )
    clock = Clock()
    executor = make_linux_calibration_executor(
        LinuxCalibrationConfiguration(
            collector_executable=collector,
            bpf_object=bpf_object,
            workload_executable=workload,
            cgroup_parent=Path("/sys/fs/cgroup"),
            cluster_name="white-lion",
            readiness_timeout_seconds=10,
            stop_timeout_seconds=15,
            collector_version=ref("process-lifecycle-collector"),
            validator_version=ref("process-sensor-calibration-validator"),
        ),
        backend=backend,
        clock=clock,
    )

    selected = deliberately_inadequate_cell()
    run_id = f"ambit-calibration-deliberate-loss-{uuid.uuid4().hex}"
    final = execute_calibration_run(
        root=retained,
        plan=run_plan(run_id, selected, 1, clock()),
        cell=selected,
        executor=executor,
        clock=clock,
    )

    result = read_calibration_result(final / "derived/calibration-validation.json")
    provenance = read_calibration_provenance(final / "raw/provenance.json")
    outcome = read_run_outcome(final / "run-outcome.json")

    assert result.workload_completed
    assert result.trace_disposition is CalibrationTraceDisposition.DETECTED_INCOMPLETE
    assert CalibrationFailure.RING_RESERVATION_LOSS in result.failures
    assert CalibrationFailure.EVENT_COUNT_MISMATCH in result.failures
    assert result.observed_events != selected.expected_events
    assert outcome.controller_termination is ControllerTermination.COMPLETED
    assert outcome.task_result is TaskResult.FAIL
    assert outcome.trace_quality is TraceQuality.FAIL
    assert not Path(provenance.target_cgroup_path).exists()
    assert final.is_dir()
    assert not final.with_name(f"{run_id}.partial").exists()
    for relative_path in (
        "raw/process.jsonl",
        "raw/workload.json",
        "raw/collector.stderr",
        "raw/workload.stderr",
        "raw/provenance.json",
        "derived/calibration-validation.json",
        "evidence-manifest.json",
        "run-outcome.json",
    ):
        assert (final / relative_path).is_file()
