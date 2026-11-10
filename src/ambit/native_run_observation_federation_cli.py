"""Merge every derived native step with one replayed shared run assembly."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .native_registered_step_derivation_adapter import RegisteredNativeStepDerivationAdapter
from .native_run_observation_federation import federate_native_run_observations, verify_native_run_observations
from .production_native_run_evidence_cli import require_pinned_runtime
from .production_native_run_registry import ProductionNativeRunRegistry, ProductionNativeRunRegistryError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("create", "verify"):
        command = commands.add_parser(name)
        command.add_argument("output", type=Path)
        for field in ("registry-root", "source-run", "derived-run", "shared-assembly", "projector", "assembler", "runtime"):
            command.add_argument("--" + field, type=Path, required=True)
        for field in ("source-manifest-sha256", "derived-manifest-sha256", "shared-manifest-sha256", "runtime-sha256", "run-id"):
            command.add_argument("--" + field, required=True)
        command.add_argument("--workers", type=int, default=2)
        if name == "verify":
            command.add_argument("--output-sha256", required=True)
    args = parser.parse_args(argv)
    try:
        require_pinned_runtime(args.runtime, args.runtime_sha256)
        registry = ProductionNativeRunRegistry(root=args.registry_root, trusted_uid=os.geteuid(), read_only=True)
        adapter = RegisteredNativeStepDerivationAdapter(args.source_run, args.source_manifest_sha256,
                                                       args.runtime_sha256)
        common = dict(
            registry=registry, derived_run=args.derived_run, derived_manifest_sha256=args.derived_manifest_sha256,
            source_adapter=adapter, shared_assembly=args.shared_assembly, shared_manifest_sha256=args.shared_manifest_sha256,
            projector=args.projector, assembler=args.assembler, run_id=args.run_id,
            runtime_sha256=args.runtime_sha256, output=args.output, max_workers=args.workers,
        )
        result = (federate_native_run_observations(**common) if args.command == "create"
                  else verify_native_run_observations(output_sha256=args.output_sha256, **common))
        require_pinned_runtime(args.runtime, args.runtime_sha256)
    except (OSError, ValueError, ProductionNativeRunRegistryError) as exc:
        print(f"ambit-native-run-observation-federation: {exc}", file=sys.stderr)
        return 65
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
