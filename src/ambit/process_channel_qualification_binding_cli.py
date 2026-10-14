"""Command-line materializer for a source-bound process-lifecycle channel."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .process_channel_qualification_binding import (
    ProcessChannelImplementationSources,
    ProcessChannelQualificationBindingError,
    ProcessChannelValidatorSources,
    materialize_process_channel_qualification_binding,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-bind-process-channel-v01",
        description="bind sealed Phase-B process evidence to exact production sources",
    )
    parser.add_argument("campaign_root", type=Path)
    parser.add_argument("analysis", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--preservation", type=Path, required=True)
    parser.add_argument("--collector", type=Path, required=True)
    parser.add_argument("--bpf-object", type=Path, required=True)
    parser.add_argument("--record-schema", type=Path, required=True)
    parser.add_argument("--jsonl-codec", type=Path, required=True)
    parser.add_argument("--capture-materializer", type=Path, required=True)
    parser.add_argument("--runtime-coordinator", type=Path, required=True)
    parser.add_argument("--runtime-linux", type=Path, required=True)
    parser.add_argument("--outcome-codec", type=Path, required=True)
    parser.add_argument("--boundary-analyzer", type=Path, required=True)
    parser.add_argument("--boundary-validator", type=Path, required=True)
    parser.add_argument("--calibration-codec", type=Path, required=True)
    parser.add_argument("--campaign-codec", type=Path, required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        result = materialize_process_channel_qualification_binding(
            campaign_root=arguments.campaign_root,
            analysis_path=arguments.analysis,
            preservation_root=arguments.preservation,
            implementation=ProcessChannelImplementationSources(
                collector=arguments.collector,
                bpf_object=arguments.bpf_object,
                record_schema=arguments.record_schema,
                jsonl_codec=arguments.jsonl_codec,
                capture_materializer=arguments.capture_materializer,
                runtime_coordinator=arguments.runtime_coordinator,
                runtime_linux=arguments.runtime_linux,
                outcome_codec=arguments.outcome_codec,
            ),
            validator=ProcessChannelValidatorSources(
                boundary_analyzer=arguments.boundary_analyzer,
                boundary_validator=arguments.boundary_validator,
                calibration_codec=arguments.calibration_codec,
                campaign_codec=arguments.campaign_codec,
            ),
            destination=arguments.destination,
        )
    except (OSError, ValueError, ProcessChannelQualificationBindingError) as exc:
        print(f"ambit-bind-process-channel-v01: {exc}", file=sys.stderr)
        return 65
    print(
        json.dumps(
            {
                "channel": result.binding.channel.value,
                "destination": str(arguments.destination),
                "qualification_run_id": result.binding.qualification_run_id,
                "configuration_sha256": result.binding.configuration_sha256,
                "implementation_sha256": result.binding.implementation_sha256,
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
