from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from src.ambit.production_native_launch_client import (
    ProductionNativeJobFinalizationRequest,
    ProductionNativeLaunchClientRequest,
    request_production_native_job_finalization_service,
    request_production_native_launch_service,
)
from src.ambit.schemas.production_distributed_capture import (
    ProductionNodeCaptureTerminal,
)


class _Socket:
    def __init__(self, response: bytes, expected_timeout: float = 60.0) -> None:
        self.response = response
        self.expected_timeout = expected_timeout
        self.sent = b""
        self.address = ""

    def settimeout(self, value: float) -> None:
        assert value == self.expected_timeout

    def connect(self, address: str) -> None:
        self.address = address

    def sendall(self, payload: bytes) -> None:
        self.sent = payload

    def recv(self, size: int) -> bytes:
        response, self.response = self.response, b""
        return response

    def close(self) -> None:
        pass


def test_sends_complete_global_and_local_rank_identity() -> None:
    connection = _Socket(b'{"disposition":"registered","verification":"pass"}\n')
    request = ProductionNativeLaunchClientRequest(
        action="register",
        run_id="run-native-001",
        attempt_ordinal=1,
        job_id=14380,
        step_number=0,
        global_task_id=5,
        local_task_id=1,
        task_pid=9005,
        callback_monotonic_ns=123456,
    )

    response = request_production_native_launch_service(
        socket_path=Path("/run/ambit/native-launch/service.sock"),
        request=request,
        timeout_seconds=60,
        socket_factory=lambda: connection,
    )

    assert response["disposition"] == "registered"
    assert json.loads(connection.sent) == {
        "action": "register",
        "callback_monotonic_ns": 123456,
        "global_task_id": 5,
        "job_id": 14380,
        "local_task_id": 1,
        "run_id": "run-native-001",
        "attempt_ordinal": 1,
        "schema_version": "ambit.production-native-launch-client-request/v0.4",
        "step_number": 0,
        "task_pid": 9005,
    }


def test_sensor_ready_and_terminal_are_separate_from_rank_identity() -> None:
    ready = ProductionNativeLaunchClientRequest(
        action="ready", run_id="run-native-001", attempt_ordinal=1,
        job_id=14380, step_number=0
    )
    local_finalize = ProductionNativeLaunchClientRequest(
        action="finalize", run_id="run-native-001", attempt_ordinal=1,
        job_id=14380, step_number=0
    )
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
    forwarded = ProductionNativeLaunchClientRequest(
        action="finalize", run_id="run-native-001", attempt_ordinal=1,
        job_id=14380, step_number=0, terminal=terminal
    )
    assert ready.terminal is None
    assert local_finalize.terminal is None
    assert forwarded.terminal == terminal


def test_release_observation_has_one_same_node_monotonic_timestamp() -> None:
    released = ProductionNativeLaunchClientRequest(
        action="released",
        run_id="run-native-001",
        attempt_ordinal=1,
        job_id=14380,
        step_number=0,
        global_task_id=5,
        local_task_id=1,
        task_pid=9005,
        released_monotonic_ns=123999,
    )
    assert released.callback_monotonic_ns is None
    assert released.released_monotonic_ns == 123999


def test_authorization_carries_root_observed_job_argv() -> None:
    request = ProductionNativeLaunchClientRequest(
        action="authorize",
        run_id="run-native-001",
        attempt_ordinal=1,
        job_id=14380,
        step_number=0,
        global_task_id=5,
        local_task_id=1,
        task_pid=9005,
        callback_monotonic_ns=123456,
        job_argv=("/usr/bin/apptainer", "exec", "/image.sif", "/worker"),
    )

    assert request.schema_version == (
        "ambit.production-native-launch-client-request/v0.5"
    )
    assert request.job_argv == (
        "/usr/bin/apptainer", "exec", "/image.sif", "/worker"
    )


def test_job_epilog_request_has_no_fabricated_step_identity() -> None:
    connection = _Socket(
        b'{"disposition":"job-finalized","verification":"pass"}\n',
        expected_timeout=180.0,
    )
    request = ProductionNativeJobFinalizationRequest(
        run_id="run-native-001",
        attempt_ordinal=1,
        job_id=14380,
    )

    response = request_production_native_job_finalization_service(
        socket_path=Path("/run/ambit/native-launch/service.sock"),
        request=request,
        timeout_seconds=180,
        socket_factory=lambda: connection,
    )

    assert response["disposition"] == "job-finalized"
    assert json.loads(connection.sent) == {
        "action": "finalize-job",
        "attempt_ordinal": 1,
        "job_id": 14380,
        "run_id": "run-native-001",
        "schema_version": (
            "ambit.production-native-job-finalization-request/v0.1"
        ),
    }
