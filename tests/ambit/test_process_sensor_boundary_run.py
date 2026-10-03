from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.process_sensor_calibration_campaign import (
    build_screening_sentinel_campaign,
)
from src.ambit.process_sensor_calibration_campaign_run_plan import (
    CalibrationCampaignRunPlanConfiguration,
    make_calibration_campaign_run_plan_builder,
)
from src.ambit.process_sensor_boundary_run import (
    CalibrationBoundaryExecutionError,
    execute_calibration_boundary_campaign,
)
from src.ambit.process_sensor_boundary_validation import (
    validate_calibration_boundary_artifacts,
)
from src.ambit.schemas.process_sensor_boundary import (
    PROCESS_SENSOR_BOUNDARY_SELECTION_POLICY_V01,
    ProcessSensorBoundarySelection,
)
from src.ambit.schemas.process_sensor_boundary_outcome import (
    CalibrationBoundaryTermination,
)
from src.ambit.schemas.process_sensor_calibration import (
    CalibrationStage,
    CalibrationTraceDisposition,
)
from src.ambit.storage.json_process_sensor_boundary import (
    boundary_selection_sha256,
    read_boundary_selection,
)
from src.ambit.storage.json_process_sensor_boundary_outcome import (
    ProcessSensorBoundaryOutcomeDecodeError,
    read_boundary_outcome,
)
from src.ambit.storage.json_process_sensor_calibration_campaign import (
    calibration_campaign_plan_sha256,
    read_calibration_campaign_plan,
)
from tests.ambit.test_process_sensor_calibration_screening_run import (
    CREATED,
    Clock,
    ScriptedExecutor,
    ref,
)


def boundary_design():
    source = build_screening_sentinel_campaign(
        campaign_id="unused-source",
        created_at_utc=CREATED,
    )
    campaign_id = "boundary-campaign-001"
    entries = tuple(
        replace(
            entry,
            run_id=f"{campaign_id}-run-{entry.ordinal:03d}",
            cell=replace(entry.cell, stage=CalibrationStage.BOUNDARY),
        )
        for entry in source.entries[:4]
    )
    plan = replace(source, campaign_id=campaign_id, entries=entries)
    selection = ProcessSensorBoundarySelection(
        campaign_id=campaign_id,
        source_campaign_id="phase-a-source",
        source_analysis_sha256="a" * 64,
        selection_policy=PROCESS_SENSOR_BOUNDARY_SELECTION_POLICY_V01,
        burst_operation_counts=(64, 256),
        exec_heavy_worker_counts=(4, 16),
        execs_per_worker=8,
        campaign_plan_sha256=calibration_campaign_plan_sha256(plan),
    )
    return selection, plan


def run_plan_builder():
    return make_calibration_campaign_run_plan_builder(
        CalibrationCampaignRunPlanConfiguration(
            task=ref("process-sensor-calibration-cell"),
            contract=ref("process-sensor-calibration-contract"),
            result_validator=ref("process-sensor-calibration-validator"),
            decision_policy=ref("fixed-boundary-campaign"),
            runtime_profile=ref("white-lion-direct-root-calibration"),
            collector_version=ref("process-lifecycle-collector"),
            workload_version=ref("process-stress-workload"),
            launcher_version=ref("linux-calibration-launcher"),
            cgroup_probe_version=ref("linux-cgroup-identity-probe"),
            run_label_prefix="white_lion_boundary",
        )
    )


def test_boundary_continues_after_loss_and_binds_selection(tmp_path: Path) -> None:
    selection, plan = boundary_design()
    executor = ScriptedExecutor(
        (
            CalibrationTraceDisposition.CLEAN,
            CalibrationTraceDisposition.DETECTED_INCOMPLETE,
            CalibrationTraceDisposition.CLEAN,
            CalibrationTraceDisposition.DETECTED_INCOMPLETE,
        )
    )

    final = execute_calibration_boundary_campaign(
        root=tmp_path,
        selection=selection,
        plan=plan,
        run_plan_builder=run_plan_builder(),
        executor=executor,
        clock=Clock(),
    )

    outcome = read_boundary_outcome(final / "boundary-outcome.json")
    assert read_boundary_selection(final / "boundary-selection.json") == selection
    assert read_calibration_campaign_plan(final / "campaign-plan.json") == plan
    assert outcome.termination is CalibrationBoundaryTermination.COMPLETED
    assert outcome.boundary_selection_sha256 == boundary_selection_sha256(selection)
    assert outcome.planned_runs == outcome.attempted_runs == 4
    assert outcome.clean_runs == outcome.detected_incomplete_runs == 2
    assert outcome.unqualified_runs == 0
    assert executor.calls == [entry.run_id for entry in plan.entries]
    validate_calibration_boundary_artifacts(plan, selection, outcome)


