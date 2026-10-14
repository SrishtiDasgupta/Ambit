"""Command line entry point for the filesystem channel qualification binding."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .filesystem_channel_qualification_binding import (
    FilesystemChannelImplementationSources,
    FilesystemChannelQualificationBindingError,
    FilesystemChannelValidatorSources,
    materialize_filesystem_channel_qualification_binding,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-bind-filesystem-channel-v01",
        description=(
            "verify one sealed filesystem qualification campaign and atomically "
            "publish its complete source-bound channel binding"
        ),
    )
    parser.add_argument("campaign_root", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--collector", required=True, type=Path)
    parser.add_argument("--bpf-object", required=True, type=Path)
    parser.add_argument("--abi-decoder", required=True, type=Path)
    parser.add_argument("--capture-finalizer", required=True, type=Path)
    parser.add_argument("--capture-materializer", required=True, type=Path)
    parser.add_argument("--jsonl-codec", required=True, type=Path)
    parser.add_argument("--outcome-codec", required=True, type=Path)
    parser.add_argument("--record-schema", required=True, type=Path)
    parser.add_argument("--runtime-coordinator", required=True, type=Path)
    parser.add_argument("--runtime-linux", required=True, type=Path)
    parser.add_argument("--campaign-verifier", required=True, type=Path)
    parser.add_argument("--cell-validator", required=True, type=Path)
    parser.add_argument("--qualification-schema", required=True, type=Path)
    parser.add_argument("--qualification-codec", required=True, type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        result = materialize_filesystem_channel_qualification_binding(
            campaign_root=arguments.campaign_root,
            implementation=FilesystemChannelImplementationSources(
                collector=arguments.collector,
                bpf_object=arguments.bpf_object,
                abi_decoder=arguments.abi_decoder,
                capture_finalizer=arguments.capture_finalizer,
                capture_materializer=arguments.capture_materializer,
                jsonl_codec=arguments.jsonl_codec,
                outcome_codec=arguments.outcome_codec,
                record_schema=arguments.record_schema,
                runtime_coordinator=arguments.runtime_coordinator,
                runtime_linux=arguments.runtime_linux,
            ),
            validator=FilesystemChannelValidatorSources(
                campaign_verifier=arguments.campaign_verifier,
                cell_validator=arguments.cell_validator,
                qualification_schema=arguments.qualification_schema,
                qualification_codec=arguments.qualification_codec,
            ),
            destination=arguments.destination,
        )
    except (FilesystemChannelQualificationBindingError, FileExistsError) as exc:
        print(f"ambit-bind-filesystem-channel-v01: {exc}", file=sys.stderr)
        return 65
    print(
        json.dumps(
            {
                "channel": result.binding.channel.value,
                "configuration_sha256": result.binding.configuration_sha256,
                "implementation_sha256": result.binding.implementation_sha256,
                "qualification_run_id": result.binding.qualification_run_id,
                "source_evidence_sha256": result.binding.source_evidence_sha256,
                "validator_implementation_sha256": (
                    result.binding.validator_implementation_sha256
                ),
                "destination": str(arguments.destination),
            },
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
