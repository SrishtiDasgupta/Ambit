from __future__ import annotations

import stat
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.ambit.process_sensor_calibration_campaign import (
    build_functional_candidate_campaign,
)
from src.ambit.process_sensor_calibration_campaign_run import (
    CalibrationCampaignExecutionError,
    execute_calibration_campaign,
)
from src.ambit.process_sensor_calibration_run import (
    CalibrationExecutionContext,
    CalibrationExecutionOutput,
)
from src.ambit.schemas.process_sensor_calibration import (
    CalibrationFailure,
    CalibrationProvenance,
    CalibrationTraceDisposition,
    PeakEventCounts,
    ProcessEventCounts,
    ProcessSensorCalibrationResult,
)
from src.ambit.schemas.process_sensor_calibration_campaign import (
    CalibrationCampaignEntry,
    CalibrationCampaignTermination,
    ProcessSensorCalibrationCampaignPlan,
)
from src.ambit.schemas.run_artifacts import (
    ControllerKind,
    FrozenInput,
    RunPlan,
    VersionedReference,
)
from src.ambit.storage.json_process_sensor_calibration import (
    calibration_cell_sha256,
)
from src.ambit.storage.json_process_sensor_calibration_campaign import (
    calibration_campaign_plan_sha256,
    read_calibration_campaign_outcome,
    read_calibration_campaign_plan,
)
from src.ambit.storage.json_run_artifacts import sha256_file


CREATED = datetime(2026, 10, 3, 15, 0, tzinfo=timezone.utc)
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


def small_campaign() -> ProcessSensorCalibrationCampaignPlan:
    complete = build_functional_candidate_campaign(
        campaign_id="functional-campaign-001",
        created_at_utc=CREATED,
    )
    return replace(complete, entries=complete.entries[:3])


class RunPlanBuilder:
    def __init__(self, root: Path, campaign_id: str) -> None:
        self.root = root
        self.campaign_id = campaign_id
        self.calls: list[str] = []
        self.repeat_offset = 0

    def __call__(
        self, entry: CalibrationCampaignEntry, created_at_utc: datetime
    ) -> RunPlan:
        partial = self.root / f"{self.campaign_id}.partial"
        assert (partial / "campaign-plan.json").is_file()
        assert (partial / "runs").is_dir()
        assert not (partial / "campaign-outcome.json").exists()
        self.calls.append(entry.run_id)
        return RunPlan(
            run_id=entry.run_id,
            run_label=f"functional_{entry.ordinal:03d}",
            created_at_utc=created_at_utc,
            task=ref("process-sensor-calibration-cell"),
            contract=ref("process-sensor-calibration-contract"),
            result_validator=ref("process-sensor-calibration-validator"),
            controller_kind=ControllerKind.DETERMINISTIC,
            decision_policy=ref("fixed-calibration-campaign"),
            runtime_profile=ref("white-lion-direct-root-calibration"),
            inputs=(
                FrozenInput(
                    logical_name="calibration_cell",
                    relative_path="input/calibration-cell.json",
                    sha256=calibration_cell_sha256(entry.cell),
                ),
            ),
            component_versions=(ref("collector"), ref("workload")),
            experimental_repeat=(
                entry.experimental_repeat + self.repeat_offset
            ),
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
        call_number = len(self.calls) + 1
        self.calls.append(context.plan.run_id)
        campaign_partial = context.run_directory.parents[1]
        assert (campaign_partial / "campaign-plan.json").is_file()
        if self.fail_at_call == call_number:
            raise RuntimeError("injected campaign run failure")

        for path, payload in (
            (context.process_stream_path, b"{}\n"),
            (context.workload_record_path, b"{}\n"),
            (context.collector_stderr_path, b""),
            (context.workload_stderr_path, b""),
        ):
            path.write_bytes(payload)
            path.chmod(0o600)

        disposition = self.dispositions[call_number - 1]
        clean = disposition is CalibrationTraceDisposition.CLEAN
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
                target_cgroup_id=10_000 + call_number,
                workload_cgroup_path=f"{target}/worker",
                workload_cgroup_id=20_000 + call_number,
                requested_workload_cpu=context.cell.workload_cpu,
                requested_collector_cpu=context.cell.collector_cpu,
                actual_workload_affinity=(context.cell.workload_cpu,),
                actual_collector_affinity=(context.cell.collector_cpu,),
            ),
            validation_result=ProcessSensorCalibrationResult(
                run_id=context.plan.run_id,
                calibration_cell_sha256=calibration_cell_sha256(context.cell),
                workload_completed=True,
                trace_disposition=disposition,
                observed_events=(
                    context.cell.expected_events
                    if clean
                    else ProcessEventCounts(1, 0, 0)
                ),
                event_span_nanoseconds=1,
                peak_event_counts=PeakEventCounts(1, 1, 1),
                failures=(
                    ()
                    if clean
                    else (CalibrationFailure.RING_RESERVATION_LOSS,)
                ),
            ),
            collector_versions=(ref("collector"),),
            producer_versions=(ref("validator"),),
        )


