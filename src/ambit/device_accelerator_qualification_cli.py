"""CLI for sealing and independently replaying accelerator qualification."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .device_accelerator_qualification import (
    DeviceAcceleratorQualificationError,
    DeviceAcceleratorQualificationProfile,
    materialize_device_accelerator_qualification,
    verify_device_accelerator_qualification,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-qualify-device-accelerator-v01"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    seal = commands.add_parser("seal")
    seal.add_argument("source_capture", type=Path)
    seal.add_argument("destination", type=Path)
    seal.add_argument("--cell-id", required=True)
    seal.add_argument(
        "--profile",
        required=True,
        choices=tuple(item.value for item in DeviceAcceleratorQualificationProfile),
    )
    verify = commands.add_parser("verify")
    verify.add_argument("qualification_root", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.command == "seal":
            result = materialize_device_accelerator_qualification(
                source_capture=arguments.source_capture,
                destination=arguments.destination,
                cell_id=arguments.cell_id,
                profile=DeviceAcceleratorQualificationProfile(arguments.profile),
            )
        else:
            result = verify_device_accelerator_qualification(
                arguments.qualification_root
            )
    except (
        DeviceAcceleratorQualificationError,
        FileExistsError,
        OSError,
        ValueError,
    ) as exc:
        print(f"ambit-qualify-device-accelerator-v01: {exc}", file=sys.stderr)
        return 65
    qualification = result.qualification
    print(
        json.dumps(
            {
                "output": str(result.directory),
                "run_id": qualification.run_id,
                "cell_id": qualification.cell_id,
                "profile": qualification.profile.value,
                "job_id": qualification.job_id,
                "node_name": qualification.node_name,
                "disposition": qualification.disposition,
                "failures": list(qualification.failures),
                "verification": "pass",
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return 0 if qualification.disposition == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