def test_boundary_stops_and_seals_at_first_unqualified(tmp_path: Path) -> None:
    selection, plan = boundary_design()
    executor = ScriptedExecutor(
        (
            CalibrationTraceDisposition.DETECTED_INCOMPLETE,
            CalibrationTraceDisposition.CLEAN,
            CalibrationTraceDisposition.UNQUALIFIED,
            CalibrationTraceDisposition.CLEAN,
        )
    )

    final = execute_calibration_boundary_campaign(
        root=tmp_path,
        selection=selection,
        plan=plan,
        run_plan_builder=run_plan_builder(),
        executor=executor,
        clock=Clock(),
    )

    outcome = read_boundary_outcome(final / "boundary-outcome.json")
    assert outcome.termination is CalibrationBoundaryTermination.STOPPED_UNQUALIFIED
    assert outcome.attempted_runs == 3
    assert outcome.clean_runs == outcome.detected_incomplete_runs == 1
    assert outcome.unqualified_runs == 1
    assert outcome.stopping_run_id == plan.entries[2].run_id
    assert not (final / "runs" / plan.entries[3].run_id).exists()


def test_boundary_infrastructure_failure_preserves_partial(tmp_path: Path) -> None:
    selection, plan = boundary_design()
    executor = ScriptedExecutor(
        (CalibrationTraceDisposition.CLEAN,) * 4,
        fail_at_call=2,
    )

    with pytest.raises(RuntimeError, match="infrastructure"):
        execute_calibration_boundary_campaign(
            root=tmp_path,
            selection=selection,
            plan=plan,
            run_plan_builder=run_plan_builder(),
            executor=executor,
            clock=Clock(),
        )

    partial = tmp_path / f"{plan.campaign_id}.partial"
    assert partial.is_dir()
    assert (partial / "boundary-selection.json").is_file()
    assert (partial / "campaign-plan.json").is_file()
    assert (partial / "runs" / plan.entries[0].run_id).is_dir()
    assert not (tmp_path / plan.campaign_id).exists()


def test_boundary_rejects_selection_plan_mismatch_before_publication(
    tmp_path: Path,
) -> None:
    selection, plan = boundary_design()
    bad = replace(selection, campaign_plan_sha256="f" * 64)

    with pytest.raises(CalibrationBoundaryExecutionError, match="selection"):
        execute_calibration_boundary_campaign(
            root=tmp_path,
            selection=bad,
            plan=plan,
            run_plan_builder=run_plan_builder(),
            executor=ScriptedExecutor((CalibrationTraceDisposition.CLEAN,) * 4),
            clock=Clock(),
        )

    assert tuple(tmp_path.iterdir()) == ()


def test_boundary_outcome_json_rejects_unknown_fields(tmp_path: Path) -> None:
    selection, plan = boundary_design()
    final = execute_calibration_boundary_campaign(
        root=tmp_path,
        selection=selection,
        plan=plan,
        run_plan_builder=run_plan_builder(),
        executor=ScriptedExecutor((CalibrationTraceDisposition.CLEAN,) * 4),
        clock=Clock(),
    )
    path = final / "boundary-outcome.json"
    value = json.loads(path.read_text(encoding="utf-8"))
    value["not_in_v01"] = True
    path.write_text(json.dumps(value) + "\n", encoding="utf-8")

    with pytest.raises(ProcessSensorBoundaryOutcomeDecodeError):
        read_boundary_outcome(path)
