from __future__ import annotations

import json
from datetime import datetime, timezone
from types import SimpleNamespace

from src.ambit.production_native_launch_client import (
    ProductionNativeLaunchClientRequest,
    encode_production_native_launch_client_request,
)
from src.ambit.production_native_launch_coordinator_service import (
    handle_production_native_launch_coordinator_request,
)
from src.ambit.schemas.production_distributed_capture import (
    ProductionNodeCaptureTerminal,
)


class _Coordinator:
    def probe(self, **values):
        return values["peer_node"] == "white-lion-node1"

    def admission(self, **values):
        return SimpleNamespace(
            run_id="run-native-001",
            attempt_ordinal=1,
            plan_created_at_utc="2026-10-30T12:00:00Z",
            cluster_name="white-lion",
            job_id=values["job_id"],
            step_number=values["step_number"],
            request_sha256="a" * 64,
            allocated_nodes=("white-lion-node1", "white-lion-node2"),
            expected_task_count=4,
            workload_image_sha256="b" * 64,
            workload_command_argv_sha256="c" * 64,
            apptainer_executable_sha256="d" * 64,
        )

    def register_callback(self, **values):
        self.registered = values

    def authorize_callback(self, **values):
        self.authorized = values

    def record_release_callback(self, **values):
        self.released = values

    def mark_node_ready(self, **values):
        self.ready = values

    def mark_node_terminal(self, **values):
        self.terminal = values


def test_authenticated_peer_node_is_the_event_node() -> None:
    coordinator = _Coordinator()
    request = ProductionNativeLaunchClientRequest(
        action="register",
        run_id="run-native-001",
        attempt_ordinal=1,
        job_id=14380,
        step_number=0,
        global_task_id=3,
        local_task_id=1,
        task_pid=9003,
        callback_monotonic_ns=5000,
    )
    response = handle_production_native_launch_coordinator_request(
        coordinator=coordinator,
        peer_node="white-lion-node1",
        payload=encode_production_native_launch_client_request(request),
        authorization_timeout_seconds=60,
    )

    assert json.loads(response)["disposition"] == "registered"
    assert coordinator.registered["peer_node"] == "white-lion-node1"
    assert coordinator.registered["global_task_id"] == 3


def test_probe_returns_the_scheduler_selected_allocation() -> None:
    response = handle_production_native_launch_coordinator_request(
        coordinator=_Coordinator(),
        peer_node="white-lion-node1",
        payload=encode_production_native_launch_client_request(
            ProductionNativeLaunchClientRequest(
                action="probe", run_id="run-native-001", attempt_ordinal=1,
                job_id=14380, step_number=0
            )
        ),
        authorization_timeout_seconds=60,
    )
    document = json.loads(response)
    assert document["allocated_nodes"] == [
        "white-lion-node1", "white-lion-node2"
    ]
    assert document["expected_task_count"] == 4
    assert document["attempt_ordinal"] == 1
    assert document["workload_image_sha256"] == "b" * 64
    assert document["workload_command_argv_sha256"] == "c" * 64
    assert document["apptainer_executable_sha256"] == "d" * 64


def test_ready_and_unqualified_terminal_remain_distinct() -> None:
    coordinator = _Coordinator()
    terminal = ProductionNodeCaptureTerminal(
        run_id="run-native-001",
        job_id=14380,
        node_name="white-lion-node1",
        boot_id="11111111-2222-4333-8444-555555555555",
        evidence_manifest_sha256="d" * 64,
        sensor_bundle_outcome_sha256="e" * 64,
        qualified=False,
        failure_codes=("network-service-collector-failed",),
        finished_at_utc=datetime(2026, 10, 30, 12, tzinfo=timezone.utc),
    )
    for request, expected in (
        (ProductionNativeLaunchClientRequest(
            action="ready", run_id="run-native-001", attempt_ordinal=1,
            job_id=14380, step_number=0
        ), "ready"),
        (ProductionNativeLaunchClientRequest(
            action="finalize", run_id="run-native-001", attempt_ordinal=1,
            job_id=14380, step_number=0, terminal=terminal
        ), "terminal-retained"),
    ):
        response = handle_production_native_launch_coordinator_request(
            coordinator=coordinator,
            peer_node="white-lion-node1",
            payload=encode_production_native_launch_client_request(request),
            authorization_timeout_seconds=60,
        )
        assert json.loads(response)["disposition"] == expected
    assert coordinator.terminal["terminal"] == terminal


def test_same_node_release_observation_is_forwarded() -> None:
    coordinator = _Coordinator()
    response = handle_production_native_launch_coordinator_request(
        coordinator=coordinator,
        peer_node="white-lion-node1",
        payload=encode_production_native_launch_client_request(
            ProductionNativeLaunchClientRequest(
                action="released",
                run_id="run-native-001",
                attempt_ordinal=1,
                job_id=14380,
                step_number=0,
                global_task_id=3,
                local_task_id=1,
                task_pid=9003,
                released_monotonic_ns=5750,
            )
        ),
        authorization_timeout_seconds=60,
    )
    assert json.loads(response)["disposition"] == "release-retained"
    assert coordinator.released["released_monotonic_ns"] == 5750
