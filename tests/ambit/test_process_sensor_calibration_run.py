from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.ambit.process_sensor_calibration_run import (
    CalibrationExecutionContext,
    CalibrationExecutionOutput,
    CalibrationRunAssemblyError,
    execute_calibration_run,
)
from src.ambit.schemas.process_sensor_calibration import (
    CalibrationProvenance,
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
    EvidenceSourceRole,
    FrozenInput,
    RunPlan,
    TaskResult,
    TraceQuality,
    VersionedReference,
)
from src.ambit.storage.json_process_sensor_calibration import (
    calibration_cell_sha256,
    read_calibration_cell,
    read_calibration_provenance,
    read_calibration_result,
)
from src.ambit.storage.json_run_artifacts import (
    read_evidence_manifest,
    read_run_outcome,
    read_run_plan,
    sha256_file,
)


SHA_A = "a" * 64
SHA_B = "b" * 64
SHA_C = "c" * 64
SHA_D = "d" * 64
START = datetime(2026, 10, 2, 12, 0, tzinfo=timezone.utc)


def ref(identifier: str) -> VersionedReference:
    return VersionedReference(identifier, "0.1")


def cell() -> ProcessSensorCalibrationCell:
    workload = ProcessStressWorkload(
        profile=StressWorkloadProfile.SEQUENTIAL,
        operation_count=3,
    )
    return ProcessSensorCalibrationCell(
        cell_id="correctness-sequential-1m-10ms",
        stage=CalibrationStage.CORRECTNESS,
        workload=workload,
        scope_match=ProcessSensorScopeMatch.EXACT,
        ring_capacity_bytes=1 << 20,
        drain_interval_microseconds=10_000,
        workload_cpu=0,
        collector_cpu=1,
        timeout_seconds=30,
        expected_events=workload.expected_events,
    )


def plan(value: ProcessSensorCalibrationCell | None = None) -> RunPlan:
    selected = value or cell()
    return RunPlan(
        run_id="calibration-run-001",
        run_label="correctness_sequential_repeat-001",
        created_at_utc=START,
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
        component_versions=(
            ref("process-lifecycle-collector"),
            ref("process-stress-workload"),
        ),
        experimental_repeat=1,
    )


def provenance(
    run_id: str = "calibration-run-001",
    *,
    workload_cgroup_path: str = "/system.slice/ambit-calibration.scope",
    workload_cgroup_id: int = 12345,
) -> CalibrationProvenance:
    return CalibrationProvenance(
        run_id=run_id,
        captured_at_utc=START + timedelta(seconds=1),
        cluster_name="white-lion",
        node_name="white-lion-node3",
        boot_id="292742ba-1227-4ef5-972e-12856c2032cd",
        kernel_release="5.15.0-194-generic",
        kernel_btf_sha256=SHA_A,
        collector_sha256=SHA_B,
        bpf_object_sha256=SHA_C,
        workload_sha256=SHA_D,
        target_cgroup_path="/system.slice/ambit-calibration.scope",
        target_cgroup_id=12345,
        workload_cgroup_path=workload_cgroup_path,
        workload_cgroup_id=workload_cgroup_id,
        requested_workload_cpu=0,
        requested_collector_cpu=1,
        actual_workload_affinity=(0,),
        actual_collector_affinity=(1,),
    )


def result(
    run_id: str = "calibration-run-001",
) -> ProcessSensorCalibrationResult:
    return ProcessSensorCalibrationResult(
        run_id=run_id,
        calibration_cell_sha256=calibration_cell_sha256(cell()),
        workload_completed=True,
        trace_disposition=CalibrationTraceDisposition.CLEAN,
        observed_events=ProcessEventCounts(3, 3, 4),
        event_span_nanoseconds=5_000_000,
        peak_event_counts=PeakEventCounts(4, 10, 10),
        failures=(),
    )


def successful_executor(context: CalibrationExecutionContext) -> CalibrationExecutionOutput:
    # The frozen plan and input must be durable before measured work can begin.
    assert read_run_plan(context.run_directory / "run-plan.json") == context.plan
    assert (
        read_calibration_cell(context.run_directory / "input/calibration-cell.json")
        == context.cell
    )
    context.process_stream_path.write_text(
        '{"record":"process"}\n', encoding="utf-8"
    )
    context.workload_record_path.write_text(
        '{"status":"completed"}\n', encoding="utf-8"
    )
    context.collector_stderr_path.write_text("", encoding="utf-8")
    context.workload_stderr_path.write_text("", encoding="utf-8")
    os.chmod(context.process_stream_path, 0o600)
    os.chmod(context.workload_record_path, 0o600)
    os.chmod(context.collector_stderr_path, 0o600)
    os.chmod(context.workload_stderr_path, 0o600)
    return CalibrationExecutionOutput(
        provenance=provenance(),
        validation_result=result(),
        collector_versions=(ref("process-lifecycle-collector"),),
        producer_versions=(ref("process-sensor-calibration-validator"),),
    )


