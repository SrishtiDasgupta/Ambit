"""CLI for source-bound admission of the device-accelerator channel."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .device_accelerator_qualification_binding import (
    DeviceAcceleratorImplementationSources,
    DeviceAcceleratorQualificationBindingError,
    DeviceAcceleratorValidatorSources,
    materialize_device_accelerator_qualification_binding,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-bind-device-accelerator-channel-v01",
        description="bind sealed device qualification to exact production sources",
    )
    parser.add_argument("qualification_root", type=Path)
    parser.add_argument("preservation_root", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--applicability-reconciler", type=Path, required=True)
    parser.add_argument("--capture-materializer", type=Path, required=True)
    parser.add_argument("--linux-observer", type=Path, required=True)
    parser.add_argument("--outcome-codec", type=Path, required=True)
    parser.add_argument("--snapshot-codec", type=Path, required=True)
    parser.add_argument("--snapshot-schema", type=Path, required=True)
    parser.add_argument("--qualification-verifier", type=Path, required=True)
    parser.add_argument("--preservation-verifier", type=Path, required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        result = materialize_device_accelerator_qualification_binding(
            qualification_root=arguments.qualification_root,
            preservation_root=arguments.preservation_root,
            implementation=DeviceAcceleratorImplementationSources(
                applicability_reconciler=arguments.applicability_reconciler,
                capture_materializer=arguments.capture_materializer,
                linux_observer=arguments.linux_observer,
                outcome_codec=arguments.outcome_codec,
                snapshot_codec=arguments.snapshot_codec,
                snapshot_schema=arguments.snapshot_schema,
            ),
            validator=DeviceAcceleratorValidatorSources(
                qualification_verifier=arguments.qualification_verifier,
                preservation_verifier=arguments.preservation_verifier,
            ),
            destination=arguments.destination,
        )
    except (OSError, ValueError, DeviceAcceleratorQualificationBindingError) as exc:
        print(f"ambit-bind-device-accelerator-channel-v01: {exc}", file=sys.stderr)
        return 65
    binding = result.binding
    print(
        json.dumps(
            {
                "channel": binding.channel.value,
                "destination": str(arguments.destination),
                "qualification_run_id": binding.qualification_run_id,
                "configuration_sha256": binding.configuration_sha256,
                "implementation_sha256": binding.implementation_sha256,
                "source_evidence_sha256": binding.source_evidence_sha256,
                "validator_implementation_sha256": (
                    binding.validator_implementation_sha256
                ),
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
