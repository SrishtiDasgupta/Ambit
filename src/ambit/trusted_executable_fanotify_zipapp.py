"""Reproducible standalone Linux executable-handoff producer builder."""

from __future__ import annotations

import argparse
from pathlib import Path

from .production_seven_channel_zipapp import (
    ProductionSevenChannelZipappBuildError,
    build_ambit_python_zipapp_v01,
)


_MAIN = (
    b"from src.ambit.trusted_executable_fanotify_linux_cli import main\n"
    b"raise SystemExit(main())\n"
)


def build_trusted_executable_fanotify_zipapp_v01(
    repository_root: Path,
    output: Path,
) -> str:
    """Build the fixed exact-executable permission producer executable."""

    return build_ambit_python_zipapp_v01(
        repository_root,
        output,
        main_source=_MAIN,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m src.ambit.trusted_executable_fanotify_zipapp"
    )
    parser.add_argument("--repository-root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    arguments = parser.parse_args(argv)
    try:
        digest = build_trusted_executable_fanotify_zipapp_v01(
            arguments.repository_root.resolve(),
            arguments.output.resolve(),
        )
    except (OSError, ProductionSevenChannelZipappBuildError) as exc:
        parser.exit(1, f"ambit-trusted-executable-fanotify-build-v01: {exc}\n")
    print(f"artifact={arguments.output.resolve()}")
    print(f"sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