class Clock:
    def __init__(self) -> None:
        self.current = START + timedelta(seconds=2)

    def __call__(self) -> datetime:
        value = self.current
        self.current += timedelta(seconds=1)
        return value


def test_success_seals_exact_layout_manifest_and_outcome(tmp_path: Path) -> None:
    run_path = execute_calibration_run(
        root=tmp_path,
        plan=plan(),
        cell=cell(),
        executor=successful_executor,
        clock=Clock(),
    )

    assert run_path == tmp_path / "calibration-run-001"
    assert not (tmp_path / "calibration-run-001.partial").exists()
    assert sorted(
        str(path.relative_to(run_path))
        for path in run_path.rglob("*")
        if path.is_file()
    ) == [
        "derived/calibration-validation.json",
        "evidence-manifest.json",
        "input/calibration-cell.json",
        "raw/collector.stderr",
        "raw/process.jsonl",
        "raw/provenance.json",
        "raw/workload.json",
        "raw/workload.stderr",
        "run-outcome.json",
        "run-plan.json",
    ]

    manifest = read_evidence_manifest(run_path / "evidence-manifest.json")
    assert {
        artifact.relative_path: artifact.source for artifact in manifest.artifacts
    } == {
        "raw/process.jsonl": EvidenceSourceRole.ACTIVE_SENSOR,
        "raw/collector.stderr": EvidenceSourceRole.ACTIVE_SENSOR,
        "raw/provenance.json": EvidenceSourceRole.EXPERIMENT_HARNESS,
        "raw/workload.json": EvidenceSourceRole.CONTROLLER_JOURNAL,
        "raw/workload.stderr": EvidenceSourceRole.CONTROLLER_JOURNAL,
    }
    for artifact in manifest.artifacts:
        artifact_path = run_path / artifact.relative_path
        assert artifact.size_bytes == artifact_path.stat().st_size
        assert artifact.sha256 == sha256_file(artifact_path)

    outcome = read_run_outcome(run_path / "run-outcome.json")
    assert outcome.task_result is TaskResult.PASS
    assert outcome.trace_quality is TraceQuality.PASS
    assert outcome.result_validation_report is not None
    assert outcome.result_validation_report.source is EvidenceSourceRole.VALIDATOR
    assert read_calibration_result(
        run_path / "derived/calibration-validation.json"
    ) == result()
    assert read_calibration_provenance(run_path / "raw/provenance.json") == provenance()


def test_executor_failure_retains_partial_run_without_sealed_claims(
    tmp_path: Path,
) -> None:
    def fail(context: CalibrationExecutionContext) -> CalibrationExecutionOutput:
        context.workload_record_path.write_text("partial\n", encoding="utf-8")
        raise RuntimeError("injected executor failure")

    with pytest.raises(RuntimeError, match="injected"):
        execute_calibration_run(
            root=tmp_path,
            plan=plan(),
            cell=cell(),
            executor=fail,
            clock=Clock(),
        )

    partial = tmp_path / "calibration-run-001.partial"
    assert partial.is_dir()
    assert (partial / "run-plan.json").is_file()
    assert (partial / "input/calibration-cell.json").is_file()
    assert not (partial / "evidence-manifest.json").exists()
    assert not (partial / "run-outcome.json").exists()
    assert not (tmp_path / "calibration-run-001").exists()


@pytest.mark.parametrize("existing_name", ["calibration-run-001", "calibration-run-001.partial"])
def test_existing_final_or_partial_run_is_never_reused(
    tmp_path: Path,
    existing_name: str,
) -> None:
    (tmp_path / existing_name).mkdir()
    invoked = False

    def should_not_run(
        context: CalibrationExecutionContext,
    ) -> CalibrationExecutionOutput:
        nonlocal invoked
        invoked = True
        return successful_executor(context)

    with pytest.raises(CalibrationRunAssemblyError, match="already exists"):
        execute_calibration_run(
            root=tmp_path,
            plan=plan(),
            cell=cell(),
            executor=should_not_run,
            clock=Clock(),
        )

    assert not invoked


@pytest.mark.parametrize("run_id", ["../escape", "nested/run", ".", ".."])
def test_run_id_must_be_a_simple_directory_name(
    tmp_path: Path,
    run_id: str,
) -> None:
    invalid_plan = plan()
    object.__setattr__(invalid_plan, "run_id", run_id)

    with pytest.raises(CalibrationRunAssemblyError, match="run_id"):
        execute_calibration_run(
            root=tmp_path,
            plan=invalid_plan,
            cell=cell(),
            executor=successful_executor,
            clock=Clock(),
        )


