"""Ordinary-user holder for one production Slurm step."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from .production_slurm_step_bridge import (
    ProductionSlurmStepBridgeError,
    observe_current_production_slurm_step_holder,
    publish_production_slurm_step_holder,
    wait_for_production_slurm_step_release,
)


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(prog="ambit-production-slurm-step-holder-v01")
    result.add_argument("run_id")
    result.add_argument("ready_path", type=Path)
    result.add_argument("release_path", type=Path)
    return result


def main(argv: list[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    try:
        ready = observe_current_production_slurm_step_holder(
            arguments.run_id,
            environment=os.environ,
        )
        publish_production_slurm_step_holder(arguments.ready_path, ready)
        wait_for_production_slurm_step_release(
            arguments.release_path,
            expected_run_id=ready.run_id,
            expected_uid=ready.uid,
            expected_gid=ready.gid,
        )
    except (OSError, ValueError, ProductionSlurmStepBridgeError) as exc:
        print(f"ambit-production-slurm-step-holder-v01: {exc}", file=sys.stderr)
        return 65
    print(f"allocation-holder-release=pass run_id={ready.run_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
