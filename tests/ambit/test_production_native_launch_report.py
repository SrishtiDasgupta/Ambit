from __future__ import annotations

import json
from datetime import datetime, timezone

from src.ambit.production_native_launch_barrier import (
    ProductionNativeLaunchAuthorization,
    ProductionNativeLaunchEvent,
    ProductionNativeLaunchRelease,
    encode_production_native_launch_event,
)
from src.ambit.production_native_launch_coordinator import ProductionNativeLaunchAdmission
from src.ambit.production_native_launch_report import build_production_native_launch_report
from src.ambit.schemas.production_distributed_capture import (
    ProductionNodeCaptureTerminal,
)


def test_report_separates_launch_and_capture_qualification() -> None:
    import hashlib

    admission = ProductionNativeLaunchAdmission(
        run_id="run-native-001",
        cluster_name="white-lion",
        job_id=14380,
        step_number=0,
        request_sha256="a" * 64,
        allocated_nodes=("white-lion-node1", "white-lion-node2"),
        expected_task_count=4,
        plan_created_at_utc="2026-10-30T12:00:00Z",
    )
    events = tuple(
        ProductionNativeLaunchEvent(
            run_id=admission.run_id,
            cluster_name=admission.cluster_name,
            job_id=admission.job_id,
            step_number=0,
            request_sha256=admission.request_sha256,
            node_name=admission.allocated_nodes[index // 2],
            global_task_id=index,
            local_task_id=index % 2,
            task_pid=9000 + index,
            callback_monotonic_ns=1000 + index,
        )
        for index in range(4)
    )
    authorizations = tuple(
        ProductionNativeLaunchAuthorization(
            run_id=value.run_id,
            cluster_name=value.cluster_name,
            job_id=value.job_id,
            step_number=value.step_number,
            node_name=value.node_name,
            global_task_id=value.global_task_id,
            local_task_id=value.local_task_id,
            task_pid=value.task_pid,
            request_sha256=value.request_sha256,
            event_sha256=hashlib.sha256(
                encode_production_native_launch_event(value)
            ).hexdigest(),
            authorized_monotonic_ns=5000 + value.global_task_id,
        )
        for value in events
    )
    releases = tuple(
        ProductionNativeLaunchRelease(
            run_id=value.run_id,
            cluster_name=value.cluster_name,
            job_id=value.job_id,
            step_number=value.step_number,
            node_name=value.node_name,
            global_task_id=value.global_task_id,
            local_task_id=value.local_task_id,
            task_pid=value.task_pid,
            request_sha256=value.request_sha256,
            event_sha256=value.event_sha256,
            released_monotonic_ns=2000 + value.global_task_id,
        )
        for value in authorizations
    )

    payload = build_production_native_launch_report(
        admission=admission,
        events=events,
        ready_nodes=admission.allocated_nodes,
        authorizations=authorizations,
        releases=releases,
        terminal_nodes=(
            ProductionNodeCaptureTerminal(
                run_id=admission.run_id,
                job_id=admission.job_id,
                node_name="white-lion-node1",
                boot_id="11111111-2222-4333-8444-555555555555",
                evidence_manifest_sha256="c" * 64,
                sensor_bundle_outcome_sha256="d" * 64,
                qualified=True,
                failure_codes=(),
                finished_at_utc=datetime(2026, 10, 30, 12, tzinfo=timezone.utc),
            ),
        ),
    )
    report = json.loads(payload)
    assert report["launch_authorized"] is True
    assert report["capture_qualified"] is False
    assert report["missing_terminal_nodes"] == ["white-lion-node2"]
    assert report["missing_task_ids"] == []
    assert [item["gate_duration_ns"] for item in report["rank_timings"]] == [
        1000, 1000, 1000, 1000
    ]