def test_plan_must_freeze_the_exact_cell_before_directory_creation(
    tmp_path: Path,
) -> None:
    wrong = plan()
    object.__setattr__(
        wrong,
        "inputs",
        (
            FrozenInput(
                "calibration_cell",
                "input/calibration-cell.json",
                "f" * 64,
            ),
        ),
    )

    with pytest.raises(CalibrationRunAssemblyError, match="digest"):
        execute_calibration_run(
            root=tmp_path,
            plan=wrong,
            cell=cell(),
            executor=successful_executor,
            clock=Clock(),
        )
    assert list(tmp_path.iterdir()) == []


def test_portable_assembler_rejects_unmaterialized_extra_inputs(
    tmp_path: Path,
) -> None:
    invalid = plan()
    object.__setattr__(
        invalid,
        "inputs",
        invalid.inputs
        + (FrozenInput("unwritten", "input/unwritten.bin", "e" * 64),),
    )

    with pytest.raises(CalibrationRunAssemblyError, match="only.*calibration_cell"):
        execute_calibration_run(
            root=tmp_path,
            plan=invalid,
            cell=cell(),
            executor=successful_executor,
            clock=Clock(),
        )
    assert list(tmp_path.iterdir()) == []


def test_clean_result_cannot_disagree_with_frozen_formula(tmp_path: Path) -> None:
    def wrong_counts(context: CalibrationExecutionContext) -> CalibrationExecutionOutput:
        context.process_stream_path.write_text("process\n", encoding="utf-8")
        context.workload_record_path.write_text("workload\n", encoding="utf-8")
        os.chmod(context.process_stream_path, 0o600)
        os.chmod(context.workload_record_path, 0o600)
        wrong = ProcessSensorCalibrationResult(
            run_id=context.plan.run_id,
            calibration_cell_sha256=calibration_cell_sha256(context.cell),
            workload_completed=True,
            trace_disposition=CalibrationTraceDisposition.CLEAN,
            observed_events=ProcessEventCounts(2, 2, 3),
            event_span_nanoseconds=1,
            peak_event_counts=PeakEventCounts(7, 7, 7),
            failures=(),
        )
        return CalibrationExecutionOutput(
            provenance=provenance(),
            validation_result=wrong,
            collector_versions=(ref("collector"),),
            producer_versions=(ref("validator"),),
        )

    with pytest.raises(CalibrationRunAssemblyError, match="expected event counts"):
        execute_calibration_run(
            root=tmp_path,
            plan=plan(),
            cell=cell(),
            executor=wrong_counts,
            clock=Clock(),
        )


@pytest.mark.parametrize("mismatch", ["provenance", "result"])
def test_executor_output_must_share_run_identity_and_cell_digest(
    tmp_path: Path,
    mismatch: str,
) -> None:
    def invalid(context: CalibrationExecutionContext) -> CalibrationExecutionOutput:
        context.process_stream_path.write_text("process\n", encoding="utf-8")
        context.workload_record_path.write_text("workload\n", encoding="utf-8")
        os.chmod(context.process_stream_path, 0o600)
        os.chmod(context.workload_record_path, 0o600)
        return CalibrationExecutionOutput(
            provenance=provenance("wrong-run" if mismatch == "provenance" else context.plan.run_id),
            validation_result=(
                result("wrong-run")
                if mismatch == "result"
                else result(context.plan.run_id)
            ),
            collector_versions=(ref("collector"),),
            producer_versions=(ref("validator"),),
        )

    with pytest.raises(CalibrationRunAssemblyError, match="run_id"):
        execute_calibration_run(
            root=tmp_path,
            plan=plan(),
            cell=cell(),
            executor=invalid,
            clock=Clock(),
        )

    assert (tmp_path / "calibration-run-001.partial").is_dir()
    assert not (tmp_path / "calibration-run-001").exists()


def test_exact_scope_requires_workload_in_the_target_cgroup(tmp_path: Path) -> None:
    def wrong_scope(context: CalibrationExecutionContext) -> CalibrationExecutionOutput:
        context.process_stream_path.write_text("process\n", encoding="utf-8")
        context.workload_record_path.write_text("workload\n", encoding="utf-8")
        os.chmod(context.process_stream_path, 0o600)
        os.chmod(context.workload_record_path, 0o600)
        return CalibrationExecutionOutput(
            provenance=provenance(
                workload_cgroup_path=(
                    "/system.slice/ambit-calibration.scope/worker"
                ),
                workload_cgroup_id=23456,
            ),
            validation_result=result(),
            collector_versions=(ref("collector"),),
            producer_versions=(ref("validator"),),
        )

    with pytest.raises(CalibrationRunAssemblyError, match="exact.*workload cgroup"):
        execute_calibration_run(
            root=tmp_path,
            plan=plan(),
            cell=cell(),
            executor=wrong_scope,
            clock=Clock(),
        )


