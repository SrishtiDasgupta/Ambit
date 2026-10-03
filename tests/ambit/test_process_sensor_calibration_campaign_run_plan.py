from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone

import pytest

from src.ambit.process_sensor_calibration_campaign import (
    build_functional_candidate_campaign,
)
from src.ambit.process_sensor_calibration_campaign_run_plan import (
    CalibrationCampaignRunPlanConfiguration,
    CalibrationCampaignRunPlanConfigurationError,
    make_calibration_campaign_run_plan_builder,
)
from src.ambit.schemas.run_artifacts import (
    ControllerKind,
    VersionedReference,
)
from src.ambit.storage.json_process_sensor_calibration import (
    calibration_cell_sha256,
)


CREATED = datetime(2026, 10, 3, 18, 0, tzinfo=timezone.utc)


def ref(identifier: str, version: str = "0.1") -> VersionedReference:
    return VersionedReference(identifier, version)


def configuration() -> CalibrationCampaignRunPlanConfiguration:
    return CalibrationCampaignRunPlanConfiguration(
        task=ref("process-sensor-calibration-cell"),
        contract=ref("process-sensor-calibration-contract"),
        result_validator=ref("process-sensor-calibration-validator"),
        decision_policy=ref("fixed-functional-calibration-campaign"),
        runtime_profile=ref("white-lion-direct-root-calibration"),
        collector_version=ref("process-lifecycle-collector", "0.1.0"),
        workload_version=ref("process-stress-workload", "0.1.0"),
        launcher_version=ref("linux-calibration-launcher", "0.1.0"),
        cgroup_probe_version=ref("linux-cgroup-identity-probe", "0.1.0"),
        run_label_prefix="white_lion_process_functional",
    )


def entry():
    return build_functional_candidate_campaign(
        campaign_id="white-lion-functional-001",
        created_at_utc=CREATED,
    ).entries[7]


def test_production_builder_binds_a_frozen_entry_without_changing_it() -> None:
    selected = entry()
    builder = make_calibration_campaign_run_plan_builder(configuration())

    plan = builder(selected, CREATED)

    assert plan.run_id == selected.run_id
    assert plan.experimental_repeat == selected.experimental_repeat
    assert plan.created_at_utc == CREATED
    assert plan.run_label == (
        f"white_lion_process_functional_{selected.ordinal:03d}"
    )
    assert plan.controller_kind is ControllerKind.DETERMINISTIC
    assert plan.task == ref("process-sensor-calibration-cell")
    assert plan.contract == ref("process-sensor-calibration-contract")
    assert plan.result_validator == ref("process-sensor-calibration-validator")
    assert plan.decision_policy == ref("fixed-functional-calibration-campaign")
    assert plan.runtime_profile == ref("white-lion-direct-root-calibration")
    assert len(plan.inputs) == 1
    assert plan.inputs[0].logical_name == "calibration_cell"
    assert plan.inputs[0].relative_path == "input/calibration-cell.json"
    assert plan.inputs[0].sha256 == calibration_cell_sha256(selected.cell)
    assert plan.component_versions == tuple(
        sorted(
            (
                ref("process-lifecycle-collector", "0.1.0"),
                ref("process-stress-workload", "0.1.0"),
                ref("linux-calibration-launcher", "0.1.0"),
                ref("linux-cgroup-identity-probe", "0.1.0"),
            ),
            key=lambda item: (item.identifier, item.version),
        )
    )


def test_production_builder_is_pure_for_the_same_entry_and_time() -> None:
    selected = entry()
    builder = make_calibration_campaign_run_plan_builder(configuration())

    assert builder(selected, CREATED) == builder(selected, CREATED)


@pytest.mark.parametrize(
    ("field", "value"),
    (
        ("task", "not-a-reference"),
        ("contract", "not-a-reference"),
        ("result_validator", "not-a-reference"),
        ("decision_policy", "not-a-reference"),
        ("runtime_profile", "not-a-reference"),
        ("collector_version", "not-a-reference"),
        ("workload_version", "not-a-reference"),
        ("launcher_version", "not-a-reference"),
        ("cgroup_probe_version", "not-a-reference"),
        ("run_label_prefix", ""),
        ("run_label_prefix", "bad/prefix"),
        ("run_label_prefix", "bad\x00prefix"),
    ),
)
def test_production_configuration_rejects_ambiguous_values(
    field: str, value: object
) -> None:
    with pytest.raises(CalibrationCampaignRunPlanConfigurationError):
        replace(configuration(), **{field: value})


def test_production_configuration_rejects_duplicate_component_identity() -> None:
    with pytest.raises(CalibrationCampaignRunPlanConfigurationError):
        replace(
            configuration(),
            workload_version=ref("process-lifecycle-collector", "different"),
        )


def test_production_builder_rejects_non_entry_or_non_utc_time() -> None:
    builder = make_calibration_campaign_run_plan_builder(configuration())

    with pytest.raises(CalibrationCampaignRunPlanConfigurationError):
        builder("not-an-entry", CREATED)  # type: ignore[arg-type]
    with pytest.raises(CalibrationCampaignRunPlanConfigurationError):
        builder(entry(), CREATED.replace(tzinfo=None))
