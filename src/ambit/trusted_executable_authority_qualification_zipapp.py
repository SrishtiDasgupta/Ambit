"""Reproducibly package the executable-authority platform qualifier."""

from __future__ import annotations

import argparse
from pathlib import Path

from .production_seven_channel_zipapp import (
    ProductionSevenChannelZipappBuildError,
    build_ambit_python_zipapp_v01,
)


_MAIN = (
    b"from src.ambit.trusted_executable_authority_qualification_linux "
    b"import main\nraise SystemExit(main())\n"
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m src.ambit.trusted_executable_authority_qualification_zipapp"
    )
    parser.add_argument("--repository-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    arguments = parser.parse_args(argv)
    try:
        digest = build_ambit_python_zipapp_v01(
            arguments.repository_root.resolve(),
            arguments.output.resolve(),
            main_source=_MAIN,
        )
    except (OSError, ProductionSevenChannelZipappBuildError) as exc:
        parser.exit(1, f"ambit-trusted-executable-authority-qualification-build-v01: {exc}\n")
    print(f"artifact={arguments.output.resolve()}")
    print(f"sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
