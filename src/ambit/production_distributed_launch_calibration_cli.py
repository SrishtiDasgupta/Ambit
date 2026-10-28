"""CLI for replayable distributed launch timeout calibration."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .production_distributed_launch_calibration import (
    ProductionDistributedLaunchCalibrationSample,
    materialize_production_distributed_launch_calibration,
    verify_production_distributed_launch_calibration,
)


def _absolute(value: str) -> Path:
    result = Path(value)
    if not result.is_absolute() or result == Path("/") or ".." in result.parts:
        raise argparse.ArgumentTypeError("path must be absolute and narrow")
    return result


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(
        prog="ambit-calibrate-distributed-launch-v01"
    )
    actions = result.add_subparsers(dest="action", required=True)
    create = actions.add_parser("create")
    create.add_argument("calibration_id")
    create.add_argument("destination", type=_absolute)
    create.add_argument("--trusted-uid", required=True, type=int)
    create.add_argument("--implementation-sha256", required=True)
    create.add_argument(
        "--expected-topology", required=True, action="append", type=int
    )
    create.add_argument("--minimum-repetitions", required=True, type=int)
    create.add_argument(
        "--sample", required=True, action="append", nargs=5,
        metavar=("NODES", "PHASE", "REPETITION", "PATH", "SHA256"),
    )
    verify = actions.add_parser("verify")
    verify.add_argument("destination", type=_absolute)
    verify.add_argument("--trusted-uid", required=True, type=int)
    return result


def main(argv: list[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    try:
        if arguments.action == "create":
            samples = tuple(
                ProductionDistributedLaunchCalibrationSample(
                    topology_nodes=int(nodes), phase=phase,
                    repetition=int(repetition), path=_absolute(path),
                    sha256=sha256,
                )
                for nodes, phase, repetition, path, sha256
                in arguments.sample
            )
            document, manifest_sha256 = (
                materialize_production_distributed_launch_calibration(
                    calibration_id=arguments.calibration_id,
                    destination=arguments.destination,
                    expected_topologies=tuple(arguments.expected_topology),
                    minimum_repetitions=arguments.minimum_repetitions,
                    samples=samples, trusted_uid=arguments.trusted_uid,
                    implementation_sha256=arguments.implementation_sha256,
                )
            )
        else:
            document, manifest_sha256 = (
                verify_production_distributed_launch_calibration(
                    arguments.destination, trusted_uid=arguments.trusted_uid
                )
            )
        report = {
            "calibration_id": document["calibration_id"],
            "manifest_sha256": manifest_sha256,
            "qualified": document["qualified"],
            "recommendations": document["recommendations"],
            "status": document["status"],
            "verification": "pass",
        }
    except (OSError, TypeError, ValueError, RuntimeError) as exc:
        print(f"ambit-calibrate-distributed-launch-v01: {exc}", file=sys.stderr)
        return 65
    print(json.dumps(report, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
