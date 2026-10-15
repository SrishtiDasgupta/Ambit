"""CLI for sealing and independently replaying a production sensor bundle."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path

from .production_sensor_bundle_package import (
    ProductionSensorBundlePackageError,
    ProductionSensorBundlePackageSources,
    materialize_production_sensor_bundle_package,
    verify_production_sensor_bundle_package,
)
from .schemas.sensor_bundle import SensorChannel


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(
        prog="ambit-production-sensor-bundle-v01",
        description="seal or independently replay one seven-channel package",
    )
    commands = result.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create")
    create.add_argument("destination", type=Path)
    create.add_argument("run_id")
    create.add_argument("--plan", type=Path, required=True)
    create.add_argument("--compatibility-manifest", type=Path, required=True)
    create.add_argument("--workload-ready", type=Path, required=True)
    create.add_argument("--workload-release", type=Path, required=True)
    create.add_argument(
        "--channel",
        nargs=2,
        action="append",
        metavar=("CHANNEL", "DIRECTORY"),
        required=True,
    )
    verify = commands.add_parser("verify")
    verify.add_argument("directory", type=Path)
    return result


def _create(arguments: argparse.Namespace):
    channels = tuple(
        (SensorChannel(name), Path(path)) for name, path in arguments.channel
    )
    if tuple(item[0] for item in channels) != tuple(SensorChannel):
        raise ProductionSensorBundlePackageError(
            "channels must use the frozen seven-channel order"
        )
    sources = ProductionSensorBundlePackageSources(
        plan_path=arguments.plan,
        compatibility_manifest_path=arguments.compatibility_manifest,
        workload_ready_path=arguments.workload_ready,
        workload_release_path=arguments.workload_release,
        channel_directories=channels,
    )
    return materialize_production_sensor_bundle_package(
        destination=arguments.destination,
        run_id=arguments.run_id,
        sources=sources,
        finished_at_utc=datetime.now(timezone.utc),
    )


def _report(result, *, verification: bool) -> None:
    if verification:
        print("verification=pass")
    print(f"output={result.directory}")
    print(f"run_id={result.run_id}")
    print(
        "qualified="
        + ("true" if result.terminal.qualification.qualified else "false")
    )
    print(f"manifest_sha256={result.manifest_sha256}")


def main(argv: list[str] | None = None) -> int:
    command = parser()
    arguments = command.parse_args(argv)
    try:
        if arguments.command == "create":
            result = _create(arguments)
            _report(result, verification=False)
        else:
            result = verify_production_sensor_bundle_package(arguments.directory)
            _report(result, verification=True)
    except (OSError, TypeError, ValueError, ProductionSensorBundlePackageError) as exc:
        command.exit(65, f"ambit-production-sensor-bundle-v01: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
