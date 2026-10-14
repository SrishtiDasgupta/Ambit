"""CLI for the source-bound production network qualification binding."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .network_channel_qualification_binding import (
    NetworkChannelImplementationSources,
    NetworkChannelQualificationBindingError,
    NetworkChannelValidatorSources,
    materialize_network_channel_qualification_binding,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-bind-network-channel-v01",
        description=(
            "verify clean, lifecycle, and preserved production-network evidence "
            "and atomically publish its complete source-bound qualification binding"
        ),
    )
    parser.add_argument("clean_root", type=Path)
    parser.add_argument("lifecycle_root", type=Path)
    parser.add_argument("clean_preservation_root", type=Path)
    parser.add_argument("lifecycle_preservation_root", type=Path)
    parser.add_argument("lifecycle_run_id")
    parser.add_argument("destination", type=Path)
    parser.add_argument("--repository-root", required=True, type=Path)
    parser.add_argument("--lifecycle-collector", required=True, type=Path)
    parser.add_argument("--lifecycle-bpf", required=True, type=Path)
    parser.add_argument("--connect-collector", required=True, type=Path)
    parser.add_argument("--connect-bpf", required=True, type=Path)
    parser.add_argument("--dns-collector", required=True, type=Path)
    parser.add_argument("--dns-bpf", required=True, type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    root = arguments.repository_root
    try:
        result = materialize_network_channel_qualification_binding(
            clean_root=arguments.clean_root,
            lifecycle_root=arguments.lifecycle_root,
            clean_preservation_root=arguments.clean_preservation_root,
            lifecycle_preservation_root=arguments.lifecycle_preservation_root,
            lifecycle_run_id=arguments.lifecycle_run_id,
            implementation=NetworkChannelImplementationSources(
                lifecycle_collector=arguments.lifecycle_collector,
                lifecycle_bpf=arguments.lifecycle_bpf,
                connect_collector=arguments.connect_collector,
                connect_bpf=arguments.connect_bpf,
                dns_collector=arguments.dns_collector,
                dns_bpf=arguments.dns_bpf,
                capture_finalizer=root / "src/ambit/network_channel_capture.py",
                capture_materializer=root / "src/ambit/network_channel_capture_run.py",
                runtime_coordinator=root / "src/ambit/network_channel_runtime.py",
                runtime_linux=root / "src/ambit/network_channel_runtime_linux.py",
                socket_decoder=root / "src/ambit/network_socket_operation_v03.py",
                dns_decoder=root / "src/ambit/network_dns_calibration_capture.py",
                dns_projector=root / "src/ambit/network_dns_packet_projection.py",
                record_schema=root / "src/ambit/schemas/network_sensor_records.py",
                jsonl_codec=root / "src/ambit/storage/jsonl_network_sensor_records.py",
                outcome_codec=root / "src/ambit/storage/json_sensor_bundle.py",
            ),
            validator=NetworkChannelValidatorSources(
                qualification_semantics=root / "src/ambit/network_channel_qualification.py",
                qualification_verifier=(
                    root / "src/ambit/network_channel_qualification_verifier.py"
                ),
                lifecycle_semantics=(
                    root / "src/ambit/network_channel_lifecycle_qualification.py"
                ),
                lifecycle_campaign_verifier=(
                    root / "src/ambit/network_channel_lifecycle_campaign.py"
                ),
                preservation_verifier=(
                    root / "src/ambit/network_channel_preservation.py"
                ),
            ),
            destination=arguments.destination,
        )
    except (NetworkChannelQualificationBindingError, FileExistsError) as exc:
        print(f"ambit-bind-network-channel-v01: {exc}", file=sys.stderr)
        return 65
    print(
        json.dumps(
            {
                "channel": result.binding.channel.value,
                "configuration_sha256": result.binding.configuration_sha256,
                "destination": str(arguments.destination),
                "implementation_sha256": result.binding.implementation_sha256,
                "qualification_run_id": result.binding.qualification_run_id,
                "source_evidence_sha256": result.binding.source_evidence_sha256,
                "validator_implementation_sha256": (
                    result.binding.validator_implementation_sha256
                ),
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
