"""CLI for replayable production filesystem/network operation packages."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .production_resource_operation_package import (
    ProductionResourceChannel,
    ProductionResourceOperationPackageError,
    materialize_production_resource_operation_package,
    verify_production_resource_operation_package,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-production-resource-operation-v01")
    subparsers = parser.add_subparsers(dest="command", required=True)
    create = subparsers.add_parser("create")
    create.add_argument("channel", choices=[item.value for item in ProductionResourceChannel])
    create.add_argument("run_id")
    create.add_argument("destination", type=Path)
    create.add_argument("--channel-stream", required=True, type=Path)
    create.add_argument("--channel-manifest", required=True, type=Path)
    create.add_argument("--channel-manifest-sha256", required=True)
    create.add_argument("--process-stream", required=True, type=Path)
    create.add_argument("--process-manifest", required=True, type=Path)
    create.add_argument("--process-manifest-sha256", required=True)
    create.add_argument("--task-projection", required=True, type=Path)
    create.add_argument("--runtime-identity-manifest", required=True, type=Path)
    create.add_argument("--runtime-identity-manifest-sha256", required=True)
    create.add_argument("--normalizer", required=True, type=Path)
    create.add_argument("--binder", required=True, type=Path)
    verify = subparsers.add_parser("verify")
    verify.add_argument("directory", type=Path)
    verify.add_argument("--normalizer", required=True, type=Path)
    verify.add_argument("--binder", required=True, type=Path)
    return parser


def _report(result) -> str:
    return json.dumps(
        {
            "binding_count": result.binding_count,
            "channel": result.channel.value,
            "confirmed_process_count": result.confirmed_process_count,
            "manifest_sha256": result.manifest_sha256,
            "operation_count": result.operation_count,
            "output": str(result.directory),
            "run_id": result.run_id,
            "unresolved_process_count": result.unresolved_process_count,
            "verification": "pass",
        },
        sort_keys=True,
        separators=(",", ":"),
    )


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.command == "create":
            result = materialize_production_resource_operation_package(
                channel=ProductionResourceChannel(arguments.channel),
                run_id=arguments.run_id,
                channel_stream_path=arguments.channel_stream,
                channel_manifest_path=arguments.channel_manifest,
                process_stream_path=arguments.process_stream,
                process_manifest_path=arguments.process_manifest,
                process_projection_path=arguments.task_projection,
                runtime_identity_manifest_path=arguments.runtime_identity_manifest,
                expected_channel_manifest_sha256=arguments.channel_manifest_sha256,
                expected_process_manifest_sha256=arguments.process_manifest_sha256,
                expected_runtime_identity_manifest_sha256=(
                    arguments.runtime_identity_manifest_sha256
                ),
                normalizer_path=arguments.normalizer,
                binder_path=arguments.binder,
                destination=arguments.destination,
            )
        else:
            result = verify_production_resource_operation_package(
                arguments.directory,
                normalizer_path=arguments.normalizer,
                binder_path=arguments.binder,
            )
    except (
        FileExistsError,
        OSError,
        TypeError,
        ValueError,
        ProductionResourceOperationPackageError,
    ) as exc:
        print(f"ambit-production-resource-operation-v01: {exc}", file=sys.stderr)
        return 65
    print(_report(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
