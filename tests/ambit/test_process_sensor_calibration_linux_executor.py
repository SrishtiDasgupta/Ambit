from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.process_sensor_calibration_linux import (
    CollectorLaunchRequest,
    LinuxCalibrationConfiguration,
    LinuxHostIdentity,
    WorkloadLaunchRequest,
    make_linux_calibration_executor,
)
from src.ambit.process_sensor_calibration_run import CalibrationExecutionContext
from src.ambit.schemas.process_sensor_calibration import (
    CalibrationFailure,
    CalibrationStage,
    CalibrationTraceDisposition,
    PeakEventCounts,
    ProcessEventCounts,
    ProcessSensorCalibrationCell,
    ProcessSensorCalibrationResult,
    ProcessStressWorkload,
    StressWorkloadProfile,
)
from src.ambit.schemas.process_sensor_records import ProcessSensorScopeMatch
from src.ambit.schemas.run_artifacts import (
    ControllerKind,
    FrozenInput,
    RunPlan,
    VersionedReference,
)
from src.ambit.storage.json_process_sensor_calibration import (
    calibration_cell_sha256,
)


NOW = datetime(2026, 10, 3, 12, 0, tzinfo=timezone.utc)
SHA_A = "a" * 64
SHA_B = "b" * 64


def ref(identifier: str) -> VersionedReference:
    return VersionedReference(identifier, "0.1")


