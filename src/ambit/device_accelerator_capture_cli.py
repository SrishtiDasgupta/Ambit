"""CLI for trusted accelerator applicability capture and independent replay."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .device_accelerator_applicability import DeviceAcceleratorApplicabilityError
from .device_accelerator_capture_run import (
    DeviceAcceleratorCaptureRunError,
    materialize_device_accelerator_capture,
    verify_device_accelerator_capture,
)
from .device_accelerator_linux import DeviceAcceleratorLinuxError


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-device-accelerator-v01")
    subparsers = parser.add_subparsers(dest="command", required=True)
    capture = subparsers.add_parser("capture")
    capture.add_argument("destination", type=Path)
    capture.add_argument("--run-id", required=True)
    capture.add_argument("--cluster-name", required=True)
    capture.add_argument("--node-name", required=True)
    capture.add_argument("--job-id", type=int, required=True)
    capture.add_argument("--scontrol", type=Path, required=True)
    capture.add_argument("--scontrol-sha256", required=True)
    capture.add_argument("--timeout-seconds", type=int, default=10)
    verify = subparsers.add_parser("verify")
    verify.add_argument("capture_root", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.command == "capture":
            result = materialize_device_accelerator_capture(
                run_id=arguments.run_id,
                cluster_name=arguments.cluster_name,
                node_name=arguments.node_name,
                job_id=arguments.job_id,
                destination=arguments.destination,
                scontrol_path=arguments.scontrol,
                scontrol_sha256=arguments.scontrol_sha256,
                timeout_seconds=arguments.timeout_seconds,
            )
        else:
            result = verify_device_accelerator_capture(arguments.capture_root)
    except (
        DeviceAcceleratorApplicabilityError,
        DeviceAcceleratorCaptureRunError,
        DeviceAcceleratorLinuxError,
        FileExistsError,
        OSError,
        ValueError,
    ) as exc:
        print(f"ambit-device-accelerator-v01: {exc}", file=sys.stderr)
        return 65
    print(
        json.dumps(
            {
                "output": str(result.directory),
                "run_id": result.snapshot.run_id,
                "job_id": result.snapshot.job_id,
                "node_name": result.snapshot.node_name,
                "applicability": result.snapshot.applicability.value,
                "allocated_gpu_facts": len(
                    result.snapshot.scheduler_gpu_allocations
                ),
                "visible_devices": len(result.snapshot.visible_devices),
                "disposition": result.outcome.disposition.value,
                "verification": "pass",
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
