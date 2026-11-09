from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.lammps_native_rank_process_binding import (
    LammpsNativeRankProcessBindingError,
    _derive_node,
    _native_identity_evidence,
)
from src.ambit.production_native_authority_binding_inputs import (
    decode_native_identity_evidence_set,
)
from src.ambit.schemas.dynamic_authority_bindings import (
    BindingResolutionPhase,
    BindingValueProjection,
)
from src.ambit.schemas.production_runtime_subject import (
    ProductionRuntimeSubject,
    derive_process_lifetime_identity,
)
from src.ambit.schemas.process_sensor_records import ProcessEventKind
from src.ambit.storage.json_production_runtime_subject import (
    encode_production_runtime_subject,
)
from src.ambit.storage.jsonl_process_sensor_records import (
    encode_process_sensor_record,
)
from tests.ambit.test_pilot_process_scope_normalizer import (
    BOOT_ID,
    JOB_ID,
    JOB_ROOT,
    JOB_ROOT_ID,
    WORKLOAD_STEP,
    WORKLOAD_STEP_ID,
    clean_stream,
    context,
    event,
)


RUN_ID = "lammps-rank-binding-test-001"
NODE = "white-lion-node1"


def _fixture(tmp_path: Path) -> tuple[Path, Path]:
    imported = tmp_path / "import"
    canonical = tmp_path / "canonical"
    subject_root = imported / "nodes" / NODE / "subjects"
    process_root = canonical / "nodes" / NODE / "process-lifecycle"
    subject_root.mkdir(parents=True)
    process_root.mkdir(parents=True)
    rank_cgroup_ids = (WORKLOAD_STEP_ID, WORKLOAD_STEP_ID + 1)
    rank_cgroup_paths = (
        WORKLOAD_STEP,
        f"{JOB_ROOT}/step_0/user/task_1",
    )
    records = clean_stream(
        replace(
            event(1, WORKLOAD_STEP_ID, kind=ProcessEventKind.EXIT),
            common=replace(
                event(1, WORKLOAD_STEP_ID).common,
                pid=1001,
                tgid=1001,
                cgroup_id=rank_cgroup_ids[0],
            ),
            event=replace(event(1, WORKLOAD_STEP_ID, kind=ProcessEventKind.EXIT).event, pid=1001),
        ),
        replace(
            event(2, WORKLOAD_STEP_ID, kind=ProcessEventKind.EXIT),
            common=replace(
                event(2, WORKLOAD_STEP_ID).common,
                pid=1002,
                tgid=1002,
                cgroup_id=rank_cgroup_ids[1],
            ),
            event=replace(event(2, WORKLOAD_STEP_ID, kind=ProcessEventKind.EXIT).event, pid=1002),
        ),
    )
    records = (
        context(
            target_cgroup_id=JOB_ROOT_ID,
            target_cgroup_path=f"/sys/fs/cgroup{JOB_ROOT}",
        ),
        *records[1:],
    )
    (process_root / "process.jsonl").write_bytes(
        b"".join(encode_process_sensor_record(item) for item in records)
    )
    for local_id, pid in enumerate((1001, 1002)):
        subject = ProductionRuntimeSubject(
            run_id=RUN_ID,
            cluster_name="white-lion",
            job_id=JOB_ID,
            step_id=f"{JOB_ID}.0",
            node_name=NODE,
            boot_id=BOOT_ID,
            pid=pid,
            tgid=pid,
            process_start_ticks=20_000 + local_id,
            cgroup_path=rank_cgroup_paths[local_id],
            cgroup_id=rank_cgroup_ids[local_id],
            executable_sha256="a" * 64,
            process_lifetime_identity=derive_process_lifetime_identity(
                boot_id=BOOT_ID,
                tgid=pid,
                process_start_ticks=20_000 + local_id,
            ),
        )
        (subject_root / f"{NODE}.{local_id}.json").write_bytes(
            encode_production_runtime_subject(subject)
        )
    return imported, canonical


