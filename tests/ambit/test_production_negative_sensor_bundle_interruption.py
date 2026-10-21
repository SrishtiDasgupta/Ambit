from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.production_negative_sensor_bundle_interruption import (
    PRODUCTION_NEGATIVE_INTERRUPTION_EXIT_CODE_V01,
    ProductionNegativeSensorBundleInterruptionError,
    interrupt_production_sensor_bundle_publication,
)
from src.ambit.production_sensor_bundle_package import (
    PRODUCTION_SENSOR_BUNDLE_PUBLICATION_MILESTONES_V01,
)


NOW = datetime(2026, 10, 21, tzinfo=timezone.utc)


class InjectedStop(BaseException):
    pass


@pytest.mark.parametrize(
    "requested", PRODUCTION_SENSOR_BUNDLE_PUBLICATION_MILESTONES_V01
)
def test_interrupts_only_at_the_requested_durable_milestone(
    tmp_path: Path, requested: str
) -> None:
    observed: list[tuple[str, Path]] = []
    staging = tmp_path / ".bundle.source.partial"

    def materializer(**arguments: object) -> None:
        observer = arguments["milestone_observer"]
        assert callable(observer)
        for milestone in PRODUCTION_SENSOR_BUNDLE_PUBLICATION_MILESTONES_V01:
            observed.append((milestone, staging))
            observer(milestone, staging)

    def terminate(code: int) -> None:
        assert code == PRODUCTION_NEGATIVE_INTERRUPTION_EXIT_CODE_V01
        raise InjectedStop

    with pytest.raises(InjectedStop):
        interrupt_production_sensor_bundle_publication(
            milestone=requested,
            destination=tmp_path / "bundle",
            run_id="run-001",
            sources=object(),
            finished_at_utc=NOW,
            materializer=materializer,
            terminator=terminate,
        )

    assert tuple(item[0] for item in observed) == (
        PRODUCTION_SENSOR_BUNDLE_PUBLICATION_MILESTONES_V01[
            : PRODUCTION_SENSOR_BUNDLE_PUBLICATION_MILESTONES_V01.index(requested)
            + 1
        ]
    )


def test_rejects_unknown_milestone_before_materialization(tmp_path: Path) -> None:
    called = False

    def materializer(**arguments: object) -> None:
        nonlocal called
        del arguments
        called = True

    with pytest.raises(
        ProductionNegativeSensorBundleInterruptionError,
        match="milestone",
    ):
        interrupt_production_sensor_bundle_publication(
            milestone="unknown",
            destination=tmp_path / "bundle",
            run_id="run-001",
            sources=object(),
            finished_at_utc=NOW,
            materializer=materializer,
            terminator=lambda code: None,
        )

    assert called is False


def test_fails_closed_if_terminator_returns(tmp_path: Path) -> None:
    def materializer(**arguments: object) -> None:
        observer = arguments["milestone_observer"]
        assert callable(observer)
        observer("controls-copied", tmp_path / ".bundle.source.partial")

    with pytest.raises(
        ProductionNegativeSensorBundleInterruptionError,
        match="terminator returned",
    ):
        interrupt_production_sensor_bundle_publication(
            milestone="controls-copied",
            destination=tmp_path / "bundle",
            run_id="run-001",
            sources=object(),
            finished_at_utc=NOW,
            materializer=materializer,
            terminator=lambda code: None,
        )
