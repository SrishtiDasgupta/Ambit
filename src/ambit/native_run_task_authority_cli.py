"""Classify all registered native steps under the frozen contract and replayed state."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

from .native_run_task_authority import RegisteredNativeRunAuthoritySourceAdapter
from .production_native_run_evidence_cli import require_pinned_runtime
from .production_native_run_registry import ProductionNativeRunRegistryError
from .task_authority_stream_package import (
    DynamicBindingsPackageSource, WorkflowStatePackageSource, materialize_task_authority_stream_package, verify_task_authority_stream_package,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("create", "verify"):
        command = commands.add_parser(name)
        command.add_argument("destination", type=Path)
        for field in ("registry-root", "source-run", "derived-run", "shared-assembly", "projector", "assembler", "reconstructor", "runtime"):
            command.add_argument("--" + field, type=Path, required=True)
        for field in ("source-manifest-sha256", "derived-manifest-sha256", "shared-manifest-sha256", "runtime-sha256"):
            command.add_argument("--" + field, required=True)
        command.add_argument("--workers", type=int, default=2)
        command.add_argument("--scratch-root", type=Path)
        if name == "create":
            command.add_argument("--run-id", required=True)
            command.add_argument("--contract", type=Path, required=True)
            command.add_argument("--contract-sha256", required=True)
            command.add_argument("--bindings-package", type=Path, required=True)
            command.add_argument("--bindings-manifest-sha256", required=True)
            command.add_argument("--workflow-state", nargs=2, action="append", required=True, metavar=("DIRECTORY", "MANIFEST_SHA256"))
        else:
            command.add_argument("--manifest-sha256", required=True)
    args = parser.parse_args(argv)
    try:
        require_pinned_runtime(args.runtime, args.runtime_sha256)
        adapter = RegisteredNativeRunAuthoritySourceAdapter(registry_root=args.registry_root,
            source_run=args.source_run, source_manifest_sha256=args.source_manifest_sha256,
            derived_run=args.derived_run, derived_manifest_sha256=args.derived_manifest_sha256,
            shared_assembly=args.shared_assembly, shared_manifest_sha256=args.shared_manifest_sha256,
            projector=args.projector, assembler=args.assembler, runtime_sha256=args.runtime_sha256, max_workers=args.workers)
        if args.command == "create":
            result = materialize_task_authority_stream_package(adapter=adapter, run_id=args.run_id,
                contract_path=args.contract, expected_contract_sha256=args.contract_sha256,
                bindings_source=DynamicBindingsPackageSource(args.bindings_package, args.bindings_manifest_sha256),
                workflow_sources=tuple(WorkflowStatePackageSource(Path(path), digest) for path, digest in args.workflow_state),
                reconstructor_path=args.reconstructor, runtime_sha256=args.runtime_sha256,
                destination=args.destination, scratch_root=args.scratch_root)
        else:
            result = verify_task_authority_stream_package(directory=args.destination, expected_manifest_sha256=args.manifest_sha256,
                adapter=adapter, reconstructor_path=args.reconstructor, runtime_sha256=args.runtime_sha256,
                scratch_root=args.scratch_root)
        require_pinned_runtime(args.runtime, args.runtime_sha256)
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error, ProductionNativeRunRegistryError) as exc:
        print(f"ambit-native-run-task-authority: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 65
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
