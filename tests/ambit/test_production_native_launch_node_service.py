from __future__ import annotations

import json
import threading
from types import SimpleNamespace

from src.ambit.production_native_launch_client import (
    ProductionNativeLaunchClientRequest,
    encode_production_native_launch_client_request,
)
from src.ambit import production_native_launch_service_cli as service


def _response(value: dict[str, object]) -> bytes:
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def test_first_local_rank_activates_once_before_registration(monkeypatch) -> None:
    admission = {
        "allocated_nodes": ["white-lion-node1", "white-lion-node2"],
        "attempt_ordinal": 1,
        "cluster_name": "white-lion",
        "disposition": "admitted",
        "expected_task_count": 4,
        "job_id": 14380,
        "plan_created_at_utc": "2026-10-30T12:00:00Z",
        "request_sha256": "a" * 64,
        "run_id": "run-native-001",
        "step_number": 0,
        "verification": "pass",
    }
    forwarded: list[str] = []

    def forward(payload, arguments, context):
        request = service.decode_production_native_launch_client_request(payload)
        forwarded.append(request.action)
        if request.action == "probe":
            return _response(admission)
        return _response({
            "disposition": "ready" if request.action == "ready" else "registered",
            "verification": "pass",
        })

    class Lifecycle:
        calls: list[dict[str, object]] = []

        def activate(self, **values):
            self.calls.append(values)

    monkeypatch.setattr(service, "_forward_to_coordinator", forward)
    arguments = SimpleNamespace(timeout_seconds=5)
    admissions: dict[tuple[str, int, int, int], dict[str, object]] = {}
    condition = threading.Condition()
    activations: dict[tuple[str, int, int, int], str] = {}
    lifecycle = Lifecycle()

    service._node_request(
        encode_production_native_launch_client_request(
            ProductionNativeLaunchClientRequest(
                action="probe", run_id="run-native-001", attempt_ordinal=1,
                job_id=14380, step_number=0
            )
        ),
        arguments=arguments,
        context=object(),
        lifecycle=lifecycle,
        admissions=admissions,
        admissions_lock=condition,
        activations=activations,
    )
    result = service._node_request(
        encode_production_native_launch_client_request(
            ProductionNativeLaunchClientRequest(
                action="register",
                run_id="run-native-001",
                attempt_ordinal=1,
                job_id=14380,
                step_number=0,
                global_task_id=0,
                local_task_id=0,
                task_pid=9000,
                callback_monotonic_ns=5000,
            )
        ),
        arguments=arguments,
        context=object(),
        lifecycle=lifecycle,
        admissions=admissions,
        admissions_lock=condition,
        activations=activations,
    )

    assert json.loads(result)["disposition"] == "registered"
    assert len(lifecycle.calls) == 1
    assert activations[("run-native-001", 1, 14380, 0)] == "ready"
    assert forwarded == ["probe", "ready", "register"]
