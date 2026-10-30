from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest

from src.ambit.production_native_launch_barrier import (
    ProductionNativeLaunchBarrier,
    ProductionNativeLaunchBarrierError,
    ProductionNativeLaunchEvent,
    ProductionNativeLaunchRelease,
)


NODES = tuple(f"white-lion-node{value}" for value in range(1, 5))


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
        task_pid=9000 + global_id,
        callback_monotonic_ns=100000 + global_id,
    )


def _barrier(job_id: int = 14380) -> ProductionNativeLaunchBarrier:
    return ProductionNativeLaunchBarrier(
        run_id=f"lammps-{job_id}",
        plan_created_at_utc="2026-10-30T12:00:00Z",
        cluster_name="white-lion",
        job_id=job_id,
        step_number=0,
        request_sha256="a" * 64,
        allocated_nodes=NODES,
        expected_task_count=8,
    )


def test_releases_only_after_complete_multi_rank_layout() -> None:
    barrier = _barrier()
    for task_id in range(7):
        assert barrier.register(_event(task_id)) is None

    layout = barrier.register(_event(7))

    assert layout is not None
    assert layout.expected_nodes == NODES
    assert layout.ranks_per_node == 2
    for node in NODES:
        barrier.mark_node_ready(node)
    authorizations = tuple(
        barrier.authorize(global_task_id=value) for value in range(8)
    )
    assert tuple(item.global_task_id for item in authorizations) == tuple(range(8))
    assert len({item.event_sha256 for item in authorizations}) == 8


def test_exact_retry_is_idempotent_but_colliding_identity_is_rejected() -> None:
    barrier = _barrier()
    barrier.register(_event(0))
    assert barrier.register(_event(0)) is None

    conflicting = ProductionNativeLaunchEvent(
        **{
            **_event(1).__dict__,
            "local_task_id": 0,
        }
    )
    with pytest.raises(ProductionNativeLaunchBarrierError, match="duplicate"):
        barrier.register(conflicting)


def test_concurrent_jobs_do_not_share_task_state() -> None:
    barriers = (_barrier(14380), _barrier(14381))
    events = tuple(
        (barrier, _event(task_id, job_id=barrier.job_id))
        for barrier in barriers
        for task_id in range(8)
    )
    with ThreadPoolExecutor(max_workers=8) as executor:
        results = tuple(
            executor.map(lambda pair: pair[0].register(pair[1]), events)
        )

    assert sum(result is not None for result in results) == 2
    assert all(barrier.complete for barrier in barriers)
    assert barriers[0].layout != barriers[1].layout


def test_authorization_wait_is_event_driven_and_bounded() -> None:
    barrier = _barrier()
    with ThreadPoolExecutor(max_workers=2) as executor:
        waiter = executor.submit(
            barrier.wait_authorization,
            global_task_id=0,
            timeout_seconds=1.0,
        )
        for task_id in range(8):
            barrier.register(_event(task_id))
        for node in NODES:
            barrier.mark_node_ready(node)

    assert waiter.result().global_task_id == 0


def test_release_observation_yields_same_node_gate_duration() -> None:
    barrier = _barrier()
    for task_id in range(8):
        barrier.register(_event(task_id))
    for node in NODES:
        barrier.mark_node_ready(node)
    authorization = barrier.authorize(global_task_id=0)
    release = ProductionNativeLaunchRelease(
        run_id=authorization.run_id,
        cluster_name=authorization.cluster_name,
        job_id=authorization.job_id,
        step_number=authorization.step_number,
        node_name=authorization.node_name,
        global_task_id=authorization.global_task_id,
        local_task_id=authorization.local_task_id,
        task_pid=authorization.task_pid,
        request_sha256=authorization.request_sha256,
        event_sha256=authorization.event_sha256,
        released_monotonic_ns=_event(0).callback_monotonic_ns + 750,
    )
    barrier.record_release(release)
    assert barrier.gate_duration_ns(0) == 750


def test_complete_rank_layout_does_not_replace_sensor_readiness() -> None:
    barrier = _barrier()
    for task_id in range(8):
        barrier.register(_event(task_id))
    assert barrier.complete
    assert not barrier.ready
    for node in NODES[:-1]:
        barrier.mark_node_ready(node)
    assert not barrier.ready
    barrier.mark_node_ready(NODES[-1])
    assert barrier.ready


def test_terminal_completion_requires_every_allocated_node() -> None:
    barrier = _barrier()
    for node in NODES:
        barrier.mark_node_terminal(node, qualified=True)
    assert barrier.terminal_complete
    assert barrier.terminal_nodes == NODES
