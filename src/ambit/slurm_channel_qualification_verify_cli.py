"""Independent replay command for a sealed Slurm qualification package."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .slurm_channel_qualification_linux import (
    SlurmQualificationLinuxError,
    verify_slurm_channel_qualification_package,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="ambit-verify-slurm-channel-qualification-v01"
    )
    parser.add_argument("package", type=Path)
    arguments = parser.parse_args(argv)
    try:
        result = verify_slurm_channel_qualification_package(arguments.package)
    except (OSError, ValueError, SlurmQualificationLinuxError) as exc:
        print(
            f"ambit-verify-slurm-channel-qualification-v01: {exc}",
            file=sys.stderr,
        )
        return 65
    print(
        json.dumps(
            {
                "output": str(result.destination),
                "job_id": result.job_id,
                "step_component": result.step_component,
                "terminal_state": result.terminal_state,
                "exit_code": result.exit_code,
                "manifest_sha256": result.manifest_sha256,
                "verification": "pass",
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
