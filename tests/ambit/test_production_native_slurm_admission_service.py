from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import pytest

from src.ambit.production_native_slurm_admission import (
    ProductionNativeSlurmAdmissionRequest,
)
from src.ambit.production_native_slurm_admission_service import (
    ProductionNativeSlurmAdmissionServiceConfiguration,
    admit_production_native_slurm_job,
)


def digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def slurm_number(value: int) -> dict[str, object]:
    return {"set": True, "infinite": False, "number": value}


def request(job_id: int = 14154) -> ProductionNativeSlurmAdmissionRequest:
    return ProductionNativeSlurmAdmissionRequest(
        run_id=f"lammps-run-{job_id}",
        plan_created_at_utc="2026-10-30T12:00:00Z",
        cluster_name="white-lion",
        job_id=job_id,
        step_number=0,
        attempt_ordinal=1,
        attempt_plan_sha256="a" * 64,
        nodes=4,
        mpi_ranks=8,
        cpus_per_task=1,
        memory_mib=4096,
        time_limit_seconds=300,
    )


@dataclass
class System:
    root: Path
    required_nodes: str = ""

    def __post_init__(self) -> None:
        self.released: list[int] = []
        self.marked: list[tuple[int, str]] = []

    def inspect_job(self, job_id: int) -> bytes:
        return (
            json.dumps(
                {
                    "jobs": [
                        {
                            "cluster": "white-lion",
                            "job_id": job_id,
                            "job_state": ["PENDING"],
                            "state_reason": "JobHeldUser",
                            "user_id": 39200065,
                            "required_nodes": self.required_nodes,
                            "node_count": slurm_number(4),
                            "tasks": slurm_number(8),
                            "tasks_per_node": slurm_number(2),
                            "cpus": slurm_number(8),
                            "cpus_per_task": slurm_number(1),
                            "memory_per_node": slurm_number(1024),
                            "time_limit": slurm_number(5),
                        }
                    ],
                    "errors": [],
                    "warnings": [],
                },
                sort_keys=True,
                separators=(",", ":"),
            )
            + "\n"
        ).encode("utf-8")

    def release_job(self, job_id: int) -> None:
        admission = self.root / f"job_{job_id}" / "step_0" / "admission.json"
        assert admission.is_file()
        self.released.append(job_id)

    def mark_job_admitted(self, job_id: int, marker: str) -> None:
        admission = self.root / f"job_{job_id}" / "step_0" / "admission.json"
        assert admission.is_file()
        self.marked.append((job_id, marker))

    def reconcile_job(self, job_id: int, marker: str) -> str:
        if job_id in self.released:
            return "released"
        if (job_id, marker) in self.marked:
            return "held-marked"
        return "held-unmarked"


def test_seals_job_scoped_admission_before_releasing_held_job(tmp_path: Path) -> None:
    system = System(tmp_path / "admissions")
    receipt = admit_production_native_slurm_job(
        configuration=ProductionNativeSlurmAdmissionServiceConfiguration(
            cluster_name="white-lion",
            admission_root=system.root,
            execution_uid=39200065,
            execution_gid=39200065,
            eligible_nodes=tuple(f"white-lion-node{value}" for value in range(1, 17)),
        ),
        request=request(),
        peer_uid=39200065,
        system=system,
    )

    assert system.released == [14154]
    assert system.marked == [
        (14154, f"ambit-admission-v01:{receipt.request_sha256}:lammps-run-14154")
    ]
    assert receipt.disposition == "admitted-and-released"
    record = json.loads(
        (system.root / "job_14154/step_0/admission.json").read_bytes()
    )
    assert record["placement_policy"] == "scheduler-selected"
    assert record["allocated_nodes"] is None
    assert record["concurrency_key"] == "white-lion:14154:0:lammps-run-14154"


