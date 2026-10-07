"""Command-line entry point for sealed pilot process-scope normalization."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Sequence

from .pilot_process_scope_loader import load_and_normalize_pilot_process_scope


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(
        prog="ambit-pilot-process-scope-v01",
        description="verify one sealed pilot evidence tree and normalize every process event",
    )
    value.add_argument("evidence_root", type=Path)
    value.add_argument("output", type=Path)
    return value


def main(argv: Sequence[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    result = load_and_normalize_pilot_process_scope(
        arguments.evidence_root, arguments.output
    )
    print(f"output={arguments.output}")
    print(f"events={result.event_count}")
    for item in result.role_counts:
        print(f"{item.scope_role.value}={item.event_count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
