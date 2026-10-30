"""Replay-derived scheduler-native launch and capture qualification report."""

from __future__ import annotations

import json

from .production_native_launch_barrier import (
    ProductionNativeLaunchAuthorization,
    ProductionNativeLaunchBarrier,
    ProductionNativeLaunchEvent,
    ProductionNativeLaunchRelease,
)
from .production_native_launch_coordinator import ProductionNativeLaunchAdmission
from .schemas.production_distributed_capture import ProductionNodeCaptureTerminal


class ProductionNativeLaunchReportError(ValueError):
    """Raised when retained native launch evidence is internally inconsistent."""


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode()


def build_production_native_launch_report(
    *,
    admission: ProductionNativeLaunchAdmission,
    events: tuple[ProductionNativeLaunchEvent, ...],
    ready_nodes: tuple[str, ...],
    authorizations: tuple[ProductionNativeLaunchAuthorization, ...],
    releases: tuple[ProductionNativeLaunchRelease, ...],
    terminal_nodes: tuple[ProductionNodeCaptureTerminal, ...],
) -> bytes:
    """Replay raw records and preserve launch versus trace qualification."""

    if not isinstance(admission, ProductionNativeLaunchAdmission):
        raise ProductionNativeLaunchReportError("admission is invalid")
    try:
        barrier = ProductionNativeLaunchBarrier(
            run_id=admission.run_id,
            cluster_name=admission.cluster_name,
            job_id=admission.job_id,
            step_number=admission.step_number,
            request_sha256=admission.request_sha256,
            allocated_nodes=admission.allocated_nodes,
            expected_task_count=admission.expected_task_count,
            plan_created_at_utc=admission.plan_created_at_utc,
        )
        for value in events:
            barrier.register(value)
        for node_name in ready_nodes:
            barrier.mark_node_ready(node_name)
        for value in authorizations:
            barrier.restore_authorization(value)
        for value in releases:
            barrier.record_release(value)
        for terminal in terminal_nodes:
            if (
                terminal.run_id != admission.run_id
                or terminal.job_id != admission.job_id
                or terminal.node_name not in admission.allocated_nodes
            ):
                raise ValueError("terminal identity")
            barrier.mark_node_terminal(
                terminal.node_name, qualified=terminal.qualified
            )
    except (TypeError, ValueError) as exc:
        raise ProductionNativeLaunchReportError(
            "native launch evidence replay failed"
        ) from exc

    expected_tasks = set(range(admission.expected_task_count))
    event_tasks = {value.global_task_id for value in events}
    authorization_tasks = {value.global_task_id for value in authorizations}
    release_tasks = {value.global_task_id for value in releases}
    expected_nodes = set(admission.allocated_nodes)
    ready = set(ready_nodes)
    terminal = {value.node_name: value.qualified for value in terminal_nodes}
    launch_authorized = (
        event_tasks == expected_tasks
        and authorization_tasks == expected_tasks
        and release_tasks == expected_tasks
        and ready == expected_nodes
        and barrier.ready
    )
    capture_qualified = (
        launch_authorized
        and set(terminal) == expected_nodes
        and all(terminal.values())
    )
    return _canonical(
        {
            "schema_version": "ambit.production-native-launch-report/v0.1",
            "run_id": admission.run_id,
            "cluster_name": admission.cluster_name,
            "job_id": admission.job_id,
            "step_number": admission.step_number,
            "request_sha256": admission.request_sha256,
            "expected_nodes": list(admission.allocated_nodes),
            "expected_task_count": admission.expected_task_count,
            "registered_task_ids": sorted(event_tasks),
            "missing_task_ids": sorted(expected_tasks - event_tasks),
            "ready_nodes": sorted(ready),
            "missing_ready_nodes": sorted(expected_nodes - ready),
            "authorized_task_ids": sorted(authorization_tasks),
            "missing_authorization_task_ids": sorted(
                expected_tasks - authorization_tasks
            ),
            "released_task_ids": sorted(release_tasks),
            "missing_release_task_ids": sorted(expected_tasks - release_tasks),
            "terminal_nodes": sorted(terminal),
            "unqualified_terminal_nodes": sorted(
                node for node, qualified in terminal.items() if not qualified
            ),
            "missing_terminal_nodes": sorted(expected_nodes - set(terminal)),
            "rank_timings": [
                {
                    "global_task_id": value.global_task_id,
                    "local_task_id": value.local_task_id,
                    "node_name": value.node_name,
                    "gate_duration_ns": barrier.gate_duration_ns(
                        value.global_task_id
                    ),
                }
                for value in sorted(releases, key=lambda item: item.global_task_id)
            ],
            "launch_authorized": launch_authorized,
            "capture_qualified": capture_qualified,
            "verification": "pass",
        }
    )
