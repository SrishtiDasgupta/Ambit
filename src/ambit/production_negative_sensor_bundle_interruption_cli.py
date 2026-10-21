"""Root-side N08 fail-stop command for one seven-channel bundle milestone."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

from .production_negative_sensor_bundle_interruption import (
    ProductionNegativeSensorBundleInterruptionError,
    interrupt_production_sensor_bundle_publication,
)
from .production_sensor_bundle_package import (
    PRODUCTION_SENSOR_BUNDLE_PUBLICATION_MILESTONES_V01,
    ProductionSensorBundlePackageError,
    ProductionSensorBundlePackageSources,
)
from .schemas.sensor_bundle import SensorChannel


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(
        prog="ambit-interrupt-production-sensor-bundle-v01",
        description=(
            "qualification-only fail-stop at one durable sensor-bundle milestone"
        ),
    )
    result.add_argument(
        "milestone",
        choices=PRODUCTION_SENSOR_BUNDLE_PUBLICATION_MILESTONES_V01,
    )
    result.add_argument("destination", type=Path)
    result.add_argument("run_id")
    result.add_argument("--plan", type=Path, required=True)
    result.add_argument("--compatibility-manifest", type=Path, required=True)
    result.add_argument("--workload-ready", type=Path, required=True)
    result.add_argument("--workload-release", type=Path, required=True)
    result.add_argument(
        "--channel",
        nargs=2,
        action="append",
        metavar=("CHANNEL", "DIRECTORY"),
        required=True,
    )
    return result


def _sources(arguments: argparse.Namespace) -> ProductionSensorBundlePackageSources:
    channels = tuple(
        (SensorChannel(name), Path(path)) for name, path in arguments.channel
    )
    if tuple(item[0] for item in channels) != tuple(SensorChannel):
        raise ProductionSensorBundlePackageError(
            "channels must use the frozen seven-channel order"
        )
    return ProductionSensorBundlePackageSources(
        plan_path=arguments.plan,
        compatibility_manifest_path=arguments.compatibility_manifest,
        workload_ready_path=arguments.workload_ready,
        workload_release_path=arguments.workload_release,
        channel_directories=channels,
    )


def main(argv: list[str] | None = None) -> int:
    command = parser()
    arguments = command.parse_args(argv)
    try:
        interrupt_production_sensor_bundle_publication(
            milestone=arguments.milestone,
            destination=arguments.destination,
            run_id=arguments.run_id,
            sources=_sources(arguments),
            finished_at_utc=datetime.now(timezone.utc),
        )
    except (OSError, TypeError, ValueError, ProductionSensorBundlePackageError,
            ProductionNegativeSensorBundleInterruptionError) as exc:
        print(
            f"ambit-interrupt-production-sensor-bundle-v01: {exc}",
            file=sys.stderr,
        )
        return 65
    return 65


if __name__ == "__main__":
    raise SystemExit(main())
