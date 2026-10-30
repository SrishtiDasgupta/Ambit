"""Canonical scheduler-observed Slurm task layout for native launch gating."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass


PRODUCTION_NATIVE_SLURM_TASK_LAYOUT_SCHEMA_V01 = (
    "ambit.production-native-slurm-task-layout/v0.1"
)
_TOKEN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,255}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class ProductionNativeSlurmTaskLayoutError(ValueError):
    """Raised when scheduler task placement is incomplete or ambiguous."""


def _token(value: object, field: str) -> None:
    if not isinstance(value, str) or _TOKEN.fullmatch(value) is None:
        raise ProductionNativeSlurmTaskLayoutError(f"{field} is invalid")


def _index(value: object, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ProductionNativeSlurmTaskLayoutError(f"{field} is invalid")


@dataclass(frozen=True)
class ProductionNativeSlurmTaskIdentity:
    """One scheduler task's node, global rank, and node-local rank."""

    node_name: str
    global_task_id: int
    local_task_id: int

    def __post_init__(self) -> None:
        _token(self.node_name, "node_name")
        _index(self.global_task_id, "global_task_id")
        _index(self.local_task_id, "local_task_id")


@dataclass(frozen=True)
class ProductionNativeSlurmTaskLayout:
    """Complete task placement observed from Slurm after allocation."""

    run_id: str
    cluster_name: str
    job_id: int
    step_number: int
    request_sha256: str
    expected_nodes: tuple[str, ...]
    tasks: tuple[ProductionNativeSlurmTaskIdentity, ...]
    schema_version: str = PRODUCTION_NATIVE_SLURM_TASK_LAYOUT_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != PRODUCTION_NATIVE_SLURM_TASK_LAYOUT_SCHEMA_V01:
            raise ProductionNativeSlurmTaskLayoutError("schema is unsupported")
        _token(self.run_id, "run_id")
        _token(self.cluster_name, "cluster_name")
        if isinstance(self.job_id, bool) or not isinstance(self.job_id, int) or self.job_id < 1:
            raise ProductionNativeSlurmTaskLayoutError("job_id is invalid")
        _index(self.step_number, "step_number")
        if not isinstance(self.request_sha256, str) or _SHA256.fullmatch(
            self.request_sha256
        ) is None:
            raise ProductionNativeSlurmTaskLayoutError("request_sha256 is invalid")
        if (
            not isinstance(self.expected_nodes, tuple)
            or len(self.expected_nodes) < 2
            or self.expected_nodes != tuple(sorted(set(self.expected_nodes)))
        ):
            raise ProductionNativeSlurmTaskLayoutError(
                "expected_nodes must be unique and ordered"
            )
        for node in self.expected_nodes:
            _token(node, "expected_nodes")
        if (
            not isinstance(self.tasks, tuple)
            or not self.tasks
            or not all(
                isinstance(item, ProductionNativeSlurmTaskIdentity)
                for item in self.tasks
            )
        ):
            raise ProductionNativeSlurmTaskLayoutError("tasks are invalid")
        if self.tasks != tuple(
            sorted(self.tasks, key=lambda item: item.global_task_id)
        ):
            raise ProductionNativeSlurmTaskLayoutError("task order is noncanonical")
        if tuple(item.global_task_id for item in self.tasks) != tuple(
            range(len(self.tasks))
        ):
            raise ProductionNativeSlurmTaskLayoutError(
                "global task IDs are incomplete"
            )
        by_node: dict[str, list[int]] = {node: [] for node in self.expected_nodes}
        for item in self.tasks:
            if item.node_name not in by_node:
                raise ProductionNativeSlurmTaskLayoutError(
                    "task node is outside the allocation"
                )
            by_node[item.node_name].append(item.local_task_id)
        counts = set()
        for local_ids in by_node.values():
            if sorted(local_ids) != list(range(len(local_ids))) or not local_ids:
                raise ProductionNativeSlurmTaskLayoutError(
                    "local task IDs are incomplete or duplicated"
                )
            counts.add(len(local_ids))
        if len(counts) != 1:
            raise ProductionNativeSlurmTaskLayoutError(
                "task placement is not uniform across nodes"
            )

    @property
    def ranks_per_node(self) -> int:
        """Return the reconciled uniform node-local task count."""

        return len(self.tasks) // len(self.expected_nodes)


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode("utf-8")


def encode_production_native_slurm_task_layout(
    value: ProductionNativeSlurmTaskLayout,
) -> bytes:
    """Encode a complete task layout canonically."""

    if not isinstance(value, ProductionNativeSlurmTaskLayout):
        raise ProductionNativeSlurmTaskLayoutError("layout is invalid")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "run_id": value.run_id,
            "cluster_name": value.cluster_name,
            "job_id": value.job_id,
            "step_number": value.step_number,
            "request_sha256": value.request_sha256,
            "expected_nodes": list(value.expected_nodes),
            "tasks": [
                {
                    "node_name": item.node_name,
                    "global_task_id": item.global_task_id,
                    "local_task_id": item.local_task_id,
                }
                for item in value.tasks
            ],
        }
    )


def decode_production_native_slurm_task_layout(
    payload: bytes,
) -> ProductionNativeSlurmTaskLayout:
    """Decode only an exact canonical task-layout document."""

    try:
        document = json.loads(payload)
        tasks = tuple(
            ProductionNativeSlurmTaskIdentity(**item)
            for item in document.pop("tasks")
        )
        expected_nodes = tuple(document.pop("expected_nodes"))
        value = ProductionNativeSlurmTaskLayout(
            expected_nodes=expected_nodes,
            tasks=tasks,
            **document,
        )
    except (
        AttributeError,
        KeyError,
        TypeError,
        ValueError,
        json.JSONDecodeError,
    ) as exc:
        raise ProductionNativeSlurmTaskLayoutError("layout is invalid") from exc
    if encode_production_native_slurm_task_layout(value) != payload:
        raise ProductionNativeSlurmTaskLayoutError("layout is noncanonical")
    return value
