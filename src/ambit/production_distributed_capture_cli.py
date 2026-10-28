"""CLI for allocation-wide distributed readiness and launch authorization."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import sys
from datetime import datetime
from pathlib import Path

from .production_distributed_capture import (
    assess_production_distributed_readiness,
    authorize_production_distributed_launch,
)
from .schemas.production_distributed_capture import (
    ProductionChannelCaptureScope,
    ProductionDistributedCapturePlan,
    ProductionDistributedChannelScope,
    ProductionNodeCaptureFailure,
    ProductionNodeCaptureReady,
)
from .schemas.sensor_bundle import SensorChannel
from .storage.json_production_distributed_capture import (
    decode_production_distributed_capture_plan,
    decode_production_distributed_capture_record,
    encode_production_distributed_capture_plan,
    write_production_distributed_capture_plan,
    write_production_distributed_capture_record,
)


def _channel_scope(value: str) -> ProductionDistributedChannelScope:
    try:
        channel_text, scope_text = value.split("=", 1)
        return ProductionDistributedChannelScope(
            channel=SensorChannel(channel_text),
            scope=ProductionChannelCaptureScope(scope_text),
        )
    except (ValueError, TypeError) as exc:
        raise argparse.ArgumentTypeError(
            "channel scope must use CHANNEL=SCOPE"
        ) from exc


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-coordinate-distributed-capture-v01")
    actions = parser.add_subparsers(dest="action", required=True)
    plan = actions.add_parser("plan")
    plan.add_argument("destination", type=Path)
    plan.add_argument("--run-id", required=True)
    plan.add_argument("--nonce", required=True)
    plan.add_argument("--cluster-name", required=True)
    plan.add_argument("--job-id", required=True, type=int)
    plan.add_argument("--expected-node", required=True, action="append")
    plan.add_argument("--release-sha256", required=True)
    plan.add_argument("--compatibility-manifest-sha256", required=True)
    plan.add_argument("--sensor-bundle-plan-sha256", required=True)
    plan.add_argument(
        "--channel-scope", required=True, action="append", type=_channel_scope
    )
    plan.add_argument("--created-at-utc", required=True)
    assess = actions.add_parser("assess")
    assess.add_argument("plan", type=Path)
    assess.add_argument("destination", type=Path)
    assess.add_argument("--plan-sha256", required=True)
    assess.add_argument("--registration", action="append", default=[], type=Path)
    assess.add_argument("--failure", action="append", default=[], type=Path)
    assess.add_argument("--authorization", required=True, type=Path)
    assess.add_argument("--assessed-at-utc", required=True)
    return parser


def _bytes(path: Path) -> bytes:
    descriptor = os.open(
        path,
        os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0),
    )
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= 64 * 1024 * 1024:
            raise OSError("unsafe")
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    identity = lambda item: (
        item.st_dev, item.st_ino, item.st_size, item.st_mtime_ns, item.st_ctime_ns
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise OSError("changed")
    return payload


def _time(value: str) -> datetime:
    if not value.endswith("Z"):
        raise ValueError("assessed time must use UTC")
    result = datetime.fromisoformat(value[:-1] + "+00:00")
    return result


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        if arguments.action == "plan":
            plan = ProductionDistributedCapturePlan(
                run_id=arguments.run_id,
                nonce=arguments.nonce,
                cluster_name=arguments.cluster_name,
                job_id=arguments.job_id,
                expected_nodes=tuple(arguments.expected_node),
                release_sha256=arguments.release_sha256,
                compatibility_manifest_sha256=(
                    arguments.compatibility_manifest_sha256
                ),
                sensor_bundle_plan_sha256=(
                    arguments.sensor_bundle_plan_sha256
                ),
                channel_scopes=tuple(arguments.channel_scope),
                created_at_utc=_time(arguments.created_at_utc),
            )
            write_production_distributed_capture_plan(
                arguments.destination, plan
            )
            plan_sha256 = hashlib.sha256(
                encode_production_distributed_capture_plan(plan)
            ).hexdigest()
            print(
                json.dumps(
                    {
                        "destination": str(arguments.destination),
                        "expected_nodes": list(plan.expected_nodes),
                        "job_id": plan.job_id,
                        "plan_sha256": plan_sha256,
                        "run_id": plan.run_id,
                        "verification": "pass",
                    },
                    separators=(",", ":"),
                    sort_keys=True,
                )
            )
            return 0
        plan_payload = _bytes(arguments.plan)
        if hashlib.sha256(plan_payload).hexdigest() != arguments.plan_sha256:
            raise ValueError("distributed capture plan digest disagrees")
        plan = decode_production_distributed_capture_plan(plan_payload)
        registrations = tuple(
            decode_production_distributed_capture_record(_bytes(path))
            for path in arguments.registration
        )
        failures = tuple(
            decode_production_distributed_capture_record(_bytes(path))
            for path in arguments.failure
        )
        if not all(isinstance(item, ProductionNodeCaptureReady) for item in registrations):
            raise ValueError("registration input has the wrong record type")
        if not all(isinstance(item, ProductionNodeCaptureFailure) for item in failures):
            raise ValueError("failure input has the wrong record type")
        assessment = assess_production_distributed_readiness(
            plan=plan,
            plan_sha256=arguments.plan_sha256,
            registrations=registrations,
            failures=failures,
            assessed_at_utc=_time(arguments.assessed_at_utc),
        )
        write_production_distributed_capture_record(arguments.destination, assessment)
        if assessment.authorized:
            authorization = authorize_production_distributed_launch(plan, assessment)
            write_production_distributed_capture_record(
                arguments.authorization, authorization
            )
    except (FileExistsError, OSError, TypeError, ValueError) as exc:
        print(f"ambit-coordinate-distributed-capture-v01: {exc}", file=sys.stderr)
        return 65
    print(
        json.dumps(
            {
                "authorized": assessment.authorized,
                "failed_nodes": list(assessment.failed_nodes),
                "missing_nodes": list(assessment.missing_nodes),
                "ready_nodes": list(assessment.ready_nodes),
                "run_id": assessment.run_id,
                "verification": "pass",
            },
            separators=(",", ":"),
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
