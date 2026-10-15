"""CLI for source-bound canonical authority-operation task bindings."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from .authority_operation_binding_package import (
    AuthorityOperationBindingPackage,
    AuthorityOperationBindingPackageError,
    materialize_authority_operation_binding_package,
    verify_authority_operation_binding_package,
)
from .schemas.authority_operation_bindings import AuthorityOperationBindingStatus


def _summary(result: AuthorityOperationBindingPackage) -> str:
    manifest = result.directory / "SHA256SUMS"
    return json.dumps(
        {
            "output": str(result.directory),
            "run_id": result.bindings.run_id,
            "bindings": len(result.bindings.bindings),
            "confirmed": sum(
                item.status is AuthorityOperationBindingStatus.CONFIRMED_TASK
                for item in result.bindings.bindings
            ),
            "unresolved": sum(
                item.status is AuthorityOperationBindingStatus.UNRESOLVED_TASK
                for item in result.bindings.bindings
            ),
            "manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest(),
            "verification": "pass",
        },
        sort_keys=True,
        separators=(",", ":"),
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-bind-authority-operations-v01"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create")
    create.add_argument("operations", type=Path)
    create.add_argument("task_projection", type=Path)
    create.add_argument("destination", type=Path)
    create.add_argument("--operations-sha256", required=True)
    create.add_argument("--task-projection-sha256", required=True)
    create.add_argument("--binder", required=True, type=Path)
    verify = commands.add_parser("verify")
    verify.add_argument("directory", type=Path)
    verify.add_argument("--binder", required=True, type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.command == "create":
            created = materialize_authority_operation_binding_package(
                operation_stream=arguments.operations,
                task_projection=arguments.task_projection,
                expected_operation_stream_sha256=arguments.operations_sha256,
                expected_task_projection_sha256=(
                    arguments.task_projection_sha256
                ),
                binder_path=arguments.binder,
                destination=arguments.destination,
            )
            result = verify_authority_operation_binding_package(
                directory=arguments.destination,
                binder_path=arguments.binder,
            )
            if created.bindings != result.bindings or created.support != result.support:
                raise AuthorityOperationBindingPackageError(
                    "created and replayed binding packages disagree"
                )
        else:
            result = verify_authority_operation_binding_package(
                directory=arguments.directory,
                binder_path=arguments.binder,
            )
    except (FileExistsError, OSError, TypeError, ValueError) as exc:
        print(f"ambit-bind-authority-operations-v01: {exc}", file=sys.stderr)
        return 65
    print(_summary(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
