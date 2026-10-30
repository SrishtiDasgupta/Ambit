from __future__ import annotations

import pytest

from src.ambit.production_native_slurm_task_layout import (
    ProductionNativeSlurmTaskIdentity,
    ProductionNativeSlurmTaskLayout,
    ProductionNativeSlurmTaskLayoutError,
    decode_production_native_slurm_task_layout,
    encode_production_native_slurm_task_layout,
)


def _layout() -> ProductionNativeSlurmTaskLayout:
    nodes = ("white-lion-node1", "white-lion-node2")
    return ProductionNativeSlurmTaskLayout(
        run_id="lammps-run-001",
        cluster_name="white-lion",
        job_id=14380,
        step_number=0,
        request_sha256="a" * 64,
        expected_nodes=nodes,
        tasks=tuple(
            ProductionNativeSlurmTaskIdentity(
                node_name=node,
                global_task_id=global_id,
                local_task_id=local_id,
            )
            for global_id, (node, local_id) in enumerate(
                (
                    (nodes[0], 0),
                    (nodes[0], 1),
                    (nodes[1], 0),
                    (nodes[1], 1),
                )
            )
        ),
    )


def test_round_trips_multi_rank_per_node_layout_canonically() -> None:
    layout = _layout()
    payload = encode_production_native_slurm_task_layout(layout)

    assert decode_production_native_slurm_task_layout(payload) == layout
    assert tuple(item.global_task_id for item in layout.tasks) == (0, 1, 2, 3)
    assert layout.ranks_per_node == 2


@pytest.mark.parametrize(
    "tasks",
    (
        (
            ProductionNativeSlurmTaskIdentity("white-lion-node1", 0, 0),
            ProductionNativeSlurmTaskIdentity("white-lion-node2", 2, 0),
        ),
        (
            ProductionNativeSlurmTaskIdentity("white-lion-node1", 0, 0),
            ProductionNativeSlurmTaskIdentity("white-lion-node1", 1, 0),
            ProductionNativeSlurmTaskIdentity("white-lion-node2", 2, 0),
        ),
    ),
)
def test_rejects_missing_global_or_duplicate_local_task_identity(tasks) -> None:
    with pytest.raises(ProductionNativeSlurmTaskLayoutError):
        ProductionNativeSlurmTaskLayout(
            run_id="lammps-run-001",
            cluster_name="white-lion",
            job_id=14380,
            step_number=0,
            request_sha256="a" * 64,
            expected_nodes=("white-lion-node1", "white-lion-node2"),
            tasks=tasks,
        )


def test_rejects_noncanonical_task_order() -> None:
    layout = _layout()
    with pytest.raises(ProductionNativeSlurmTaskLayoutError, match="order"):
        ProductionNativeSlurmTaskLayout(
            run_id=layout.run_id,
            cluster_name=layout.cluster_name,
            job_id=layout.job_id,
            step_number=layout.step_number,
            request_sha256=layout.request_sha256,
            expected_nodes=layout.expected_nodes,
            tasks=tuple(reversed(layout.tasks)),
        )


def test_accepts_global_order_independent_of_node_local_order() -> None:
    placements = (
        ("white-lion-node1", 1),
        ("white-lion-node2", 0),
        ("white-lion-node1", 0),
        ("white-lion-node2", 1),
    )
    layout = ProductionNativeSlurmTaskLayout(
        run_id="lammps-run-001",
        cluster_name="white-lion",
        job_id=14380,
        step_number=0,
        request_sha256="a" * 64,
        expected_nodes=("white-lion-node1", "white-lion-node2"),
        tasks=tuple(
            ProductionNativeSlurmTaskIdentity(node, global_id, local_id)
            for global_id, (node, local_id) in enumerate(placements)
        ),
    )
    assert layout.ranks_per_node == 2
