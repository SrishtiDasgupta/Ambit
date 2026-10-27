"""CLI for root-controlled distributed Slurm launch coordination."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .production_distributed_launch_daemon_linux import (
    ProductionDistributedLaunchDaemonLinuxError,
    run_production_distributed_launch_coordinator_daemon,
    run_production_distributed_launch_node_daemon,
)


def _absolute_path(value: str) -> Path:
    result = Path(value)
    if not result.is_absolute() or result == Path("/") or ".." in result.parts:
        raise argparse.ArgumentTypeError("path must be canonical and absolute")
    return result


def _node_certificate(value: str) -> tuple[str, Path, str]:
    try:
        node, material = value.split("=", 1)
        raw_path, digest = material.rsplit(":", 1)
        path = _absolute_path(raw_path)
    except (ValueError, argparse.ArgumentTypeError) as exc:
        raise argparse.ArgumentTypeError(
            "node certificate must use NODE=/absolute/path:SHA256"
        ) from exc
    if (
        not node
        or "/" in node
        or any(character.isspace() for character in node)
        or len(digest) != 64
        or any(character not in "0123456789abcdef" for character in digest)
    ):
        raise argparse.ArgumentTypeError("node certificate name is invalid")
    return node, path, digest


def _shared(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--coordination-root", required=True, type=_absolute_path)
    parser.add_argument("--job-id", required=True, type=int)
    parser.add_argument("--step-number", required=True, type=int)
    parser.add_argument("--certificate", required=True, type=_absolute_path)
    parser.add_argument("--certificate-sha256", required=True)
    parser.add_argument("--private-key", required=True, type=_absolute_path)
    parser.add_argument("--private-key-sha256", required=True)
    parser.add_argument(
        "--certificate-authority", required=True, type=_absolute_path
    )
    parser.add_argument("--certificate-authority-sha256", required=True)
    parser.add_argument(
        "--transport-implementation", required=True, type=_absolute_path
    )
    parser.add_argument("--transport-implementation-sha256", required=True)
    parser.add_argument("--timeout-seconds", required=True, type=float)


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(
        prog="ambit-distributed-launch-daemon-v01"
    )
    actions = result.add_subparsers(dest="action", required=True)
    coordinator = actions.add_parser("coordinator")
    _shared(coordinator)
    coordinator.add_argument("--bind-address", required=True)
    coordinator.add_argument("--port", required=True, type=int)
    coordinator.add_argument(
        "--node-certificate",
        required=True,
        action="append",
        type=_node_certificate,
    )
    node = actions.add_parser("node")
    _shared(node)
    node.add_argument("--local-task-id", required=True, type=int)
    node.add_argument("--node-name", required=True)
    node.add_argument("--coordinator-address", required=True)
    node.add_argument("--coordinator-port", required=True, type=int)
    node.add_argument("--coordinator-server-hostname", required=True)
    node.add_argument(
        "--coordinator-certificate", required=True, type=_absolute_path
    )
    node.add_argument("--coordinator-certificate-sha256", required=True)
    return result


def main(argv: list[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    try:
        shared = {
            "coordination_root": arguments.coordination_root,
            "job_id": arguments.job_id,
            "step_number": arguments.step_number,
            "certificate": arguments.certificate,
            "certificate_sha256": arguments.certificate_sha256,
            "private_key": arguments.private_key,
            "private_key_sha256": arguments.private_key_sha256,
            "certificate_authority": arguments.certificate_authority,
            "certificate_authority_sha256": (
                arguments.certificate_authority_sha256
            ),
            "transport_implementation": arguments.transport_implementation,
            "transport_implementation_sha256": (
                arguments.transport_implementation_sha256
            ),
            "timeout_seconds": arguments.timeout_seconds,
        }
        if arguments.action == "coordinator":
            result = run_production_distributed_launch_coordinator_daemon(
                **shared,
                bind_address=arguments.bind_address,
                port=arguments.port,
                node_certificates=tuple(arguments.node_certificate),
            )
            report = {
                "disposition": "allocation-launch-authorized",
                "delivered_nodes": list(result.delivered_nodes),
                "job_id": arguments.job_id,
                "network_registration_set_sha256": (
                    result.authorization.network_admission.registration_set_sha256
                ),
                "step_id": f"{arguments.job_id}.{arguments.step_number}",
                "verification": "pass",
            }
        else:
            authorization = run_production_distributed_launch_node_daemon(
                **shared,
                local_task_id=arguments.local_task_id,
                node_name=arguments.node_name,
                coordinator_address=arguments.coordinator_address,
                coordinator_port=arguments.coordinator_port,
                coordinator_server_hostname=(
                    arguments.coordinator_server_hostname
                ),
                coordinator_certificate=arguments.coordinator_certificate,
                coordinator_certificate_sha256=(
                    arguments.coordinator_certificate_sha256
                ),
            )
            report = {
                "disposition": "node-launch-authorized",
                "job_id": authorization.job_id,
                "local_task_id": authorization.local_task_id,
                "node_name": authorization.node_name,
                "step_id": authorization.step_id,
                "task_pid": authorization.task_pid,
                "verification": "pass",
            }
    except (OSError, TypeError, ValueError, RuntimeError) as exc:
        print(f"ambit-distributed-launch-daemon-v01: {exc}", file=sys.stderr)
        return 65
    print(json.dumps(report, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
