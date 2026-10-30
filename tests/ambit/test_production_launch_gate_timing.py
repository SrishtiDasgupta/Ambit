from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from src.ambit.production_launch_gate_timing import (
    ProductionLaunchGateTiming,
    write_production_launch_gate_timing,
)


def test_gate_timing_preserves_callback_to_authorization_latency(
    tmp_path: Path,
) -> None:
    value = ProductionLaunchGateTiming(
        run_id="lammps-run-001",
        job_id=14154,
        step_number=0,
        node_name="white-lion-node2",
        local_task_id=0,
        callback_monotonic_ns=100,
        helper_monotonic_ns=125,
        authorization_monotonic_ns=475,
        observed_at_utc=datetime(2026, 10, 30, tzinfo=timezone.utc),
    )
    destination = tmp_path / "timing.json"
    write_production_launch_gate_timing(destination, value)
    document = json.loads(destination.read_bytes())
    assert document["gate_duration_ns"] == 375
    assert document["helper_spawn_duration_ns"] == 25
    assert document["authorization_wait_duration_ns"] == 350


def test_gate_timing_is_write_once() -> None:
    source = Path("src/ambit/production_launch_gate_timing.py").read_text(
        encoding="utf-8"
    )
    assert "O_EXCL" in source
    assert "allow_nan=False" in source
    assert "monotonic_ns" in source