def test_campaign_executes_every_clean_run_in_frozen_order(tmp_path: Path) -> None:
    selected = small_campaign()
    builder = RunPlanBuilder(tmp_path, selected.campaign_id)
    executor = ScriptedExecutor((CalibrationTraceDisposition.CLEAN,) * 3)

    final = execute_calibration_campaign(
        root=tmp_path,
        plan=selected,
        run_plan_builder=builder,
        executor=executor,
        clock=Clock(),
    )

    assert final == tmp_path / selected.campaign_id
    assert final.is_dir()
    assert not (tmp_path / f"{selected.campaign_id}.partial").exists()
    assert read_calibration_campaign_plan(final / "campaign-plan.json") == selected
    outcome = read_calibration_campaign_outcome(final / "campaign-outcome.json")
    assert outcome.termination is CalibrationCampaignTermination.COMPLETED
    assert outcome.planned_runs == outcome.attempted_runs == outcome.clean_runs == 3
    assert outcome.stopping_run_id is None
    expected_order = [entry.run_id for entry in selected.entries]
    assert builder.calls == expected_order
    assert executor.calls == expected_order
    assert [entry.run_id for entry in outcome.runs] == expected_order
    assert stat.S_IMODE((final / "campaign-plan.json").stat().st_mode) == 0o600
    assert stat.S_IMODE((final / "campaign-outcome.json").stat().st_mode) == 0o600
    for indexed in outcome.runs:
        run = final / indexed.relative_path
        assert run.is_dir()
        assert indexed.run_outcome_sha256 == sha256_file(run / "run-outcome.json")
        assert indexed.calibration_validation_sha256 == sha256_file(
            run / "derived/calibration-validation.json"
        )


def test_campaign_seals_and_stops_at_first_non_clean_run(tmp_path: Path) -> None:
    selected = small_campaign()
    builder = RunPlanBuilder(tmp_path, selected.campaign_id)
    executor = ScriptedExecutor(
        (
            CalibrationTraceDisposition.CLEAN,
            CalibrationTraceDisposition.DETECTED_INCOMPLETE,
            CalibrationTraceDisposition.CLEAN,
        )
    )

    final = execute_calibration_campaign(
        root=tmp_path,
        plan=selected,
        run_plan_builder=builder,
        executor=executor,
        clock=Clock(),
    )

    outcome = read_calibration_campaign_outcome(final / "campaign-outcome.json")
    assert outcome.termination is CalibrationCampaignTermination.STOPPED_NON_CLEAN
    assert outcome.planned_runs == 3
    assert outcome.attempted_runs == 2
    assert outcome.clean_runs == 1
    assert outcome.stopping_run_id == selected.entries[1].run_id
    assert builder.calls == executor.calls == [
        selected.entries[0].run_id,
        selected.entries[1].run_id,
    ]
    assert not (final / "runs" / selected.entries[2].run_id).exists()


def test_unexpected_run_exception_retains_partial_campaign(tmp_path: Path) -> None:
    selected = small_campaign()
    builder = RunPlanBuilder(tmp_path, selected.campaign_id)
    executor = ScriptedExecutor(
        (CalibrationTraceDisposition.CLEAN,) * 3,
        fail_at_call=2,
    )

    with pytest.raises(RuntimeError, match="injected campaign run failure"):
        execute_calibration_campaign(
            root=tmp_path,
            plan=selected,
            run_plan_builder=builder,
            executor=executor,
            clock=Clock(),
        )

    partial = tmp_path / f"{selected.campaign_id}.partial"
    assert partial.is_dir()
    assert not (tmp_path / selected.campaign_id).exists()
    assert (partial / "campaign-plan.json").is_file()
    assert not (partial / "campaign-outcome.json").exists()
    assert (partial / "runs" / selected.entries[0].run_id).is_dir()
    assert (partial / "runs" / f"{selected.entries[1].run_id}.partial").is_dir()
    assert builder.calls == executor.calls == [
        selected.entries[0].run_id,
        selected.entries[1].run_id,
    ]


@pytest.mark.parametrize("existing_suffix", ["", ".partial"])
def test_campaign_refuses_to_reuse_existing_directory(
    tmp_path: Path, existing_suffix: str
) -> None:
    selected = small_campaign()
    (tmp_path / f"{selected.campaign_id}{existing_suffix}").mkdir()
    builder = RunPlanBuilder(tmp_path, selected.campaign_id)
    executor = ScriptedExecutor((CalibrationTraceDisposition.CLEAN,) * 3)

    with pytest.raises(CalibrationCampaignExecutionError, match="already exists"):
        execute_calibration_campaign(
            root=tmp_path,
            plan=selected,
            run_plan_builder=builder,
            executor=executor,
            clock=Clock(),
        )

    assert builder.calls == []
    assert executor.calls == []


def test_campaign_rejects_run_plan_that_changes_the_frozen_repeat(
    tmp_path: Path,
) -> None:
    selected = small_campaign()
    builder = RunPlanBuilder(tmp_path, selected.campaign_id)
    builder.repeat_offset = 1
    executor = ScriptedExecutor((CalibrationTraceDisposition.CLEAN,) * 3)

    with pytest.raises(CalibrationCampaignExecutionError, match="repeat"):
        execute_calibration_campaign(
            root=tmp_path,
            plan=selected,
            run_plan_builder=builder,
            executor=executor,
            clock=Clock(),
        )

    partial = tmp_path / f"{selected.campaign_id}.partial"
    assert (partial / "campaign-plan.json").is_file()
    assert list((partial / "runs").iterdir()) == []
    assert executor.calls == []
