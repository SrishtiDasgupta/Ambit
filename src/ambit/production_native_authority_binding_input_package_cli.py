"""CLI for replayable trusted native authority-binding inputs."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .production_native_authority_binding_input_package import (
    ProductionNativeAuthorityBindingInputPackageError,
    create_production_native_authority_binding_input_package,
    verify_production_native_authority_binding_input_package,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-production-native-authority-binding-input-v01"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create")
    create.add_argument("binding_plan", type=Path)
    create.add_argument("native_run_plan", type=Path)
    create.add_argument("native_run_binding", type=Path)
    create.add_argument("native_identity_evidence", type=Path)
    create.add_argument("destination", type=Path)
    create.add_argument("--runtime-implementation", required=True, type=Path)
    create.add_argument("--producer-implementation", required=True, type=Path)
    create.add_argument("--binding-plan-sha256", required=True)
    create.add_argument("--native-run-plan-sha256", required=True)
    create.add_argument("--native-run-binding-sha256", required=True)
    create.add_argument("--native-identity-evidence-sha256", required=True)
    create.add_argument("--runtime-implementation-sha256", required=True)
    create.add_argument("--producer-implementation-sha256", required=True)
    create.add_argument("--run-binding-source-artifact-id", required=True)
    create.add_argument("--run-binding-trust-domain", required=True)
    create.add_argument("--run-binding-address-trust-domain", required=True)
    verify = commands.add_parser("verify")
    verify.add_argument("destination", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.command == "create":
            result = create_production_native_authority_binding_input_package(
                binding_plan=arguments.binding_plan,
                native_run_plan=arguments.native_run_plan,
                native_run_binding=arguments.native_run_binding,
                native_identity_evidence=arguments.native_identity_evidence,
                runtime_implementation=arguments.runtime_implementation,
                producer_implementation=arguments.producer_implementation,
                destination=arguments.destination,
                binding_plan_sha256=arguments.binding_plan_sha256,
                native_run_plan_sha256=arguments.native_run_plan_sha256,
                native_run_binding_sha256=arguments.native_run_binding_sha256,
                native_identity_evidence_sha256=(
                    arguments.native_identity_evidence_sha256
                ),
                runtime_implementation_sha256=(
                    arguments.runtime_implementation_sha256
                ),
                producer_implementation_sha256=(
                    arguments.producer_implementation_sha256
                ),
                run_binding_source_artifact_id=(
                    arguments.run_binding_source_artifact_id
                ),
                run_binding_trust_domain=arguments.run_binding_trust_domain,
                run_binding_address_trust_domain=(
                    arguments.run_binding_address_trust_domain
                ),
            )
        else:
            result = verify_production_native_authority_binding_input_package(
                arguments.destination
            )
    except (ProductionNativeAuthorityBindingInputPackageError, OSError) as exc:
        print(
            f"ambit-production-native-authority-binding-input-v01: {exc}",
            file=sys.stderr,
        )
        return 65
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
