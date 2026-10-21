from __future__ import annotations

from pathlib import Path

from src.ambit.production_negative_sensor_bundle_interruption_cli import parser
from src.ambit.schemas.sensor_bundle import SensorChannel


def test_cli_requires_the_frozen_channel_order_and_interruption_milestone() -> None:
    arguments = parser().parse_args(
        [
            "manifest-published",
            "/tmp/output",
            "run-001",
            "--plan",
            "/tmp/plan",
            "--compatibility-manifest",
            "/tmp/compatibility",
            "--workload-ready",
            "/tmp/ready",
            "--workload-release",
            "/tmp/release",
            *[
                value
                for channel in SensorChannel
                for value in ("--channel", channel.value, f"/tmp/{channel.value}")
            ],
        ]
    )

    assert arguments.milestone == "manifest-published"
    assert arguments.destination == Path("/tmp/output")
    assert tuple(item[0] for item in arguments.channel) == tuple(
        channel.value for channel in SensorChannel
    )
