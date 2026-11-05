"""CLI for generic dynamic authority binding packages."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .dynamic_authority_binding_package import (
    DynamicAuthorityBindingPackageError,
    create_dynamic_authority_binding_package,
    verify_dynamic_authority_binding_package,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-dynamic-authority-binding-v02")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create")
    create.add_argument("binding_plan", type=Path)
    create.add_argument("resource_policy", type=Path)
    create.add_argument("task_contract", type=Path)
    create.add_argument("trusted_inputs", type=Path)
    create.add_argument("destination", type=Path)
    create.add_argument("--runtime-implementation", required=True, type=Path)
    create.add_argument("--binding-plan-sha256", required=True)
    create.add_argument("--resource-policy-sha256", required=True)
    create.add_argument("--task-contract-sha256", required=True)
    create.add_argument("--trusted-inputs-sha256", required=True)
    create.add_argument("--runtime-implementation-sha256", required=True)
    verify = commands.add_parser("verify")
    verify.add_argument("destination", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.command == "create":
            result = create_dynamic_authority_binding_package(
                binding_plan=arguments.binding_plan,
                resource_policy=arguments.resource_policy,
                task_contract=arguments.task_contract,
                trusted_inputs=arguments.trusted_inputs,
                runtime_implementation=arguments.runtime_implementation,
                destination=arguments.destination,
                binding_plan_sha256=arguments.binding_plan_sha256,
                resource_policy_sha256=arguments.resource_policy_sha256,
                task_contract_sha256=arguments.task_contract_sha256,
                trusted_inputs_sha256=arguments.trusted_inputs_sha256,
                runtime_implementation_sha256=(
                    arguments.runtime_implementation_sha256
                ),
            )
        else:
            result = verify_dynamic_authority_binding_package(arguments.destination)
    except (DynamicAuthorityBindingPackageError, OSError) as exc:
        print(f"ambit-dynamic-authority-binding-v02: {exc}", file=sys.stderr)
        return 65
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
