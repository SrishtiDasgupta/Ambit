"""Command-line materializer for a source-bound credential-context channel."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .credential_context_qualification_binding import (
    CredentialContextImplementationSources,
    CredentialContextQualificationBindingError,
    CredentialContextValidatorSources,
    materialize_credential_context_qualification_binding,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-bind-credential-context-channel-v01",
        description="bind sealed credential qualification to exact production sources",
    )
    parser.add_argument("campaign_root", type=Path)
    parser.add_argument("preservation_root", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--capture-materializer", type=Path, required=True)
    parser.add_argument("--classification-codec", type=Path, required=True)
    parser.add_argument("--classification-schema", type=Path, required=True)
    parser.add_argument("--linux-capture", type=Path, required=True)
    parser.add_argument("--outcome-codec", type=Path, required=True)
    parser.add_argument("--outcome-mapper", type=Path, required=True)
    parser.add_argument("--snapshot-codec", type=Path, required=True)
    parser.add_argument("--snapshot-schema", type=Path, required=True)
    parser.add_argument("--campaign-verifier", type=Path, required=True)
    parser.add_argument("--preservation-verifier", type=Path, required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        result = materialize_credential_context_qualification_binding(
            campaign_root=arguments.campaign_root,
            preservation_root=arguments.preservation_root,
            implementation=CredentialContextImplementationSources(
                capture_materializer=arguments.capture_materializer,
                classification_codec=arguments.classification_codec,
                classification_schema=arguments.classification_schema,
                linux_capture=arguments.linux_capture,
                outcome_codec=arguments.outcome_codec,
                outcome_mapper=arguments.outcome_mapper,
                snapshot_codec=arguments.snapshot_codec,
                snapshot_schema=arguments.snapshot_schema,
            ),
            validator=CredentialContextValidatorSources(
                campaign_verifier=arguments.campaign_verifier,
                preservation_verifier=arguments.preservation_verifier,
            ),
            destination=arguments.destination,
        )
    except (OSError, ValueError, CredentialContextQualificationBindingError) as exc:
        print(f"ambit-bind-credential-context-channel-v01: {exc}", file=sys.stderr)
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
