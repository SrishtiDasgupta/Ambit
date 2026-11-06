"""CLI for workload-neutral trusted executable identity packages."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .trusted_executable_identity_package import (
    TrustedExecutableIdentityPackageError,
    create_trusted_executable_identity_package,
    verify_trusted_executable_identity_package,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-trusted-executable-identity-v01")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create")
    for name in (
        "source_manifest",
        "process_stream",
        "process_projection",
        "observations",
        "destination",
    ):
        create.add_argument(name, type=Path)
    create.add_argument("--runtime-implementation", required=True, type=Path)
    create.add_argument("--observer-implementation", required=True, type=Path)
    create.add_argument("--trust-domain", required=True)
    for name in (
        "source-manifest-sha256",
        "process-stream-sha256",
        "process-projection-sha256",
        "observations-sha256",
        "observer-implementation-sha256",
        "runtime-implementation-sha256",
    ):
        create.add_argument(f"--{name}", required=True)
    verify = commands.add_parser("verify")
    verify.add_argument("destination", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.command == "create":
            result = create_trusted_executable_identity_package(
                source_manifest=arguments.source_manifest,
                process_stream=arguments.process_stream,
                process_projection=arguments.process_projection,
                observations=arguments.observations,
                observer_implementation=arguments.observer_implementation,
                runtime_implementation=arguments.runtime_implementation,
                destination=arguments.destination,
                source_manifest_sha256=arguments.source_manifest_sha256,
                process_stream_sha256=arguments.process_stream_sha256,
                process_projection_sha256=arguments.process_projection_sha256,
                observations_sha256=arguments.observations_sha256,
                observer_implementation_sha256=(
                    arguments.observer_implementation_sha256
                ),
                runtime_implementation_sha256=(
                    arguments.runtime_implementation_sha256
                ),
                trust_domain=arguments.trust_domain,
            )
        else:
            result = verify_trusted_executable_identity_package(
                arguments.destination
            )
    except (OSError, TrustedExecutableIdentityPackageError) as exc:
        print(f"ambit-trusted-executable-identity-v01: {exc}", file=sys.stderr)
        return 65
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
