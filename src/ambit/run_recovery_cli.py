"""Read-only operator command for AMBIT run recovery classification."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .run_recovery import inspect_run_recovery
from .schemas.run_recovery import RecoveryPhase


def _absolute(value: str) -> Path:
    path = Path(value)
    if not path.is_absolute():
        raise argparse.ArgumentTypeError("run root must be absolute")
    return path


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(
        prog="ambit-inspect-run-v01",
        description=(
            "inspect immutable run milestones and report the only safe next action"
        ),
    )
    result.add_argument("run_root", type=_absolute)
    return result


def main(argv: list[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    try:
        result = inspect_run_recovery(arguments.run_root)
    except (OSError, TypeError, ValueError) as exc:
        print(f"ambit-inspect-run-v01: {exc}", file=sys.stderr)
        return 64
    print(
        json.dumps(
            {
                "schema_version": result.schema_version,
                "run_id": result.run_id,
                "phase": result.phase.value,
                "next_action": result.next_action.value,
                "present_milestones": list(result.present_milestones),
                "partial_paths": list(result.partial_paths),
                "issue_codes": list(result.issue_codes),
            },
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return 2 if result.phase in {
        RecoveryPhase.INTERRUPTED,
        RecoveryPhase.INCONSISTENT,
        RecoveryPhase.REJECTED,
    } else 0


if __name__ == "__main__":
    raise SystemExit(main())
