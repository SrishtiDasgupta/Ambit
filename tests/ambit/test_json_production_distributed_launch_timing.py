from __future__ import annotations

import hashlib
import os
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.ambit.schemas.production_distributed_launch_timing import (
    ProductionDistributedLaunchTiming,
    ProductionDistributedLaunchTimingMilestone,
    ProductionDistributedLaunchTimingValidationError,
)
from src.ambit.storage.json_production_distributed_launch_timing import (
    ProductionDistributedLaunchTimingDecodeError,
    decode_production_distributed_launch_timing,
    encode_production_distributed_launch_timing,
    load_production_distributed_launch_timing,
    write_production_distributed_launch_timing,
)


NOW = datetime(2026, 10, 28, 12, 0, tzinfo=timezone.utc)
NODES = ("white-lion-node3", "white-lion-node4")


def _timing() -> ProductionDistributedLaunchTiming:
    return ProductionDistributedLaunchTiming(
        run_id="distributed-calibration-001",
        job_id=14247,
        step_id="14247.0",
        role="coordinator",
        node_name="white-lion-node3",
        expected_nodes=NODES,
        readiness_delivered_nodes=NODES,
        authorization_delivered_nodes=NODES,
        readiness_timeout_seconds=30,
        authorization_timeout_seconds=60,
        milestones=(
            ProductionDistributedLaunchTimingMilestone(
                "listener-ready", 1_000_000
            ),
            ProductionDistributedLaunchTimingMilestone(
                "readiness-authorized", 2_000_000
            ),
            ProductionDistributedLaunchTimingMilestone(
                "launch-authorized", 3_500_000
            ),
        ),
        disposition="authorized",
        terminal_stage="launch-authorized",
        reason_code=None,
        started_at_utc=NOW,
        completed_at_utc=NOW + timedelta(seconds=1),
    )


def test_timing_round_trips_and_loads_by_exact_identity(
    tmp_path: Path,
) -> None:
    value = _timing()
    payload = encode_production_distributed_launch_timing(value)
    assert decode_production_distributed_launch_timing(payload) == value
    destination = tmp_path / "timing.json"
    digest = write_production_distributed_launch_timing(destination, value)
    assert digest == hashlib.sha256(payload).hexdigest()
    assert load_production_distributed_launch_timing(
        destination, expected_sha256=digest, trusted_uid=os.getuid()
    ) == value
    with pytest.raises(FileExistsError):
        write_production_distributed_launch_timing(destination, value)


def test_timing_loader_rejects_digest_or_byte_substitution(
    tmp_path: Path,
) -> None:
    destination = tmp_path / "timing.json"
    digest = write_production_distributed_launch_timing(
        destination, _timing()
    )
    with pytest.raises(
        ProductionDistributedLaunchTimingDecodeError,
        match="identity disagrees",
    ):
        load_production_distributed_launch_timing(
            destination, expected_sha256="0" * 64,
            trusted_uid=os.getuid(),
        )
    destination.write_bytes(destination.read_bytes().replace(
        b'"authorization_timeout_seconds":60',
        b'"authorization_timeout_seconds":61',
    ))
    with pytest.raises(ProductionDistributedLaunchTimingDecodeError):
        load_production_distributed_launch_timing(
            destination, expected_sha256=digest, trusted_uid=os.getuid()
        )


def test_timing_refuses_reordered_milestones_and_false_success() -> None:
    value = _timing()
    with pytest.raises(
        ProductionDistributedLaunchTimingValidationError,
        match="milestones",
    ):
        replace(value, milestones=tuple(reversed(value.milestones)))
    with pytest.raises(
        ProductionDistributedLaunchTimingValidationError,
        match="terminal outcome",
    ):
        replace(value, authorization_delivered_nodes=NODES[:1])


def test_failed_timing_retains_partial_delivery() -> None:
    value = replace(
        _timing(),
        readiness_delivered_nodes=NODES[:1],
        authorization_delivered_nodes=(),
        milestones=_timing().milestones[:1],
        disposition="failed",
        terminal_stage="readiness",
        reason_code="readiness-failed",
    )
    assert decode_production_distributed_launch_timing(
        encode_production_distributed_launch_timing(value)
    ) == value
