from __future__ import annotations

import hashlib
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.ambit.production_distributed_launch_calibration import (
    ProductionDistributedLaunchCalibrationError,
    ProductionDistributedLaunchCalibrationSample,
    materialize_production_distributed_launch_calibration,
    verify_production_distributed_launch_calibration,
)
from src.ambit.schemas.production_distributed_launch_timing import (
    ProductionDistributedLaunchTiming,
    ProductionDistributedLaunchTimingMilestone,
)
from src.ambit.storage.json_production_distributed_launch_timing import (
    write_production_distributed_launch_timing,
)


NOW = datetime(2026, 10, 28, 12, 0, tzinfo=timezone.utc)


def _sample(
    root: Path, *, topology: int, phase: str, repetition: int,
    readiness_ns: int, authorization_ns: int,
    readiness_timeout: int = 30, authorization_timeout: int = 30,
) -> ProductionDistributedLaunchCalibrationSample:
    nodes = tuple(f"white-lion-node{index + 1}" for index in range(topology))
    path = root / f"{phase}-{topology}-{repetition}.json"
    digest = write_production_distributed_launch_timing(
        path,
        ProductionDistributedLaunchTiming(
            run_id=f"distributed-{phase}-{topology}-{repetition}",
            job_id=14000 + topology * 10 + repetition,
            step_id=f"{14000 + topology * 10 + repetition}.0",
            role="coordinator", node_name=nodes[0], expected_nodes=nodes,
            readiness_delivered_nodes=nodes,
            authorization_delivered_nodes=nodes,
            readiness_timeout_seconds=readiness_timeout,
            authorization_timeout_seconds=authorization_timeout,
            milestones=(
                ProductionDistributedLaunchTimingMilestone(
                    "listener-ready", 1_000
                ),
                ProductionDistributedLaunchTimingMilestone(
                    "readiness-authorized", readiness_ns
                ),
                ProductionDistributedLaunchTimingMilestone(
                    "launch-authorized", readiness_ns + authorization_ns
                ),
            ),
            disposition="authorized", terminal_stage="launch-authorized",
            reason_code=None, started_at_utc=NOW,
            completed_at_utc=NOW + timedelta(seconds=1),
        ),
    )
    return ProductionDistributedLaunchCalibrationSample(
        topology_nodes=topology, phase=phase, repetition=repetition,
        path=path, sha256=digest,
    )


def _samples(root: Path, *, include_validation: bool) -> tuple:
    result = []
    phases = ("calibration", "validation") if include_validation else (
        "calibration",
    )
    for phase in phases:
        for topology in (1, 2):
            for repetition in (1, 2):
                result.append(_sample(
                    root, topology=topology, phase=phase,
                    repetition=repetition,
                    readiness_ns=1_000_000 * (topology + repetition),
                    authorization_ns=2_000_000 * (topology + repetition),
                ))
    return tuple(result)


def test_materializes_replays_and_plots_calibration_only(
    tmp_path: Path,
) -> None:
    samples = _samples(tmp_path, include_validation=False)
    destination = tmp_path / "calibration-package"
    document, manifest_sha256 = (
        materialize_production_distributed_launch_calibration(
            calibration_id="distributed-calibration-001",
            destination=destination, expected_topologies=(1, 2),
            minimum_repetitions=2, samples=samples,
            trusted_uid=os.getuid(), implementation_sha256="a" * 64,
        )
    )
    assert document["status"] == "calibrated-not-validated"
    assert document["qualified"] is False
    assert document["recommendations"] == {
        "authorization_timeout_seconds": 30,
        "readiness_timeout_seconds": 30,
    }
    assert (destination / "samples.csv").read_text().count("\n") == 5
    assert b"Distributed launch calibration maxima" in (
        destination / "calibration.svg"
    ).read_bytes()
    replayed, replay_manifest = (
        verify_production_distributed_launch_calibration(
            destination, trusted_uid=os.getuid()
        )
    )
    assert replayed == document
    assert replay_manifest == manifest_sha256


def test_validation_qualifies_only_with_recommended_timeouts(
    tmp_path: Path,
) -> None:
    destination = tmp_path / "validated-package"
    document, _ = materialize_production_distributed_launch_calibration(
        calibration_id="distributed-validation-001",
        destination=destination, expected_topologies=(1, 2),
        minimum_repetitions=2,
        samples=_samples(tmp_path, include_validation=True),
        trusted_uid=os.getuid(), implementation_sha256="b" * 64,
    )
    assert document["status"] == "qualified"
    assert document["qualified"] is True


def test_replay_rejects_derived_or_source_tampering(tmp_path: Path) -> None:
    destination = tmp_path / "tamper-package"
    materialize_production_distributed_launch_calibration(
        calibration_id="distributed-calibration-002",
        destination=destination, expected_topologies=(1, 2),
        minimum_repetitions=2,
        samples=_samples(tmp_path, include_validation=False),
        trusted_uid=os.getuid(), implementation_sha256="c" * 64,
    )
    table = destination / "samples.csv"
    table.write_bytes(table.read_bytes() + b"tampered\n")
    with pytest.raises(
        ProductionDistributedLaunchCalibrationError,
        match="manifest disagrees",
    ):
        verify_production_distributed_launch_calibration(
            destination, trusted_uid=os.getuid()
        )


def test_refuses_incomplete_topology_repetitions(tmp_path: Path) -> None:
    samples = _samples(tmp_path, include_validation=False)
    with pytest.raises(
        ProductionDistributedLaunchCalibrationError,
        match="repetitions are incomplete",
    ):
        materialize_production_distributed_launch_calibration(
            calibration_id="distributed-calibration-003",
            destination=tmp_path / "incomplete",
            expected_topologies=(1, 2), minimum_repetitions=3,
            samples=samples, trusted_uid=os.getuid(),
            implementation_sha256=hashlib.sha256(b"implementation").hexdigest(),
        )
