from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import pytest

from src.ambit.production_native_launch_barrier import ProductionNativeLaunchEvent
from src.ambit.production_native_launch_coordinator import (
    ProductionNativeLaunchAdmission,
    ProductionNativeLaunchCoordinator,
    ProductionNativeLaunchCoordinatorError,
)
from src.ambit.production_native_launch_evidence import (
    ProductionNativeLaunchEvidenceStore,
)
from src.ambit.schemas.production_distributed_capture import (
    ProductionNodeCaptureTerminal,
)


NODES = tuple(f"white-lion-node{value}" for value in range(1, 5))


def _terminal(node: str, *, qualified: bool) -> ProductionNodeCaptureTerminal:
    return ProductionNodeCaptureTerminal(
        run_id="lammps-14380",
        job_id=14380,
        node_name=node,
        boot_id="11111111-2222-4333-8444-555555555555",
        evidence_manifest_sha256="c" * 64,
        sensor_bundle_outcome_sha256="d" * 64,
        qualified=qualified,
        failure_codes=() if qualified else ("network-service-collector-failed",),
        finished_at_utc=datetime(2026, 10, 30, 12, tzinfo=timezone.utc),
    )


class _Resolver:
    def __init__(self) -> None:
        self.calls = 0

    def resolve(
        self, job_id: int, step_number: int, **selector: object
    ) -> ProductionNativeLaunchAdmission | None:
        self.calls += 1
        if job_id not in {14380, 14381}:
            return None
        return ProductionNativeLaunchAdmission(
            run_id=f"lammps-{job_id}",
            plan_created_at_utc="2026-10-30T12:00:00Z",
            cluster_name="white-lion",
            job_id=job_id,
            step_number=step_number,
            request_sha256="a" * 64,
            allocated_nodes=NODES,
            expected_task_count=8,
        )


def _event(global_id: int, *, job_id: int = 14380) -> ProductionNativeLaunchEvent:
    return ProductionNativeLaunchEvent(
        run_id=f"lammps-{job_id}",
        cluster_name="white-lion",
        job_id=job_id,
        step_number=0,
        request_sha256="a" * 64,
        node_name=NODES[global_id // 2],
        global_task_id=global_id,
        local_task_id=global_id % 2,
        task_pid=8000 + global_id,
        callback_monotonic_ns=1000 + global_id,
    )


def test_probe_register_and_authorize_complete_rank_set() -> None:
    resolver = _Resolver()
    coordinator = ProductionNativeLaunchCoordinator(resolver)
    assert coordinator.probe(job_id=14380, step_number=0, peer_node=NODES[0])

    for node in NODES:
        coordinator.mark_node_ready(
            job_id=14380, step_number=0, peer_node=node
        )

    with ThreadPoolExecutor(max_workers=16) as executor:
        authorizations = tuple(
            executor.map(
                lambda task_id: (
                    coordinator.register(_event(task_id), peer_node=NODES[task_id // 2]),
                    coordinator.authorize(
                        _event(task_id),
                        peer_node=NODES[task_id // 2],
                        timeout_seconds=2.0,
                    ),
                )[1],
                range(8),
            )
        )

    assert tuple(item.global_task_id for item in authorizations) == tuple(range(8))
    assert coordinator.layout(job_id=14380, step_number=0).ranks_per_node == 2
    assert resolver.calls == 1


def test_partial_workload_invocation_identity_is_rejected() -> None:
    with pytest.raises(ProductionNativeLaunchCoordinatorError):
        ProductionNativeLaunchAdmission(
            run_id="lammps-14380",
            plan_created_at_utc="2026-10-30T12:00:00Z",
            cluster_name="white-lion",
            job_id=14380,
            step_number=0,
            request_sha256="a" * 64,
            allocated_nodes=NODES,
            expected_task_count=8,
            workload_image_sha256="b" * 64,
        )


def test_nonallocation_peer_is_not_admitted() -> None:
    coordinator = ProductionNativeLaunchCoordinator(_Resolver())
    assert not coordinator.probe(
        job_id=14380, step_number=0, peer_node="white-lion-node9"
    )
    assert not coordinator.probe(
        job_id=99999, step_number=0, peer_node=NODES[0]
    )


def test_concurrent_jobs_keep_disjoint_rank_and_readiness_state() -> None:
    coordinator = ProductionNativeLaunchCoordinator(_Resolver())
    for job_id in (14380, 14381):
        for task_id in range(8):
            coordinator.register(
                _event(task_id, job_id=job_id),
                peer_node=NODES[task_id // 2],
            )
        for node in NODES:
            coordinator.mark_node_ready(
                job_id=job_id, step_number=0, peer_node=node
            )
    assert coordinator.layout(job_id=14380, step_number=0).run_id == "lammps-14380"
    assert coordinator.layout(job_id=14381, step_number=0).run_id == "lammps-14381"


def test_restart_recovers_complete_multirank_barrier(tmp_path) -> None:
    root = tmp_path / "native-evidence"
    root.mkdir(mode=0o700)
    store = ProductionNativeLaunchEvidenceStore(
        root=root, trusted_uid=root.stat().st_uid
    )
    first = ProductionNativeLaunchCoordinator(_Resolver(), evidence=store)
    for task_id in range(8):
        first.register(_event(task_id), peer_node=NODES[task_id // 2])
    for node in NODES:
        first.mark_node_ready(job_id=14380, step_number=0, peer_node=node)
    original = first.authorize(
        _event(7), peer_node=NODES[3], timeout_seconds=1.0
    )
    first.mark_node_terminal(
        job_id=14380,
        step_number=0,
        peer_node=NODES[0],
        terminal=_terminal(NODES[0], qualified=False),
    )

    restarted = ProductionNativeLaunchCoordinator(_Resolver(), evidence=store)
    assert restarted.probe(job_id=14380, step_number=0, peer_node=NODES[3])
    authorization = restarted.authorize(
        _event(7), peer_node=NODES[3], timeout_seconds=1.0
    )
    assert authorization == original
    assert authorization.global_task_id == 7
    assert restarted.layout(job_id=14380, step_number=0).ranks_per_node == 2
    for node in NODES:
        restarted.mark_node_terminal(
            job_id=14380,
            step_number=0,
            peer_node=node,
            terminal=_terminal(node, qualified=node != NODES[0]),
        )
    assert (root / "job_14380/step_0/report.json").is_file()
