"""CLI for root-controlled distributed Slurm launch coordination."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime
from pathlib import Path

from .production_distributed_launch_daemon_linux import (
    ProductionDistributedLaunchDaemonLinuxError,
    run_production_distributed_launch_coordinator_daemon,
    run_production_distributed_launch_node_daemon,
)
from .production_distributed_node_supervisor_linux import (
    ProductionDistributedNodeActivationRequest,
    activate_production_distributed_node_supervisor,
    probe_production_distributed_node_supervisor,
    request_production_distributed_node_supervisor,
)
from .production_distributed_node_service_linux import (
    load_and_hash_production_distributed_node_service_configuration,
    load_production_distributed_node_service_configuration,
    materialize_production_distributed_node_service_configuration,
    run_production_distributed_node_service,
)
from .production_distributed_node_service_systemd_linux import (
    finalize_production_distributed_node_systemd_service,
    start_production_distributed_node_systemd_service,
)
from .production_distributed_slurm_hook_helper import (
    prepare_production_slurm_hook_spool,
    production_slurm_hook_spool,
)
from .schemas.production_distributed_capture import (
    ProductionChannelCaptureScope,
    ProductionDistributedCapturePlan,
    ProductionDistributedChannelScope,
)
from .production_event_stream_activation_linux import (
    ProductionEventStreamImplementationPaths,
)
from .production_event_stream_runtime_linux import (
    ProductionEventStreamRuntimeConfiguration,
)
from .schemas.production_distributed_launch_configuration import (
    ProductionDistributedLaunchNodeConfiguration,
)
from .schemas.production_distributed_node_service import (
    ProductionDistributedNodeServiceConfiguration,
)
from .schemas.sensor_bundle import SensorChannel
from .storage.json_production_distributed_launch_configuration import (
    encode_production_distributed_launch_node_configuration,
    write_production_distributed_launch_node_configuration,
)
from .storage.json_production_distributed_capture import (
    encode_production_distributed_capture_plan,
    write_production_distributed_capture_plan,
)
from .storage.json_production_distributed_launch_timing import (
    load_production_distributed_launch_timing,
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


def _channel_precondition(value: str) -> tuple[SensorChannel, Path]:
    try:
        channel_text, path_text = value.split("=", 1)
        channel = SensorChannel(channel_text)
        path = _absolute_path(path_text)
    except (ValueError, argparse.ArgumentTypeError) as exc:
        raise argparse.ArgumentTypeError(
            "channel precondition must use CHANNEL=/absolute/path"
        ) from exc
    return channel, path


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


def _utc(value: str) -> datetime:
    if not value.endswith("Z"):
        raise argparse.ArgumentTypeError("time must use UTC")
    try:
        return datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise argparse.ArgumentTypeError("time must use UTC") from exc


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
    parser.add_argument(
        "--readiness-timeout-seconds", required=True, type=float
    )
    parser.add_argument(
        "--authorization-timeout-seconds", required=True, type=float
    )


def _node_transport(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--node-name", required=True)
    parser.add_argument("--coordinator-address", required=True)
    parser.add_argument("--coordinator-port", required=True, type=int)
    parser.add_argument("--coordinator-server-hostname", required=True)
    parser.add_argument(
        "--coordinator-certificate", required=True, type=_absolute_path
    )
    parser.add_argument("--coordinator-certificate-sha256", required=True)


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(
        prog="ambit-distributed-launch-daemon-v01"
    )
    actions = result.add_subparsers(dest="action", required=True)
    plan = actions.add_parser("configure-plan")
    plan.add_argument("destination", type=_absolute_path)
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
    plan.add_argument("--created-at-utc", required=True, type=_utc)
    prepare = actions.add_parser("prepare-admission")
    prepare.add_argument(
        "--coordination-root", required=True, type=_absolute_path
    )
    prepare.add_argument("--job-id", required=True, type=int)
    prepare.add_argument("--step-number", required=True, type=int)
    prepare.add_argument("--plan", required=True, type=_absolute_path)
    prepare.add_argument("--plan-sha256", required=True)
    coordinator = actions.add_parser("coordinator")
    _shared(coordinator)
    coordinator.add_argument("--bind-address", required=True)
    coordinator.add_argument("--port", required=True, type=int)
    coordinator.add_argument(
        "--timing-destination", required=True, type=_absolute_path
    )
    coordinator.add_argument(
        "--node-certificate",
        required=True,
        action="append",
        type=_node_certificate,
    )
    node = actions.add_parser("node")
    _shared(node)
    node.add_argument("--local-task-id", required=True, type=int)
    _node_transport(node)
    configure = actions.add_parser("configure-node")
    _shared(configure)
    configure.add_argument("--run-id", required=True)
    _node_transport(configure)
    for action_name in (
        "supervisor-probe",
        "supervisor-status",
        "supervisor-finalize",
    ):
        supervisor = actions.add_parser(action_name)
        supervisor.add_argument(
            "--socket", required=True, type=_absolute_path
        )
        supervisor.add_argument("--run-id", required=True)
        supervisor.add_argument("--job-id", required=True, type=int)
        supervisor.add_argument("--node-name", required=True)
        supervisor.add_argument("--timeout-seconds", type=float, default=30.0)
    activate = actions.add_parser("supervisor-activate")
    activate.add_argument("--socket", required=True, type=_absolute_path)
    activate.add_argument("--run-id", required=True)
    activate.add_argument("--job-id", required=True, type=int)
    activate.add_argument("--step-number", required=True, type=int)
    activate.add_argument("--local-task-id", required=True, type=int)
    activate.add_argument("--task-pid", required=True, type=int)
    activate.add_argument("--node-name", required=True)
    activate.add_argument("--timeout-seconds", type=float, default=30.0)
    serve = actions.add_parser("supervisor-serve")
    serve.add_argument(
        "--configuration", required=True, type=_absolute_path
    )
    serve.add_argument("--configuration-sha256", required=True)
    for action_name in (
        "supervisor-systemd-start",
        "supervisor-systemd-finalize",
    ):
        lifecycle = actions.add_parser(action_name)
        lifecycle.add_argument(
            "--configuration", required=True, type=_absolute_path
        )
    configure_service = actions.add_parser("configure-service")
    configure_service.add_argument("--run-id", required=True)
    configure_service.add_argument(
        "--coordination-root", required=True, type=_absolute_path
    )
    configure_service.add_argument("--job-id", required=True, type=int)
    configure_service.add_argument("--step-number", required=True, type=int)
    configure_service.add_argument("--node-name", required=True)
    configure_service.add_argument("--cluster-name", required=True)
    configure_service.add_argument("--plan-sha256", required=True)
    for name in (
        "service-executable", "systemd-run", "systemctl",
        "activation-implementation", "runtime-coordination-root",
        "cgroup-root", "cgroup-probe", "runtime-identity",
        "process-collector", "process-bpf", "filesystem-collector",
        "filesystem-bpf", "network-lifecycle-collector",
        "network-lifecycle-bpf", "network-connect-collector",
        "network-connect-bpf", "network-dns-collector",
        "network-dns-bpf", "seal-destination",
    ):
        configure_service.add_argument(
            f"--{name}", required=True, type=_absolute_path
        )
    for name in (
        "service-executable", "systemd-run", "systemctl",
        "activation-implementation",
    ):
        configure_service.add_argument(f"--{name}-sha256", required=True)
    configure_service.add_argument("--dns-server-port", required=True, type=int)
    configure_service.add_argument(
        "--expected-local-task-count", required=True, type=int
    )
    configure_service.add_argument(
        "--process-output-relative-path",
        default="runtime/process-lifecycle",
    )
    configure_service.add_argument(
        "--filesystem-output-relative-path", default="runtime/filesystem"
    )
    configure_service.add_argument(
        "--network-output-relative-path", default="runtime/network-service"
    )
    configure_service.add_argument(
        "--process-implementation-path",
        default="controls/process-lifecycle/implementation.json",
    )
    configure_service.add_argument(
        "--filesystem-implementation-path",
        default="controls/filesystem/implementation.json",
    )
    configure_service.add_argument(
        "--network-implementation-path",
        default="controls/network-service/implementation.json",
    )
    configure_service.add_argument(
        "--channel-precondition", required=True, action="append",
        type=_channel_precondition,
    )
    configure_service.add_argument(
        "--readiness-timeout-seconds", type=int, default=120
    )
    configure_service.add_argument(
        "--stop-timeout-seconds", type=int, default=30
    )
    configure_service.add_argument(
        "--request-timeout-seconds", type=int, default=30
    )
    verify_timing = actions.add_parser("verify-timing")
    verify_timing.add_argument("path", type=_absolute_path)
    verify_timing.add_argument("--sha256", required=True)
    verify_timing.add_argument("--trusted-uid", required=True, type=int)
    return result


def main(argv: list[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    try:
        if arguments.action == "verify-timing":
            timing = load_production_distributed_launch_timing(
                arguments.path,
                expected_sha256=arguments.sha256,
                trusted_uid=arguments.trusted_uid,
            )
            report = {
                "disposition": timing.disposition,
                "job_id": timing.job_id,
                "role": timing.role,
                "run_id": timing.run_id,
                "step_id": timing.step_id,
                "terminal_stage": timing.terminal_stage,
                "verification": "pass",
            }
            print(json.dumps(report, sort_keys=True, separators=(",", ":")))
            return 0
        elif arguments.action == "configure-plan":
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
                created_at_utc=arguments.created_at_utc,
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
                        "disposition": "distributed-plan-configured",
                        "expected_nodes": list(plan.expected_nodes),
                        "job_id": plan.job_id,
                        "plan_sha256": plan_sha256,
                        "run_id": plan.run_id,
                        "verification": "pass",
                    },
                    sort_keys=True,
                    separators=(",", ":"),
                )
            )
            return 0
        if arguments.action == "prepare-admission":
            spool, plan_sha256 = prepare_production_slurm_hook_spool(
                coordination_root=arguments.coordination_root,
                job_id=arguments.job_id,
                step_number=arguments.step_number,
                plan_path=arguments.plan,
                plan_sha256=arguments.plan_sha256,
            )
            print(
                json.dumps(
                    {
                        "disposition": "step-admission-prepared",
                        "job_id": arguments.job_id,
                        "plan_sha256": plan_sha256,
                        "spool": str(spool.step),
                        "step_id": (
                            f"{arguments.job_id}.{arguments.step_number}"
                        ),
                        "verification": "pass",
                    },
                    sort_keys=True,
                    separators=(",", ":"),
                )
            )
            return 0
        if arguments.action in {
            "supervisor-systemd-start",
            "supervisor-systemd-finalize",
        }:
            configuration, configuration_sha256 = (
                load_and_hash_production_distributed_node_service_configuration(
                    path=arguments.configuration
                )
            )
            if arguments.action == "supervisor-systemd-start":
                launch = start_production_distributed_node_systemd_service(
                    configuration=configuration,
                    configuration_path=arguments.configuration,
                    configuration_sha256=configuration_sha256,
                )
                report = {
                    "disposition": "node-supervisor-systemd-started",
                    "job_id": launch.job_id,
                    "node_name": launch.node_name,
                    "run_id": launch.run_id,
                    "step_id": f"{launch.job_id}.{launch.step_number}",
                    "unit_name": launch.unit_name,
                    "verification": "pass",
                }
            else:
                terminal = finalize_production_distributed_node_systemd_service(
                    configuration=configuration
                )
                report = {
                    "disposition": "node-supervisor-systemd-finalized",
                    "job_id": terminal.job_id,
                    "node_name": terminal.node_name,
                    "qualified": terminal.qualified,
                    "run_id": terminal.run_id,
                    "verification": "pass",
                }
            print(json.dumps(report, sort_keys=True, separators=(",", ":")))
            return 0
        if arguments.action == "configure-service":
            channel_preconditions = tuple(arguments.channel_precondition)
            if tuple(
                channel for channel, _ in channel_preconditions
            ) != tuple(SensorChannel):
                raise ValueError(
                    "channel preconditions are incomplete or reordered"
                )
            runtime = ProductionEventStreamRuntimeConfiguration(
                run_id=arguments.run_id,
                coordination_root=arguments.runtime_coordination_root,
                cluster_name=arguments.cluster_name,
                cgroup_root=arguments.cgroup_root,
                cgroup_probe=arguments.cgroup_probe,
                runtime_identity=arguments.runtime_identity,
                process_collector=arguments.process_collector,
                process_bpf=arguments.process_bpf,
                filesystem_collector=arguments.filesystem_collector,
                filesystem_bpf=arguments.filesystem_bpf,
                network_lifecycle_collector=(
                    arguments.network_lifecycle_collector
                ),
                network_lifecycle_bpf=arguments.network_lifecycle_bpf,
                network_connect_collector=arguments.network_connect_collector,
                network_connect_bpf=arguments.network_connect_bpf,
                network_dns_collector=arguments.network_dns_collector,
                network_dns_bpf=arguments.network_dns_bpf,
                dns_server_port=arguments.dns_server_port,
                process_output_relative_path=(
                    arguments.process_output_relative_path
                ),
                filesystem_output_relative_path=(
                    arguments.filesystem_output_relative_path
                ),
                network_output_relative_path=(
                    arguments.network_output_relative_path
                ),
                readiness_timeout_seconds=arguments.readiness_timeout_seconds,
                stop_timeout_seconds=arguments.stop_timeout_seconds,
            )
            configuration = ProductionDistributedNodeServiceConfiguration(
                run_id=arguments.run_id,
                job_id=arguments.job_id,
                step_number=arguments.step_number,
                node_name=arguments.node_name,
                coordination_root=arguments.coordination_root,
                plan_sha256=arguments.plan_sha256,
                service_executable=arguments.service_executable,
                service_executable_sha256=(
                    arguments.service_executable_sha256
                ),
                systemd_run=arguments.systemd_run,
                systemd_run_sha256=arguments.systemd_run_sha256,
                systemctl=arguments.systemctl,
                systemctl_sha256=arguments.systemctl_sha256,
                activation_implementation=arguments.activation_implementation,
                activation_implementation_sha256=(
                    arguments.activation_implementation_sha256
                ),
                runtime=runtime,
                implementation_paths=ProductionEventStreamImplementationPaths(
                    process=arguments.process_implementation_path,
                    filesystem=arguments.filesystem_implementation_path,
                    network=arguments.network_implementation_path,
                ),
                channel_preconditions=channel_preconditions,
                seal_destination=arguments.seal_destination,
                expected_local_task_count=arguments.expected_local_task_count,
                request_timeout_seconds=arguments.request_timeout_seconds,
            )
            destination, digest = (
                materialize_production_distributed_node_service_configuration(
                    configuration=configuration
                )
            )
            report = {
                "configuration_sha256": digest,
                "destination": str(destination),
                "disposition": "node-supervisor-service-configured",
                "job_id": configuration.job_id,
                "node_name": configuration.node_name,
                "run_id": configuration.run_id,
                "step_id": (
                    f"{configuration.job_id}.{configuration.step_number}"
                ),
                "verification": "pass",
            }
            print(json.dumps(report, sort_keys=True, separators=(",", ":")))
            return 0
        if arguments.action == "supervisor-serve":
            configuration = (
                load_production_distributed_node_service_configuration(
                    path=arguments.configuration,
                    expected_sha256=arguments.configuration_sha256,
                )
            )
            terminal = run_production_distributed_node_service(
                configuration=configuration
            )
            report = {
                "disposition": "node-supervisor-service-finalized",
                "job_id": terminal.job_id,
                "node_name": terminal.node_name,
                "qualified": terminal.qualified,
                "run_id": terminal.run_id,
                "verification": "pass",
            }
            print(json.dumps(report, sort_keys=True, separators=(",", ":")))
            return 0
        if arguments.action == "supervisor-probe":
            status = probe_production_distributed_node_supervisor(
                socket_path=arguments.socket,
                expected_run_id=arguments.run_id,
                expected_job_id=arguments.job_id,
                expected_node_name=arguments.node_name,
                timeout_seconds=arguments.timeout_seconds,
            )
            report = {
                "disposition": "node-supervisor-probed",
                "job_id": status.job_id,
                "node_name": status.node_name,
                "run_id": status.run_id,
                "state": status.state,
                "verification": "pass",
            }
            print(json.dumps(report, sort_keys=True, separators=(",", ":")))
            return 0
        if arguments.action == "supervisor-activate":
            ready = activate_production_distributed_node_supervisor(
                socket_path=arguments.socket,
                activation=ProductionDistributedNodeActivationRequest(
                    job_id=arguments.job_id,
                    step_number=arguments.step_number,
                    local_task_id=arguments.local_task_id,
                    task_pid=arguments.task_pid,
                ),
                expected_run_id=arguments.run_id,
                expected_node_name=arguments.node_name,
                timeout_seconds=arguments.timeout_seconds,
            )
            report = {
                "disposition": "node-supervisor-activated",
                "job_id": ready.job_id,
                "local_task_id": arguments.local_task_id,
                "node_name": ready.node_name,
                "run_id": ready.run_id,
                "step_id": f"{arguments.job_id}.{arguments.step_number}",
                "task_pid": arguments.task_pid,
                "verification": "pass",
            }
            print(json.dumps(report, sort_keys=True, separators=(",", ":")))
            return 0
        if arguments.action in {"supervisor-status", "supervisor-finalize"}:
            requested_action = (
                "status"
                if arguments.action == "supervisor-status"
                else "finalize"
            )
            lifecycle = request_production_distributed_node_supervisor(
                socket_path=arguments.socket,
                action=requested_action,
                expected_run_id=arguments.run_id,
                expected_job_id=arguments.job_id,
                expected_node_name=arguments.node_name,
                timeout_seconds=arguments.timeout_seconds,
            )
            report = {
                "disposition": (
                    "node-supervisor-ready"
                    if requested_action == "status"
                    else "node-supervisor-finalized"
                ),
                "job_id": lifecycle.job_id,
                "node_name": lifecycle.node_name,
                "run_id": lifecycle.run_id,
                "verification": "pass",
            }
            print(json.dumps(report, sort_keys=True, separators=(",", ":")))
            return 0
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
        }
        if arguments.action == "configure-node":
            if os.geteuid() != 0 or not float(
                arguments.authorization_timeout_seconds
            ).is_integer() or not float(
                arguments.readiness_timeout_seconds
            ).is_integer():
                raise ValueError(
                    "node configuration requires root and integral timeout"
                )
            spool = production_slurm_hook_spool(
                coordination_root=arguments.coordination_root,
                job_id=arguments.job_id,
                step_number=arguments.step_number,
            )
            configuration = ProductionDistributedLaunchNodeConfiguration(
                run_id=arguments.run_id,
                job_id=arguments.job_id,
                step_number=arguments.step_number,
                node_name=arguments.node_name,
                coordinator_address=arguments.coordinator_address,
                coordinator_port=arguments.coordinator_port,
                coordinator_server_hostname=(
                    arguments.coordinator_server_hostname
                ),
                certificate=str(arguments.certificate),
                certificate_sha256=arguments.certificate_sha256,
                private_key=str(arguments.private_key),
                private_key_sha256=arguments.private_key_sha256,
                certificate_authority=str(arguments.certificate_authority),
                certificate_authority_sha256=(
                    arguments.certificate_authority_sha256
                ),
                coordinator_certificate=str(
                    arguments.coordinator_certificate
                ),
                coordinator_certificate_sha256=(
                    arguments.coordinator_certificate_sha256
                ),
                transport_implementation=str(
                    arguments.transport_implementation
                ),
                transport_implementation_sha256=(
                    arguments.transport_implementation_sha256
                ),
                readiness_timeout_seconds=int(
                    arguments.readiness_timeout_seconds
                ),
                authorization_timeout_seconds=int(
                    arguments.authorization_timeout_seconds
                ),
            )
            payload = encode_production_distributed_launch_node_configuration(
                configuration
            )
            destination = spool.step / "node-transport.json"
            write_production_distributed_launch_node_configuration(
                destination, configuration
            )
            report = {
                "configuration_sha256": hashlib.sha256(payload).hexdigest(),
                "destination": str(destination),
                "disposition": "node-launch-configuration-published",
                "job_id": arguments.job_id,
                "node_name": arguments.node_name,
                "step_id": f"{arguments.job_id}.{arguments.step_number}",
                "verification": "pass",
            }
        elif arguments.action == "coordinator":
            result = run_production_distributed_launch_coordinator_daemon(
                **shared,
                bind_address=arguments.bind_address,
                port=arguments.port,
                node_certificates=tuple(arguments.node_certificate),
                readiness_timeout_seconds=(
                    arguments.readiness_timeout_seconds
                ),
                authorization_timeout_seconds=(
                    arguments.authorization_timeout_seconds
                ),
                timing_destination=arguments.timing_destination,
            )
            report = {
                "disposition": "allocation-launch-authorized",
                "delivered_nodes": list(result.delivered_nodes),
                "readiness_delivered_nodes": list(
                    result.readiness.delivered_nodes
                ),
                "job_id": arguments.job_id,
                "network_registration_set_sha256": (
                    result.authorization.network_admission.registration_set_sha256
                ),
                "step_id": f"{arguments.job_id}.{arguments.step_number}",
                "timing_sha256": result.timing_sha256,
                "verification": "pass",
            }
        else:
            authorization = run_production_distributed_launch_node_daemon(
                **shared,
                timeout_seconds=arguments.authorization_timeout_seconds,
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
