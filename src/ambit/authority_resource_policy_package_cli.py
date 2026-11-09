"""CLI for generic replayable resource-policy resolution."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .authority_resource_policy_package import (
    AuthorityResourcePolicyPackageError,
    create_authority_resource_policy_package,
    verify_authority_resource_policy_package,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ambit-authority-resource-policy-v01")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create")
    create.add_argument("operation_root", type=Path)
    create.add_argument("observations", type=Path)
    create.add_argument("resource_policy", type=Path)
    create.add_argument("dynamic_bindings", type=Path)
    create.add_argument("destination", type=Path)
    create.add_argument("--resolver", required=True, type=Path)
    create.add_argument("--package-implementation", required=True, type=Path)
    create.add_argument("--operation-manifest-sha256", required=True)
    create.add_argument("--observations-sha256", required=True)
    create.add_argument("--resource-policy-sha256", required=True)
    create.add_argument("--dynamic-bindings-sha256", required=True)
    create.add_argument("--resolver-sha256", required=True)
    create.add_argument("--package-implementation-sha256", required=True)
    verify = commands.add_parser("verify")
    verify.add_argument("directory", type=Path)
    arguments = parser.parse_args(argv)
    try:
        if arguments.command == "create":
            result = create_authority_resource_policy_package(
                operation_root=arguments.operation_root,
                observations=arguments.observations,
                resource_policy=arguments.resource_policy,
                dynamic_bindings=arguments.dynamic_bindings,
                resolver=arguments.resolver,
                package_implementation=arguments.package_implementation,
                destination=arguments.destination,
                operation_manifest_sha256=arguments.operation_manifest_sha256,
                observations_sha256=arguments.observations_sha256,
                resource_policy_sha256=arguments.resource_policy_sha256,
                dynamic_bindings_sha256=arguments.dynamic_bindings_sha256,
                resolver_sha256=arguments.resolver_sha256,
                package_implementation_sha256=(
                    arguments.package_implementation_sha256
                ),
            )
        else:
            result = verify_authority_resource_policy_package(arguments.directory)
    except (AuthorityResourcePolicyPackageError, OSError, TypeError, ValueError) as exc:
        print(f"ambit-authority-resource-policy-v01: {exc}", file=sys.stderr)
        return 65
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
