"""Create or independently replay evidence custody for every registered step."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections.abc import Mapping
from pathlib import Path

from .native_registered_step_import_adapter import RegisteredNativeStepImportAdapter
from .production_native_run_evidence import _file, create_native_run_evidence, verify_native_run_evidence
from .production_native_run_registry import ProductionNativeRunRegistry, ProductionNativeRunRegistryError


def require_pinned_runtime(
    archive: Path, expected_sha256: str, *, modules: Mapping[str, object] | None = None,
) -> str:
    """Bind the complete AMBIT dependency implementation to one trusted archive."""
    if (not archive.is_absolute() or ".." in archive.parts or archive.is_symlink()
            or re.fullmatch(r"[0-9a-f]{64}", expected_sha256) is None
            or _file(archive) != expected_sha256):
        raise ValueError("runtime digest or archive boundary disagrees")
    loaded = sys.modules if modules is None else modules
    prefix = str(archive) + "/"
    seen = False
    for name, module in tuple(loaded.items()):
        if name != "src.ambit" and not name.startswith("src.ambit."):
            continue
        seen = True
        specification = getattr(module, "__spec__", None)
        origin = getattr(specification, "origin", None)
        locations = ([origin] if origin is not None else
                     list(getattr(specification, "submodule_search_locations", None) or []))
        if not locations or any(not str(location).startswith(prefix) for location in locations):
            raise ValueError(f"AMBIT dependency loaded outside the pinned runtime: {name}")
    if not seen:
        raise ValueError("no AMBIT dependency implementation is loaded")
    return expected_sha256


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("create", "verify"):
        command = commands.add_parser(name)
        command.add_argument("destination", type=Path)
        command.add_argument("--registry-root", type=Path, required=True)
        command.add_argument("--source-root", type=Path, required=True)
        command.add_argument("--compatibility-manifest", type=Path, required=True)
        command.add_argument("--compatibility-sha256", required=True)
        command.add_argument("--task-authority-contract", type=Path, required=True)
        command.add_argument("--task-authority-contract-sha256", required=True)
        command.add_argument("--runtime", type=Path, required=True)
        command.add_argument("--runtime-sha256", required=True)
        command.add_argument("--workers", type=int, default=2)
        if name == "create":
            command.add_argument("--run-id", required=True)
    args = parser.parse_args(argv)
    try:
        runtime_sha256 = require_pinned_runtime(args.runtime, args.runtime_sha256)
        registry = ProductionNativeRunRegistry(root=args.registry_root, trusted_uid=os.geteuid(), read_only=True)
        adapter = RegisteredNativeStepImportAdapter(
            source_root=args.source_root, compatibility_manifest=args.compatibility_manifest,
            compatibility_sha256=args.compatibility_sha256,
            task_authority_contract=args.task_authority_contract,
            task_authority_contract_sha256=args.task_authority_contract_sha256,
            trusted_uid=os.geteuid(),
        )
        if args.command == "create":
            result = create_native_run_evidence(registry=registry, run_id=args.run_id,
                                                destination=args.destination, adapter=adapter,
                                                runtime_sha256=runtime_sha256,
                                                max_workers=args.workers)
        else:
            result = verify_native_run_evidence(registry=registry, destination=args.destination,
                                                adapter=adapter, runtime_sha256=runtime_sha256,
                                                max_workers=args.workers)
        require_pinned_runtime(args.runtime, args.runtime_sha256)
    except (OSError, ValueError, ProductionNativeRunRegistryError) as exc:
        print(f"ambit-native-run-evidence: {exc}", file=sys.stderr)
        return 65
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
