"""CLI for replaying and freezing the source-bound seven-channel plan."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

from .production_sensor_bundle_admission import (
    ProductionChannelBindingRoots,
    ProductionSensorBundleAdmissionError,
    load_qualified_production_sensor_bundle,
)
from .storage.json_sensor_bundle import write_sensor_bundle_plan


def _utc(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("created-at must be ISO-8601") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise argparse.ArgumentTypeError("created-at must include a timezone")
    if parsed.utcoffset() != timedelta(0):
        raise argparse.ArgumentTypeError("created-at must be UTC")
    return parsed


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-admit-production-bundle-v01")
    parser.add_argument("destination", type=Path)
    parser.add_argument("--created-at", type=_utc, required=True)
    parser.add_argument("--process-binding", type=Path, required=True)
    parser.add_argument("--filesystem-binding", type=Path, required=True)
    parser.add_argument("--network-binding", type=Path, required=True)
    parser.add_argument("--credential-binding", type=Path, required=True)
    parser.add_argument("--slurm-binding", type=Path, required=True)
    parser.add_argument("--apptainer-binding", type=Path, required=True)
    parser.add_argument("--device-binding", type=Path, required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        admitted = load_qualified_production_sensor_bundle(
            roots=ProductionChannelBindingRoots(
                process_lifecycle=arguments.process_binding,
                filesystem=arguments.filesystem_binding,
                network_service=arguments.network_binding,
                credential_context=arguments.credential_binding,
                slurm=arguments.slurm_binding,
                apptainer=arguments.apptainer_binding,
                device_accelerator=arguments.device_binding,
            ),
            created_at_utc=arguments.created_at,
        )
        write_sensor_bundle_plan(arguments.destination, admitted.plan)
    except (
        FileExistsError,
        OSError,
        TypeError,
        ValueError,
        ProductionSensorBundleAdmissionError,
    ) as exc:
        print(f"ambit-admit-production-bundle-v01: {exc}", file=sys.stderr)
        return 65
    print(
        json.dumps(
            {
                "destination": str(arguments.destination),
                "channels": len(admitted.plan.channels),
                "qualification_run_ids": {
                    channel.value: run_id
                    for channel, run_id in admitted.qualification_run_ids
                },
                "verification": "pass",
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
