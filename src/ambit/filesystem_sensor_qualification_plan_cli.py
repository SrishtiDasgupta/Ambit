"""Create the immutable per-cell inputs for the frozen filesystem matrix."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from .schemas.filesystem_sensor_qualification import (
    build_filesystem_qualification_matrix,
)
from .storage.json_filesystem_sensor_qualification import (
    write_filesystem_qualification_cell,
)


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(prog="ambit-filesystem-qualification-plan-v01")
    value.add_argument("destination", type=Path)
    return value


def main(argv: list[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    destination = arguments.destination
    if not destination.is_absolute():
        parser().error("destination must be absolute")
    if destination.exists() or destination.is_symlink():
        parser().error("destination already exists")
    if not destination.parent.is_dir() or destination.parent.is_symlink():
        parser().error("destination parent must be a real directory")
    destination.mkdir(mode=0o700)
    try:
        matrix = build_filesystem_qualification_matrix()
        for cell in matrix:
            write_filesystem_qualification_cell(
                destination / f"{cell.cell_id}.json",
                cell,
            )
    except Exception:
        if not any(destination.iterdir()):
            destination.rmdir()
        raise
    os.chmod(destination, 0o700)
    print(f"matrix={destination} cells={len(matrix)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
