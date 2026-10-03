from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.ambit.process_sensor_calibration_campaign import (
    build_screening_sentinel_campaign,
)
from src.ambit.process_sensor_calibration_campaign_run_plan import (
    CalibrationCampaignRunPlanConfiguration,
    make_calibration_campaign_run_plan_builder,
)
from src.ambit.process_sensor_calibration_run import (
    CalibrationExecutionContext,
    CalibrationExecutionOutput,
)
from src.ambit.process_sensor_calibration_screening_run import (
    CalibrationScreeningExecutionError,
    execute_calibration_screening_campaign,
)
from src.ambit.schemas.process_sensor_calibration import (
    CalibrationFailure,
    CalibrationProvenance,
    CalibrationStage,
    CalibrationTraceDisposition,
    PeakEventCounts,
    ProcessEventCounts,
    ProcessSensorCalibrationResult,
)
from src.ambit.schemas.process_sensor_calibration_screening import (
    CalibrationScreeningTermination,
)
from src.ambit.schemas.run_artifacts import VersionedReference
from src.ambit.storage.json_process_sensor_calibration import (
    calibration_cell_sha256,
)
from src.ambit.storage.json_process_sensor_calibration_campaign import (
    read_calibration_campaign_plan,
)
from src.ambit.storage.json_process_sensor_calibration_screening import (
    read_calibration_screening_outcome,
)


CREATED = datetime(2026, 10, 3, 20, 0, tzinfo=timezone.utc)
SHA_A = "a" * 64
SHA_B = "b" * 64
SHA_C = "c" * 64


def ref(identifier: str) -> VersionedReference:
    return VersionedReference(identifier, "0.1")


class Clock:
    def __init__(self) -> None:
        self.value = CREATED + timedelta(seconds=1)

    def __call__(self) -> datetime:
        current = self.value
        self.value += timedelta(microseconds=1)
        return current


def screening_plan():
    complete = build_screening_sentinel_campaign(
        campaign_id="screening-campaign-001",
        created_at_utc=CREATED,
    )
    return replace(complete, entries=complete.entries[:4])


def run_plan_builder():
    return make_calibration_campaign_run_plan_builder(
        CalibrationCampaignRunPlanConfiguration(
            task=ref("process-sensor-calibration-cell"),
            contract=ref("process-sensor-calibration-contract"),
            result_validator=ref("process-sensor-calibration-validator"),
            decision_policy=ref("fixed-screening-sentinel-campaign"),
            runtime_profile=ref("white-lion-direct-root-calibration"),
            collector_version=ref("process-lifecycle-collector"),
            workload_version=ref("process-stress-workload"),
            launcher_version=ref("linux-calibration-launcher"),
            cgroup_probe_version=ref("linux-cgroup-identity-probe"),
            run_label_prefix="white_lion_screening_sentinel",
        )
    )


class ScriptedExecutor:
    def __init__(
        self,
        dispositions: tuple[CalibrationTraceDisposition, ...],
        *,
        fail_at_call: int | None = None,
    ) -> None:
        self.dispositions = dispositions
        self.fail_at_call = fail_at_call
        self.calls: list[str] = []

    def __call__(
        self, context: CalibrationExecutionContext
    ) -> CalibrationExecutionOutput:
        call = len(self.calls) + 1
        self.calls.append(context.plan.run_id)
        if self.fail_at_call == call:
            raise RuntimeError("injected screening infrastructure failure")
        for path, payload in (
            (context.process_stream_path, b"{}\n"),
            (context.workload_record_path, b"{}\n"),
            (context.collector_stderr_path, b""),
            (context.workload_stderr_path, b""),
        ):
            path.write_bytes(payload)
            path.chmod(0o600)

        disposition = self.dispositions[call - 1]
        clean = disposition is CalibrationTraceDisposition.CLEAN
        incomplete = (
            disposition is CalibrationTraceDisposition.DETECTED_INCOMPLETE
        )
        target = f"/sys/fs/cgroup/{context.plan.run_id}"
        return CalibrationExecutionOutput(
            provenance=CalibrationProvenance(
                run_id=context.plan.run_id,
                captured_at_utc=CREATED + timedelta(seconds=2),
                cluster_name="white-lion",
                node_name="white-lion-node3",
                boot_id="292742ba-1227-4ef5-972e-12856c2032cd",
                kernel_release="5.15.0-194-generic",
                kernel_btf_sha256=SHA_A,
                collector_sha256=SHA_B,
                bpf_object_sha256=SHA_C,
                workload_sha256=SHA_A,
                target_cgroup_path=target,
                target_cgroup_id=10_000 + call,
                workload_cgroup_path=f"{target}/worker",
                workload_cgroup_id=20_000 + call,
                requested_workload_cpu=context.cell.workload_cpu,
                requested_collector_cpu=context.cell.collector_cpu,
                actual_workload_affinity=(context.cell.workload_cpu,),
                actual_collector_affinity=(context.cell.collector_cpu,),
            ),
            validation_result=ProcessSensorCalibrationResult(
                run_id=context.plan.run_id,
                calibration_cell_sha256=calibration_cell_sha256(context.cell),
                workload_completed=disposition is not CalibrationTraceDisposition.UNQUALIFIED,
                trace_disposition=disposition,
                observed_events=(
                    context.cell.expected_events
                    if clean
                    else ProcessEventCounts(1, 0, 0) if incomplete else None
                ),
                event_span_nanoseconds=1 if clean or incomplete else None,
                peak_event_counts=(
                    PeakEventCounts(1, 1, 1) if clean or incomplete else None
                ),
                failures=(
                    ()
                    if clean
                    else (CalibrationFailure.RING_RESERVATION_LOSS,)
                    if incomplete
                    else (CalibrationFailure.EVIDENCE_DECODE_FAILED,)
                ),
            ),
            collector_versions=(ref("collector"),),
            producer_versions=(ref("validator"),),
        )