def test_descendant_scope_requires_a_distinct_child_cgroup(tmp_path: Path) -> None:
    descendant_cell = ProcessSensorCalibrationCell(
        **{
            field: getattr(cell(), field)
            for field in cell().__dataclass_fields__
            if field != "scope_match"
        },
        scope_match=ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS,
    )
    descendant_plan = plan(descendant_cell)

    def not_a_descendant(
        context: CalibrationExecutionContext,
    ) -> CalibrationExecutionOutput:
        context.process_stream_path.write_text("process\n", encoding="utf-8")
        context.workload_record_path.write_text("workload\n", encoding="utf-8")
        os.chmod(context.process_stream_path, 0o600)
        os.chmod(context.workload_record_path, 0o600)
        return CalibrationExecutionOutput(
            provenance=provenance(),
            validation_result=ProcessSensorCalibrationResult(
                **{
                    field: getattr(result(), field)
                    for field in result().__dataclass_fields__
                    if field != "calibration_cell_sha256"
                },
                calibration_cell_sha256=calibration_cell_sha256(descendant_cell),
            ),
            collector_versions=(ref("collector"),),
            producer_versions=(ref("validator"),),
        )

    with pytest.raises(CalibrationRunAssemblyError, match="descendant.*workload cgroup"):
        execute_calibration_run(
            root=tmp_path,
            plan=descendant_plan,
            cell=descendant_cell,
            executor=not_a_descendant,
            clock=Clock(),
        )


def test_raw_artifacts_must_exist_be_nonempty_regular_and_private(
    tmp_path: Path,
) -> None:
    def insecure(context: CalibrationExecutionContext) -> CalibrationExecutionOutput:
        context.process_stream_path.write_text("process\n", encoding="utf-8")
        context.workload_record_path.write_text("workload\n", encoding="utf-8")
        context.collector_stderr_path.write_text("", encoding="utf-8")
        context.workload_stderr_path.write_text("", encoding="utf-8")
        os.chmod(context.process_stream_path, 0o644)
        os.chmod(context.workload_record_path, 0o600)
        os.chmod(context.collector_stderr_path, 0o600)
        os.chmod(context.workload_stderr_path, 0o600)
        return CalibrationExecutionOutput(
            provenance=provenance(),
            validation_result=result(),
            collector_versions=(ref("collector"),),
            producer_versions=(ref("validator"),),
        )

    with pytest.raises(CalibrationRunAssemblyError, match="private"):
        execute_calibration_run(
            root=tmp_path,
            plan=plan(),
            cell=cell(),
            executor=insecure,
            clock=Clock(),
        )


def test_missing_diagnostic_artifact_prevents_sealing(tmp_path: Path) -> None:
    def missing_diagnostic(
        context: CalibrationExecutionContext,
    ) -> CalibrationExecutionOutput:
        context.process_stream_path.write_text("process\n", encoding="utf-8")
        context.workload_record_path.write_text("workload\n", encoding="utf-8")
        context.collector_stderr_path.write_text("", encoding="utf-8")
        for path in (
            context.process_stream_path,
            context.workload_record_path,
            context.collector_stderr_path,
        ):
            os.chmod(path, 0o600)
        return CalibrationExecutionOutput(
            provenance=provenance(),
            validation_result=result(),
            collector_versions=(ref("collector"),),
            producer_versions=(ref("validator"),),
        )

    with pytest.raises(CalibrationRunAssemblyError, match="regular file"):
        execute_calibration_run(
            root=tmp_path,
            plan=plan(),
            cell=cell(),
            executor=missing_diagnostic,
            clock=Clock(),
        )


def test_sealed_json_is_canonical_and_run_plan_precedes_manifest(tmp_path: Path) -> None:
    run_path = execute_calibration_run(
        root=tmp_path,
        plan=plan(),
        cell=cell(),
        executor=successful_executor,
        clock=Clock(),
    )

    for relative in (
        "run-plan.json",
        "input/calibration-cell.json",
        "raw/provenance.json",
        "derived/calibration-validation.json",
        "evidence-manifest.json",
        "run-outcome.json",
    ):
        payload = (run_path / relative).read_bytes()
        assert payload.endswith(b"\n")
        assert b'": ' not in payload

    manifest = read_evidence_manifest(run_path / "evidence-manifest.json")
    assert manifest.sealed_at_utc >= read_run_plan(
        run_path / "run-plan.json"
    ).created_at_utc
    outcome = read_run_outcome(run_path / "run-outcome.json")
    assert outcome.created_at_utc >= manifest.sealed_at_utc
    json.loads((run_path / "run-outcome.json").read_text(encoding="utf-8"))