def test_refuses_a_held_job_with_user_dictated_node_placement(
    tmp_path: Path,
) -> None:
    system = System(
        tmp_path / "admissions",
        required_nodes="white-lion-node[1-4]",
    )

    with pytest.raises(Exception, match="disagrees"):
        admit_production_native_slurm_job(
            configuration=ProductionNativeSlurmAdmissionServiceConfiguration(
                cluster_name="white-lion",
                admission_root=system.root,
                execution_uid=39200065,
                execution_gid=39200065,
                eligible_nodes=tuple(
                    f"white-lion-node{value}" for value in range(1, 17)
                ),
            ),
            request=request(),
            peer_uid=39200065,
            system=system,
        )
    assert system.released == []


def test_concurrent_jobs_use_disjoint_write_once_boundaries(tmp_path: Path) -> None:
    system = System(tmp_path / "admissions")
    configuration = ProductionNativeSlurmAdmissionServiceConfiguration(
        cluster_name="white-lion",
        admission_root=system.root,
        execution_uid=39200065,
        execution_gid=39200065,
        eligible_nodes=tuple(f"white-lion-node{value}" for value in range(1, 17)),
    )

    first = admit_production_native_slurm_job(
        configuration=configuration,
        request=request(14154),
        peer_uid=39200065,
        system=system,
    )
    second = admit_production_native_slurm_job(
        configuration=configuration,
        request=request(14155),
        peer_uid=39200065,
        system=system,
    )

    assert first.admission_sha256 != second.admission_sha256
    assert system.released == [14154, 14155]


def test_exact_retry_returns_durable_receipt_without_second_release(
    tmp_path: Path,
) -> None:
    system = System(tmp_path / "admissions")
    configuration = ProductionNativeSlurmAdmissionServiceConfiguration(
        cluster_name="white-lion",
        admission_root=system.root,
        execution_uid=39200065,
        execution_gid=39200065,
        eligible_nodes=tuple(f"white-lion-node{value}" for value in range(1, 17)),
    )

    first = admit_production_native_slurm_job(
        configuration=configuration,
        request=request(),
        peer_uid=39200065,
        system=system,
    )
    second = admit_production_native_slurm_job(
        configuration=configuration,
        request=request(),
        peer_uid=39200065,
        system=system,
    )

    assert second == first
    assert system.released == [14154]
    assert (system.root / "job_14154/step_0/receipt.json").is_file()


def test_incomplete_prior_admission_fails_closed(tmp_path: Path) -> None:
    system = System(tmp_path / "admissions")
    configuration = ProductionNativeSlurmAdmissionServiceConfiguration(
        cluster_name="white-lion",
        admission_root=system.root,
        execution_uid=39200065,
        execution_gid=39200065,
        eligible_nodes=tuple(f"white-lion-node{value}" for value in range(1, 17)),
    )
    step = system.root / "job_14154/step_0"
    step.mkdir(parents=True)
    from src.ambit.production_native_slurm_admission import (
        encode_production_native_slurm_admission_request,
    )

    (step / "request.json").write_bytes(
        encode_production_native_slurm_admission_request(request())
    )

    with pytest.raises(Exception, match="incomplete"):
        admit_production_native_slurm_job(
            configuration=configuration,
            request=request(),
            peer_uid=39200065,
            system=system,
        )
    assert system.released == []


def test_retry_recovers_crash_after_scheduler_release(tmp_path: Path) -> None:
    system = System(tmp_path / "admissions")
    configuration = ProductionNativeSlurmAdmissionServiceConfiguration(
        cluster_name="white-lion",
        admission_root=system.root,
        execution_uid=39200065,
        execution_gid=39200065,
        eligible_nodes=tuple(f"white-lion-node{value}" for value in range(1, 17)),
    )
    first = admit_production_native_slurm_job(
        configuration=configuration,
        request=request(),
        peer_uid=39200065,
        system=system,
    )
    (system.root / "job_14154/step_0/receipt.json").unlink()

    recovered = admit_production_native_slurm_job(
        configuration=configuration,
        request=request(),
        peer_uid=39200065,
        system=system,
    )

    assert recovered == first
    assert system.released == [14154]
