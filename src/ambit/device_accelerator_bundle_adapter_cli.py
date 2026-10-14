"""CLI for independent replay of a qualified device channel package."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .device_accelerator_bundle_adapter import (
    DeviceAcceleratorBundleAdapterError,
    load_qualified_device_accelerator_channel,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-load-device-accelerator-channel-v01"
    )
    parser.add_argument("binding_root", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        result = load_qualified_device_accelerator_channel(
            binding_root=arguments.binding_root
        )
    except (OSError, ValueError, DeviceAcceleratorBundleAdapterError) as exc:
        print(f"ambit-load-device-accelerator-channel-v01: {exc}", file=sys.stderr)
        return 65
    print(
        json.dumps(
            {
                "channel": result.plan.channel.value,
                "qualification_run_id": result.qualification_run_id,
                "qualification_profile": result.qualification_profile,
                "verification": "pass",
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