def test_every_rank_is_bound_to_one_verified_process_lifetime(tmp_path: Path) -> None:
    imported, canonical = _fixture(tmp_path)

    ancestry, projection, result = _derive_node(
        run_id=RUN_ID,
        job_id=JOB_ID,
        step_number=0,
        node_name=NODE,
        local_task_ids=(0, 1),
        native_import=imported,
        canonicalization=canonical,
    )

    assert ancestry.endswith(b"\n")
    assert projection.endswith(b"\n")
    assert result["rank_count"] == 2
    assert result["event_count"] == 2
    assert [item["local_task_id"] for item in result["rank_bindings"]] == [0, 1]
    assert all(
        item["process_vertex_id"].startswith(f"linux-process:{BOOT_ID}:")
        for item in result["rank_bindings"]
    )

    evidence = decode_native_identity_evidence_set(
        _native_identity_evidence(
            {
                "run_id": RUN_ID,
                "rank_count": result["rank_count"],
                "nodes": [result],
            }
        )
    )
    assert len(evidence) == 1
    assert (
        evidence[0].projection
        is BindingValueProjection.RUNTIME_PROCESS_IDENTITIES
    )
    assert evidence[0].resolution_phase is BindingResolutionPhase.PRE_EXECUTION
    assert evidence[0].trust_domain == "trusted-native-launcher"
    assert evidence[0].canonical_identities == tuple(
        sorted(item["process_vertex_id"] for item in result["rank_bindings"])
    )


def test_unobserved_preregistered_rank_fails_closed(tmp_path: Path) -> None:
    imported, canonical = _fixture(tmp_path)
    missing = imported / "nodes" / NODE / "subjects" / f"{NODE}.1.json"
    payload = missing.read_bytes().replace(b'"pid":1002', b'"pid":1003').replace(
        b'"tgid":1002', b'"tgid":1003'
    )
    missing.write_bytes(payload)

    with pytest.raises(LammpsNativeRankProcessBindingError):
        _derive_node(
            run_id=RUN_ID,
            job_id=JOB_ID,
            step_number=0,
            node_name=NODE,
            local_task_ids=(0, 1),
            native_import=imported,
            canonicalization=canonical,
        )


def test_generic_identity_projection_rejects_duplicate_rank_lifetimes() -> None:
    duplicate = {
        "local_task_id": 0,
        "pid": 1001,
        "process_start_ticks": 20_000,
        "process_vertex_id": f"linux-process:{BOOT_ID}:1001:start:20000",
        "runtime_subject_sha256": "a" * 64,
    }

    with pytest.raises(
        LammpsNativeRankProcessBindingError,
        match="rank process identities are not one-to-one",
    ):
        _native_identity_evidence(
            {
                "run_id": RUN_ID,
                "rank_count": 2,
                "nodes": [
                    {
                        "node_name": NODE,
                        "rank_bindings": [duplicate, dict(duplicate)],
                    }
                ],
            }
        )


def test_rank_cgroup_must_be_below_the_exact_collector_job_root(
    tmp_path: Path,
) -> None:
    imported, canonical = _fixture(tmp_path)
    stream = canonical / "nodes" / NODE / "process-lifecycle" / "process.jsonl"
    payload = stream.read_bytes().replace(
        f"/sys/fs/cgroup{JOB_ROOT}".encode(),
        b"/sys/fs/cgroup/system.slice/slurmstepd.scope/job_99999",
        1,
    )
    stream.write_bytes(payload)

    with pytest.raises(
        LammpsNativeRankProcessBindingError,
        match="rank subject and canonical process stream disagree",
    ):
        _derive_node(
            run_id=RUN_ID,
            job_id=JOB_ID,
            step_number=0,
            node_name=NODE,
            local_task_ids=(0, 1),
            native_import=imported,
            canonicalization=canonical,
        )
