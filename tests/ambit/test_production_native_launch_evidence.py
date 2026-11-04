from __future__ import annotations

from pathlib import Path
from datetime import datetime, timezone
import hashlib

import pytest

from src.ambit.production_native_launch_barrier import (
    ProductionNativeLaunchAuthorization,
    ProductionNativeLaunchEvent,
    ProductionNativeLaunchRelease,
    encode_production_native_launch_event,
)
from src.ambit.production_native_launch_coordinator import (
    ProductionNativeLaunchAdmission,
)
from src.ambit.production_native_launch_evidence import (
    ProductionNativeLaunchEvidenceError,
    ProductionNativeLaunchEvidenceStore,
)
from src.ambit.schemas.production_distributed_capture import (
    ProductionNodeCaptureTerminal,
)


HEX = "a" * 64


def admission() -> ProductionNativeLaunchAdmission:
    return ProductionNativeLaunchAdmission(
        run_id="run-native-001",
        plan_created_at_utc="2026-10-30T12:00:00Z",
        cluster_name="white-lion",
        job_id=15001,
        step_number=0,
        request_sha256=HEX,
        allocated_nodes=("white-lion-node1", "white-lion-node2"),
        expected_task_count=4,
    )


def invocation_admission() -> ProductionNativeLaunchAdmission:
    return ProductionNativeLaunchAdmission(
        **{
            **admission().__dict__,
            "workload_image_sha256": "b" * 64,
            "workload_command_argv_sha256": "c" * 64,
            "apptainer_executable_sha256": "d" * 64,
        }
    )


def event() -> ProductionNativeLaunchEvent:
    return ProductionNativeLaunchEvent(
        run_id="run-native-001",
        cluster_name="white-lion",
        job_id=15001,
        step_number=0,
        request_sha256=HEX,
        node_name="white-lion-node1",
        global_task_id=0,
        local_task_id=0,
        task_pid=321,
        callback_monotonic_ns=999,
    )


def authorization() -> ProductionNativeLaunchAuthorization:
    value = event()
    return ProductionNativeLaunchAuthorization(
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
        authorized_monotonic_ns=1000,
    )


def release() -> ProductionNativeLaunchRelease:
    value = authorization()
    return ProductionNativeLaunchRelease(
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
        released_monotonic_ns=1200,
    )


def terminal() -> ProductionNodeCaptureTerminal:
    return ProductionNodeCaptureTerminal(
        run_id="run-native-001",
        job_id=15001,
        node_name="white-lion-node1",
        boot_id="11111111-2222-4333-8444-555555555555",
        evidence_manifest_sha256="c" * 64,
        sensor_bundle_outcome_sha256="d" * 64,
        qualified=False,
        failure_codes=("network-service-collector-failed",),
        finished_at_utc=datetime(2026, 10, 30, 12, tzinfo=timezone.utc),
    )


def test_retains_rank_ready_authorization_and_false_terminal(tmp_path: Path) -> None:
    root = tmp_path / "evidence"
    root.mkdir(mode=0o700)
    store = ProductionNativeLaunchEvidenceStore(root=root, trusted_uid=root.stat().st_uid)

    store.bind(admission())
    assert store.load_admission(job_id=15001, step_number=0) == admission()
    store.record_event(event())
    store.record_ready(admission(), "white-lion-node1")
    store.record_authorization(authorization())
    store.record_release(release())
    store.record_terminal(admission(), terminal())

    assert store.load_events(admission()) == (event(),)
    assert store.load_ready_nodes(admission()) == ("white-lion-node1",)
    assert store.load_authorizations(admission()) == (authorization(),)
    assert store.load_releases(admission()) == (release(),)
    assert store.load_terminal_nodes(admission()) == (terminal(),)
    report = store.seal_report(admission())
    assert store.verify_report(admission()) == report
    assert (root / "job_15001/step_0/authorizations/task_0.json").is_file()


def test_exact_replay_is_idempotent_but_conflicting_bytes_fail(tmp_path: Path) -> None:
    root = tmp_path / "evidence"
    root.mkdir(mode=0o700)
    store = ProductionNativeLaunchEvidenceStore(root=root, trusted_uid=root.stat().st_uid)
    store.bind(admission())
    store.record_event(event())
    store.record_event(event())

    changed = ProductionNativeLaunchEvent(
        **{**event().__dict__, "task_pid": 322}
    )
    with pytest.raises(ProductionNativeLaunchEvidenceError):
        store.record_event(changed)


def test_retains_and_replays_frozen_workload_invocation(tmp_path: Path) -> None:
    root = tmp_path / "invocation-evidence"
    root.mkdir(mode=0o700)
    store = ProductionNativeLaunchEvidenceStore(
        root=root, trusted_uid=root.stat().st_uid
    )

    store.bind(invocation_admission())

    assert store.load_admission(job_id=15001, step_number=0) == (
        invocation_admission()
    )
    payload = (root / "job_15001/step_0/admission.json").read_text()
    assert "ambit.production-native-launch-evidence/v0.3" in payload


def test_restart_rejects_a_different_admission_for_same_job_step(tmp_path: Path) -> None:
    root = tmp_path / "evidence"
    root.mkdir(mode=0o700)
    store = ProductionNativeLaunchEvidenceStore(root=root, trusted_uid=root.stat().st_uid)
    store.bind(admission())
    changed = ProductionNativeLaunchAdmission(
        **{**admission().__dict__, "run_id": "run-native-002"}
    )
    with pytest.raises(ProductionNativeLaunchEvidenceError):
        store.bind(changed)
