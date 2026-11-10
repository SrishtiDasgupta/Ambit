"""Read-only accounting of selected steps against a trusted native registry."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .production_native_run_registry import (
    ProductionNativeRunRegistry,
    ProductionNativeRunRegistryError,
    assess_production_native_step_selection,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry-root", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--selected-step", action="append", default=[], metavar="ATTEMPT:STEP")
    args = parser.parse_args(argv)
    try:
        store = ProductionNativeRunRegistry(root=args.registry_root, trusted_uid=os.geteuid(), read_only=True)
        plan = store.load(args.run_id)
        registered = store.load_bindings(args.run_id)
        indexed = {(item.attempt_ordinal, item.step_number): item for item in registered}
        selected = []
        for selector in args.selected_step:
            fields = selector.split(":")
            if len(fields) != 2 or any(not field.isdecimal() for field in fields):
                raise ProductionNativeRunRegistryError("step selector must be ATTEMPT:STEP")
            key = (int(fields[0]), int(fields[1]))
            if key not in indexed:
                raise ProductionNativeRunRegistryError("selected step is not registered")
            selected.append(indexed[key])
        report = assess_production_native_step_selection(
            plan=plan, registered=registered, selected=tuple(selected),
        )
    except (OSError, ValueError, ProductionNativeRunRegistryError) as exc:
        print(f"ambit-native-step-coverage: {exc}", file=sys.stderr)
        return 65
    print(json.dumps(report, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