def test_screening_continues_after_detected_loss_and_completes(tmp_path: Path) -> None:
    selected = screening_plan()
    executor = ScriptedExecutor(
        (
            CalibrationTraceDisposition.CLEAN,
            CalibrationTraceDisposition.DETECTED_INCOMPLETE,
            CalibrationTraceDisposition.CLEAN,
            CalibrationTraceDisposition.DETECTED_INCOMPLETE,
        )
    )

    final = execute_calibration_screening_campaign(
        root=tmp_path,
        plan=selected,
        run_plan_builder=run_plan_builder(),
        executor=executor,
        clock=Clock(),
    )

    outcome = read_calibration_screening_outcome(
        final / "screening-outcome.json"
    )
    assert read_calibration_campaign_plan(final / "campaign-plan.json") == selected
    assert outcome.termination is CalibrationScreeningTermination.COMPLETED
    assert outcome.planned_runs == outcome.attempted_runs == 4
    assert outcome.clean_runs == outcome.detected_incomplete_runs == 2
    assert outcome.unqualified_runs == 0
    assert executor.calls == [entry.run_id for entry in selected.entries]
    assert not final.with_name(f"{selected.campaign_id}.partial").exists()


def test_screening_seals_and_stops_at_first_unqualified_run(tmp_path: Path) -> None:
    selected = screening_plan()
    executor = ScriptedExecutor(
        (
            CalibrationTraceDisposition.DETECTED_INCOMPLETE,
            CalibrationTraceDisposition.CLEAN,
            CalibrationTraceDisposition.UNQUALIFIED,
            CalibrationTraceDisposition.CLEAN,
        )
    )

    final = execute_calibration_screening_campaign(
        root=tmp_path,
        plan=selected,
        run_plan_builder=run_plan_builder(),
        executor=executor,
        clock=Clock(),
    )

    outcome = read_calibration_screening_outcome(
        final / "screening-outcome.json"
    )
    assert outcome.termination is CalibrationScreeningTermination.STOPPED_UNQUALIFIED
    assert outcome.attempted_runs == 3
    assert outcome.clean_runs == outcome.detected_incomplete_runs == 1
    assert outcome.unqualified_runs == 1
    assert outcome.stopping_run_id == selected.entries[2].run_id
    assert not (final / "runs" / selected.entries[3].run_id).exists()


def test_screening_infrastructure_exception_preserves_partial(tmp_path: Path) -> None:
    selected = screening_plan()
    executor = ScriptedExecutor(
        (CalibrationTraceDisposition.CLEAN,) * 4,
        fail_at_call=2,
    )

    with pytest.raises(RuntimeError, match="injected screening"):
        execute_calibration_screening_campaign(
            root=tmp_path,
            plan=selected,
            run_plan_builder=run_plan_builder(),
            executor=executor,
            clock=Clock(),
        )

    partial = tmp_path / f"{selected.campaign_id}.partial"
    assert partial.is_dir()
    assert (partial / "campaign-plan.json").is_file()
    assert not (partial / "screening-outcome.json").exists()
    assert not (tmp_path / selected.campaign_id).exists()


@pytest.mark.parametrize("existing_suffix", ("", ".partial"))
def test_screening_refuses_existing_campaign_paths(
    tmp_path: Path, existing_suffix: str
) -> None:
    selected = screening_plan()
    (tmp_path / f"{selected.campaign_id}{existing_suffix}").mkdir()

    with pytest.raises(CalibrationScreeningExecutionError, match="already exists"):
        execute_calibration_screening_campaign(
            root=tmp_path,
            plan=selected,
            run_plan_builder=run_plan_builder(),
            executor=ScriptedExecutor((CalibrationTraceDisposition.CLEAN,) * 4),
            clock=Clock(),
        )


def test_screening_rejects_a_non_screening_cell_before_execution(
    tmp_path: Path,
) -> None:
    selected = screening_plan()
    wrong_entry = replace(
        selected.entries[0],
        cell=replace(selected.entries[0].cell, stage=CalibrationStage.CORRECTNESS),
    )
    wrong = replace(selected, entries=(wrong_entry, *selected.entries[1:]))
    executor = ScriptedExecutor((CalibrationTraceDisposition.CLEAN,) * 4)

    with pytest.raises(CalibrationScreeningExecutionError, match="screening stage"):
        execute_calibration_screening_campaign(
            root=tmp_path,
            plan=wrong,
            run_plan_builder=run_plan_builder(),
            executor=executor,
            clock=Clock(),
        )
    assert executor.calls == []
    assert not (tmp_path / f"{selected.campaign_id}.partial").exists()
