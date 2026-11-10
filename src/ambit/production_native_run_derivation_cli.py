"""Derive every registered native step from a pinned all-step custody package."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .native_registered_step_derivation_adapter import RegisteredNativeStepDerivationAdapter
from .production_native_run_evidence import create_native_run_evidence, verify_native_run_evidence
from .production_native_run_evidence_cli import require_pinned_runtime
from .production_native_run_registry import ProductionNativeRunRegistry, ProductionNativeRunRegistryError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("create", "verify"):
        command = commands.add_parser(name)
        command.add_argument("destination", type=Path)
        command.add_argument("--source-run", type=Path, required=True)
        command.add_argument("--source-manifest-sha256", required=True)
        command.add_argument("--registry-root", type=Path, required=True)
        command.add_argument("--runtime", type=Path, required=True)
        command.add_argument("--runtime-sha256", required=True)
        command.add_argument("--workers", type=int, default=2)
        if name == "create":
            command.add_argument("--run-id", required=True)
    args = parser.parse_args(argv)
    try:
        require_pinned_runtime(args.runtime, args.runtime_sha256)
        registry = ProductionNativeRunRegistry(root=args.registry_root, trusted_uid=os.geteuid(), read_only=True)
        adapter = RegisteredNativeStepDerivationAdapter(args.source_run, args.source_manifest_sha256,
                                                       args.runtime_sha256)
        common = dict(registry=registry, destination=args.destination, adapter=adapter,
                      runtime_sha256=args.runtime_sha256, max_workers=args.workers)
        result = (create_native_run_evidence(run_id=args.run_id, **common) if args.command == "create"
                  else verify_native_run_evidence(**common))
        require_pinned_runtime(args.runtime, args.runtime_sha256)
    except (OSError, ValueError, ProductionNativeRunRegistryError) as exc:
        print(f"ambit-native-run-derivation: {exc}", file=sys.stderr)
        return 65
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
