"""Reuse the complete source-bound archive builder for the notice service."""
from __future__ import annotations

import argparse
from pathlib import Path

from .production_seven_channel_zipapp import build_ambit_python_zipapp_v01


def build_slurm_observer_zipapp(repository_root: Path, output: Path) -> str:
    return build_ambit_python_zipapp_v01(repository_root, output,
        main_source=b'from src.ambit.slurm_observer_service import main\nraise SystemExit(main())\n')


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog='ambit-slurm-observer-build-v01')
    parser.add_argument('--repository-root', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    arguments = parser.parse_args(argv)
    digest = build_slurm_observer_zipapp(arguments.repository_root.absolute(), arguments.output.absolute())
    print('artifact=' + str(arguments.output.absolute()))
    print('sha256=' + digest)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
