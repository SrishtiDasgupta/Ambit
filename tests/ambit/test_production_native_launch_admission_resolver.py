from __future__ import annotations

import hashlib
import json

from src.ambit.production_native_launch_admission_resolver import (
    ProductionNativeLaunchAdmissionResolver,
)
from src.ambit.production_native_slurm_admission import (
    ProductionNativeSlurmAdmissionReceipt,
    ProductionNativeSlurmAdmissionRequest,
    encode_production_native_slurm_admission_receipt,
    encode_production_native_slurm_admission_request,
)


def test_resolves_sealed_admission_and_scheduler_allocation(tmp_path) -> None:
    request = ProductionNativeSlurmAdmissionRequest(
        run_id="lammps-run-001",
        plan_created_at_utc="2026-10-30T12:00:00Z",
        cluster_name="white-lion",
        job_id=14380,
        step_number=0,
        attempt_ordinal=1,
        attempt_plan_sha256="b" * 64,
        nodes=4,
        mpi_ranks=8,
        cpus_per_task=1,
        memory_mib=4096,
        time_limit_seconds=300,
    )
    request_payload = encode_production_native_slurm_admission_request(request)
    request_sha256 = hashlib.sha256(request_payload).hexdigest()
    step = tmp_path / "job_14380" / "step_0"
    step.mkdir(parents=True)
    (step / "request.json").write_bytes(request_payload)
    admission = {
        "schema_version": "ambit.production-native-slurm-admission-record/v0.2",
        "request_sha256": request_sha256,
        "scheduler_admission_marker": (
            f"ambit-admission-v01:{request_sha256}:{request.run_id}"
        ),
    }
    admission_payload = (
        json.dumps(admission, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()
    (step / "admission.json").write_bytes(admission_payload)
    receipt = ProductionNativeSlurmAdmissionReceipt(
        disposition="admitted-and-released",
        run_id=request.run_id,
        cluster_name=request.cluster_name,
        job_id=request.job_id,
        step_number=request.step_number,
        request_sha256=request_sha256,
        admission_sha256=hashlib.sha256(admission_payload).hexdigest(),
    )
    (step / "receipt.json").write_bytes(
        encode_production_native_slurm_admission_receipt(receipt)
    )

    class _System:
        def allocated_nodes(self, value, marker):
            assert value == request
            assert marker == admission["scheduler_admission_marker"]
            return tuple(f"white-lion-node{index}" for index in range(1, 5))

    resolver = ProductionNativeLaunchAdmissionResolver(
        admission_root=tmp_path,
        trusted_uid=step.stat().st_uid,
        system=_System(),
    )
    result = resolver.resolve(14380, 0)

    assert result is not None
    assert result.expected_task_count == 8
    assert result.allocated_nodes[0] == "white-lion-node1"


def test_absent_job_is_not_an_admitted_job(tmp_path) -> None:
    class _System:
        def allocated_nodes(self, value, marker):
            raise AssertionError("must not query absent admission")

    resolver = ProductionNativeLaunchAdmissionResolver(
        admission_root=tmp_path,
        trusted_uid=tmp_path.stat().st_uid,
        system=_System(),
    )
    assert resolver.resolve(99999, 0) is None
