from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import socket
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.ambit.captured_controller import CapturedController
from src.ambit.controller_capture import ControllerCaptureStore, _canonical
from src.ambit.controller_capture_transport import ControllerCaptureClient, handle_controller_capture_request
from src.ambit.production_native_run_registry import ProductionNativeRunPlan, ProductionNativeRunAttempt, ProductionNativeRunRegistry
from src.ambit.schemas.state_change_records import WorkflowStageV02
from tests.ambit.test_controller_capture import subject


@pytest.mark.parametrize("workload", ["table-summary", "socket-diagnostic"])
def test_unrelated_workloads_use_identical_capture_and_independent_replay(tmp_path: Path, workload: str) -> None:
    registry_root = tmp_path / "registry"
    registry_root.mkdir(mode=0o700)
    registered = ProductionNativeRunRegistry(root=registry_root, trusted_uid=os.getuid())
    created = datetime(2026, 11, 10, tzinfo=timezone.utc)
    frozen = ProductionNativeRunPlan(
        run_id=workload, cluster_name="fixture-cluster", execution_uid=39200065,
        task_id="task:" + workload, task_contract_sha256="a" * 64,
        created_at_utc=created, expires_at_utc=created + timedelta(days=1),
        attempts=(ProductionNativeRunAttempt(ordinal=1, nodes=1, mpi_ranks=1, cpus_per_task=1,
                  memory_mib=1024, time_limit_seconds=60, max_workload_steps=1),),
    )
    registered.register(frozen)
    root = tmp_path / "capture"
    root.mkdir(mode=0o700)
    times = iter(range(10, 1000, 10))
    captured = ControllerCaptureStore(root=root, registry=registered, trusted_uid=os.getuid(),
                                      monotonic_ns=lambda: next(times), wall_clock_utc=lambda: created)
    captured.enroll(run_id=workload, subject=subject(), requester_uid=os.getuid())
    class LocalClient(ControllerCaptureClient):
        def _send(self, stage, kind, payload):
            value = {"schema_version": "ambit.controller-capture-request/v0.1", "action": "record",
                     "run_id": self.run_id, "event": {"sequence": self._sequence + 1, "stage": stage.value,
                     "kind": kind, "payload_sha256": hashlib.sha256(payload).hexdigest()}}
            response = json.loads(handle_controller_capture_request(
                store=captured, peer_pid=1234, peer_uid=39200065, payload=_canonical(value), observer=lambda pid: subject(),
            ))
            assert response["receipt"]["evidence_kind"] == "proposed"
            self._sequence += 1
    controller = CapturedController(LocalClient(run_id=workload, socket_path=Path("/fixture/capture.sock")))
    def table() -> bytes:
        rows = csv.DictReader(io.StringIO("x\n2\n3\n"))
        return _canonical({"sum": sum(int(row["x"]) for row in rows)})
    def diagnostic() -> bytes:
        left, right = socket.socketpair()
        with left, right:
            left.sendall(b"health")
            return _canonical({"received": right.recv(6).decode()})
    value = controller.execute(stage=WorkflowStageV02.EXECUTE, request=workload.encode(),
                               action=table if workload == "table-summary" else diagnostic,
                               encode_result=lambda result: result)
    assert json.loads(value) == ({"sum": 5} if workload == "table-summary" else {"received": "health"})
    controller.finish(stage=WorkflowStageV02.TERMINAL_SUCCESS, declaration=value)
    replayed = captured.verify(workload)
    assert replayed["record_count"] == 3
    assert replayed["full_workflow_qualified"] is False
    assert replayed["workflow_state"] == "proposals-only"
    assert captured.proposals(workload)[0].new_state is WorkflowStageV02.EXECUTE


def test_generic_controller_stops_before_action_when_capture_is_unavailable() -> None:
    class MissingCapture:
        def propose(self, **kwargs):
            raise OSError("capture unavailable")
    executed = []
    controller = CapturedController(MissingCapture())
    with pytest.raises(OSError, match="capture unavailable"):
        controller.execute(stage=WorkflowStageV02.PREPARE, request=b"prepare",
                           action=lambda: executed.append(True), encode_result=lambda value: b"done")
    assert executed == []
