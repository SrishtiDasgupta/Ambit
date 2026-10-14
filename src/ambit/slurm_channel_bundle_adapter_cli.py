"""Verify one admitted Slurm channel package."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .slurm_channel_bundle_adapter import (
    SlurmChannelBundleAdapterError,
    load_qualified_slurm_channel,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ambit-verify-slurm-channel-v01")
    parser.add_argument("binding_root", type=Path)
    arguments = parser.parse_args(argv)
    try:
        result = load_qualified_slurm_channel(binding_root=arguments.binding_root)
    except SlurmChannelBundleAdapterError as exc:
        print(f"ambit-verify-slurm-channel-v01: {exc}", file=sys.stderr)
        return 65
    print(
        json.dumps(
            {
                "channel": result.plan.channel.value,
                "qualification_run_id": result.qualification_run_id,
                "verification": "pass",
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