def cell(
    scope: ProcessSensorScopeMatch = ProcessSensorScopeMatch.EXACT,
) -> ProcessSensorCalibrationCell:
    workload = ProcessStressWorkload(
        profile=StressWorkloadProfile.SEQUENTIAL,
        operation_count=3,
    )
    return ProcessSensorCalibrationCell(
        cell_id="correctness-sequential-1m-10ms",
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


def context(tmp_path: Path, selected: ProcessSensorCalibrationCell) -> CalibrationExecutionContext:
    run_directory = tmp_path / "calibration-run-001.partial"
    (run_directory / "raw").mkdir(parents=True)
    plan = RunPlan(
        run_id="calibration-run-001",
        run_label="correctness_sequential_repeat-001",
        created_at_utc=NOW,
        task=ref("process-sensor-calibration-cell"),
        contract=ref("process-sensor-calibration-contract"),
        result_validator=ref("process-sensor-calibration-validator"),
        controller_kind=ControllerKind.DETERMINISTIC,
        decision_policy=ref("fixed-calibration-cell"),
        runtime_profile=ref("white-lion-process-sensor-calibration"),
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


def configuration(tmp_path: Path) -> LinuxCalibrationConfiguration:
    paths = []
    for name in ("collector", "sensor.bpf.o", "workload"):
        path = tmp_path / name
        path.write_bytes(name.encode("ascii"))
        paths.append(path)
    return LinuxCalibrationConfiguration(
        collector_executable=paths[0],
        bpf_object=paths[1],
        workload_executable=paths[2],
        cgroup_parent=Path("/sys/fs/cgroup/ambit-calibration"),
        cluster_name="white-lion",
        readiness_timeout_seconds=5,
        stop_timeout_seconds=10,
        collector_version=ref("process-lifecycle-collector"),
        validator_version=ref("process-sensor-calibration-validator"),
    )


@dataclass(frozen=True)
class Handle:
    actual_affinity: tuple[int, ...]


class FakeBackend:
    def __init__(self) -> None:
        self.calls: list[object] = []
        self.created: list[Path] = []
        self.ids: dict[Path, int] = {}
        self.before_inventory = ("program-a", "map-a")
        self.after_inventory = self.before_inventory
        self.stop_clean = True
        self.cleanup_clean = True
        self.fail_at: str | None = None
        self.inventory_calls = 0

    def bpf_inventory(self) -> tuple[str, ...]:
        self.calls.append("inventory")
        self.inventory_calls += 1
        return (
            self.before_inventory
            if self.inventory_calls == 1
            else self.after_inventory
        )

    def host_identity(self) -> LinuxHostIdentity:
        self.calls.append("host")
        return LinuxHostIdentity(
            node_name="white-lion-node3",
            boot_id="292742ba-1227-4ef5-972e-12856c2032cd",
            kernel_release="5.15.0-194-generic",
            kernel_btf_sha256=SHA_A,
        )

    def create_cgroup(self, path: Path) -> None:
        self.calls.append(("create", path))
        self.created.append(path)
        self.ids[path] = 12_345 + len(self.ids)

    def cgroup_id(self, path: Path) -> int:
        self.calls.append(("id", path))
        return self.ids[path]

    def start_collector(self, request: CollectorLaunchRequest) -> Handle:
        self.calls.append(("start", request))
        if self.fail_at == "start":
            raise RuntimeError("collector start failed")
        request.process_stream_path.write_text("{}\n", encoding="utf-8")
        request.stderr_path.write_text("", encoding="utf-8")
        return Handle((request.cpu,))

    def wait_collector_ready(self, handle: Handle, timeout_seconds: int) -> None:
        self.calls.append(("ready", handle, timeout_seconds))
        if self.fail_at == "ready":
            raise RuntimeError("readiness failed")

    def run_workload(self, request: WorkloadLaunchRequest) -> tuple[int, ...]:
        self.calls.append(("workload", request))
        if self.fail_at == "workload":
            raise RuntimeError("workload failed")
        request.stdout_path.write_text("{}\n", encoding="utf-8")
        request.stderr_path.write_text("", encoding="utf-8")
        return (request.cpu,)

    def stop_collector(self, handle: Handle, timeout_seconds: int) -> bool:
        self.calls.append(("stop", handle, timeout_seconds))
        return self.stop_clean

    def remove_cgroup(self, path: Path) -> bool:
        self.calls.append(("remove", path))
        return self.cleanup_clean


class FakeValidator:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []

    def __call__(self, **kwargs: object) -> ProcessSensorCalibrationResult:
        self.calls.append(kwargs)
        selected = kwargs["cell"]
        assert isinstance(selected, ProcessSensorCalibrationCell)
        failures = tuple(kwargs["execution_failures"])
        return ProcessSensorCalibrationResult(
            run_id=str(kwargs["run_id"]),
            calibration_cell_sha256=calibration_cell_sha256(selected),
            workload_completed=True,
            trace_disposition=(
                CalibrationTraceDisposition.DETECTED_INCOMPLETE
                if failures
                else CalibrationTraceDisposition.CLEAN
            ),
            observed_events=selected.expected_events,
            event_span_nanoseconds=1,
            peak_event_counts=PeakEventCounts(1, 1, 1),
            failures=failures,
        )


def test_exact_scope_orders_lifecycle_and_uses_one_cgroup(tmp_path: Path) -> None:
    backend = FakeBackend()
    validator = FakeValidator()
    selected = cell()
    execution_context = context(tmp_path, selected)
    executor = make_linux_calibration_executor(
        configuration(tmp_path), backend=backend, validator=validator, clock=lambda: NOW
    )

    output = executor(execution_context)

    target = Path("/sys/fs/cgroup/ambit-calibration/calibration-run-001")
    assert backend.created == [target]
    start = next(item[1] for item in backend.calls if isinstance(item, tuple) and item[0] == "start")
    workload = next(item[1] for item in backend.calls if isinstance(item, tuple) and item[0] == "workload")
    assert start.target_cgroup == target
    assert start.scope_match is ProcessSensorScopeMatch.EXACT
    assert start.cpu == 1
    assert workload.workload_cgroup == target
    assert workload.cpu == 0
    assert backend.calls.index(("ready", Handle((1,)), 5)) < backend.calls.index(("workload", workload))
    assert backend.calls[-2:] == [("remove", target), "inventory"]
    assert output.provenance.target_cgroup_id == output.provenance.workload_cgroup_id
    assert output.validation_result.trace_disposition is CalibrationTraceDisposition.CLEAN


def test_descendant_scope_creates_child_and_cleans_in_reverse_order(tmp_path: Path) -> None:
    backend = FakeBackend()
    validator = FakeValidator()
    selected = cell(ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS)
    executor = make_linux_calibration_executor(
        configuration(tmp_path), backend=backend, validator=validator, clock=lambda: NOW
    )

    output = executor(context(tmp_path, selected))

    target = Path("/sys/fs/cgroup/ambit-calibration/calibration-run-001")
    worker = target / "worker"
    assert backend.created == [target, worker]
    assert backend.calls[-3:] == [("remove", worker), ("remove", target), "inventory"]
    assert output.provenance.target_cgroup_path == str(target)
    assert output.provenance.workload_cgroup_path == str(worker)
    assert output.provenance.target_cgroup_id != output.provenance.workload_cgroup_id


def test_cleanup_and_bpf_inventory_failures_reach_validator(tmp_path: Path) -> None:
    backend = FakeBackend()
    backend.cleanup_clean = False
    backend.after_inventory = ("leaked-program",)
    validator = FakeValidator()
    executor = make_linux_calibration_executor(
        configuration(tmp_path), backend=backend, validator=validator, clock=lambda: NOW
    )

    output = executor(context(tmp_path, cell()))

    assert output.validation_result.failures == (
        CalibrationFailure.BPF_INVENTORY_CHANGED,
        CalibrationFailure.CGROUP_CLEANUP_FAILED,
    )


def test_collector_stop_failure_reaches_validator(tmp_path: Path) -> None:
    backend = FakeBackend()
    backend.stop_clean = False
    validator = FakeValidator()
    executor = make_linux_calibration_executor(
        configuration(tmp_path), backend=backend, validator=validator, clock=lambda: NOW
    )

    output = executor(context(tmp_path, cell()))

    assert output.validation_result.failures == (
        CalibrationFailure.COLLECTOR_STOP_FAILED,
    )


@pytest.mark.parametrize("failure_point", ["start", "ready", "workload"])
def test_exception_still_stops_started_collector_and_cleans_cgroups(
    tmp_path: Path, failure_point: str
) -> None:
    backend = FakeBackend()
    backend.fail_at = failure_point
    validator = FakeValidator()
    executor = make_linux_calibration_executor(
        configuration(tmp_path), backend=backend, validator=validator, clock=lambda: NOW
    )

    with pytest.raises(RuntimeError, match="failed"):
        executor(context(tmp_path, cell()))

    operation_names = [item[0] if isinstance(item, tuple) else item for item in backend.calls]
    if failure_point == "start":
        assert "stop" not in operation_names
    else:
        assert "stop" in operation_names
    assert "remove" in operation_names
    assert operation_names[-1] == "inventory"
    assert validator.calls == []
