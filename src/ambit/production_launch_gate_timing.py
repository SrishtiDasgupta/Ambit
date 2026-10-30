"""Canonical task launch-gate latency evidence."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


PRODUCTION_LAUNCH_GATE_TIMING_SCHEMA_V01 = (
    "ambit.production-launch-gate-timing/v0.1"
)
_TOKEN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,255}$")


@dataclass(frozen=True)
class ProductionLaunchGateTiming:
    run_id: str
    job_id: int
    step_number: int
    node_name: str
    local_task_id: int
    callback_monotonic_ns: int
    helper_monotonic_ns: int
    authorization_monotonic_ns: int
    observed_at_utc: datetime
    schema_version: str = PRODUCTION_LAUNCH_GATE_TIMING_SCHEMA_V01

    def __post_init__(self) -> None:
        if (
            self.schema_version != PRODUCTION_LAUNCH_GATE_TIMING_SCHEMA_V01
            or _TOKEN.fullmatch(self.run_id) is None
            or _TOKEN.fullmatch(self.node_name) is None
            or isinstance(self.job_id, bool)
            or self.job_id < 1
            or isinstance(self.step_number, bool)
            or self.step_number < 0
            or isinstance(self.local_task_id, bool)
            or self.local_task_id < 0
            or isinstance(self.callback_monotonic_ns, bool)
            or not isinstance(self.callback_monotonic_ns, int)
            or self.callback_monotonic_ns < 1
            or isinstance(self.helper_monotonic_ns, bool)
            or not isinstance(self.helper_monotonic_ns, int)
            or self.helper_monotonic_ns < self.callback_monotonic_ns
            or isinstance(self.authorization_monotonic_ns, bool)
            or not isinstance(self.authorization_monotonic_ns, int)
            or self.authorization_monotonic_ns < self.helper_monotonic_ns
            or self.observed_at_utc.tzinfo is None
            or self.observed_at_utc.utcoffset() is None
        ):
            raise ValueError("launch gate timing is invalid")


def encode_production_launch_gate_timing(
    value: ProductionLaunchGateTiming,
) -> bytes:
    if not isinstance(value, ProductionLaunchGateTiming):
        raise TypeError("value must be launch gate timing")
    document = {
        "schema_version": value.schema_version,
        "run_id": value.run_id,
        "job_id": value.job_id,
        "step_number": value.step_number,
        "node_name": value.node_name,
        "local_task_id": value.local_task_id,
        "callback_monotonic_ns": value.callback_monotonic_ns,
        "helper_monotonic_ns": value.helper_monotonic_ns,
        "authorization_monotonic_ns": value.authorization_monotonic_ns,
        "helper_spawn_duration_ns": (
            value.helper_monotonic_ns - value.callback_monotonic_ns
        ),
        "authorization_wait_duration_ns": (
            value.authorization_monotonic_ns - value.helper_monotonic_ns
        ),
        "gate_duration_ns": (
            value.authorization_monotonic_ns - value.callback_monotonic_ns
        ),
        "observed_at_utc": value.observed_at_utc.isoformat().replace(
            "+00:00", "Z"
        ),
    }
    return (
        json.dumps(
            document,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def write_production_launch_gate_timing(
    path: Path, value: ProductionLaunchGateTiming
) -> None:
    payload = encode_production_launch_gate_timing(value)
    descriptor = os.open(
        path,
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0),
        0o400,
    )
    try:
        os.fchmod(descriptor, 0o400)
        os.write(descriptor, payload)
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
