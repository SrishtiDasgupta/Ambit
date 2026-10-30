"""CLI for preparing immutable LAMMPS measurement profiles."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from .lammps_measurement_profiles import (
    LammpsMeasurementProfileError,
    prepare_lammps_measurement_profiles,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-prepare-lammps-measurement-profiles-v01"
    )
    parser.add_argument("controller_kind", choices=("agent", "deterministic"))
    parser.add_argument("qualification_id")
    parser.add_argument("destination", type=Path)
    parser.add_argument("--evidence-root", required=True, type=Path)
    parser.add_argument("--expected-node", required=True)
    parser.add_argument("--smoke-profile", required=True, type=Path)
    parser.add_argument("--pki-profile", required=True, type=Path)
    parser.add_argument("--pki-id", required=True)
    parser.add_argument("--gateway", required=True, type=Path)
    parser.add_argument("--gateway-sha256", required=True)
    parser.add_argument("--normalizer", required=True, type=Path)
    parser.add_argument("--normalizer-sha256", required=True)
    parser.add_argument("--coordinator-address", required=True)
    parser.add_argument("--coordinator-port", required=True, type=int)
    parser.add_argument("--initial-mpi-ranks", type=int, choices=(1, 2))
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        destination = prepare_lammps_measurement_profiles(
            controller_kind=arguments.controller_kind,
            qualification_id=arguments.qualification_id,
            destination=arguments.destination,
            evidence_root=arguments.evidence_root,
            expected_node=arguments.expected_node,
            smoke_profile_path=arguments.smoke_profile,
            pki_profile_path=arguments.pki_profile,
            pki_id=arguments.pki_id,
            gateway_path=arguments.gateway,
            gateway_sha256=arguments.gateway_sha256,
            normalizer_path=arguments.normalizer,
            normalizer_sha256=arguments.normalizer_sha256,
            coordinator_address=arguments.coordinator_address,
            coordinator_port=arguments.coordinator_port,
            initial_mpi_ranks=arguments.initial_mpi_ranks,
        )
    except (FileExistsError, LammpsMeasurementProfileError, OSError) as exc:
        print(f"ambit-prepare-lammps-measurement-profiles-v01: {exc}", file=sys.stderr)
        return 65
    manifest = destination / "SHA256SUMS"
    print(
        json.dumps(
            {
                "controller_kind": arguments.controller_kind,
                "destination": str(destination),
                "manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest(),
                "qualification_id": arguments.qualification_id,
                "verification": "pass",
            },
            separators=(",", ":"),
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

