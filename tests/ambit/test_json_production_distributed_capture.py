from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.ambit.schemas.production_distributed_capture import (
    ProductionChannelCaptureScope,
    ProductionDistributedCapturePlan,
    ProductionDistributedChannelScope,
    ProductionNodeCaptureFailure,
    ProductionNodeCaptureReady,
    ProductionNodeCaptureTerminal,
)
from src.ambit.production_distributed_capture import (
    assemble_production_distributed_capture_outcome,
    assess_production_distributed_readiness,
    authorize_production_distributed_launch,
)
from src.ambit.schemas.sensor_bundle import SensorChannel
from src.ambit.storage.json_production_distributed_capture import (
    ProductionDistributedCaptureDecodeError,
    decode_production_distributed_capture_plan,
    decode_production_distributed_capture_record,
    encode_production_distributed_capture_plan,
    encode_production_distributed_capture_record,
    production_distributed_capture_sha256,
    write_production_distributed_capture_plan,
    write_production_distributed_capture_record,
)


def _plan() -> ProductionDistributedCapturePlan:
    scopes = (
        ProductionChannelCaptureScope.TARGET_AND_DESCENDANTS,
        ProductionChannelCaptureScope.TARGET_AND_DESCENDANTS,
        ProductionChannelCaptureScope.EXACT_CGROUP,
        ProductionChannelCaptureScope.NODE_SNAPSHOT,
        ProductionChannelCaptureScope.ALLOCATION,
        ProductionChannelCaptureScope.INVOCATION,
        ProductionChannelCaptureScope.RESOURCE_CONDITIONAL,
    )
    return ProductionDistributedCapturePlan(
        run_id="distributed-lammps-001",
        nonce="a" * 64,
        cluster_name="white-lion",
        job_id=14230,
        expected_nodes=("white-lion-node1", "white-lion-node3"),
        release_sha256="b" * 64,
        compatibility_manifest_sha256="c" * 64,
        sensor_bundle_plan_sha256="d" * 64,
        channel_scopes=tuple(
            ProductionDistributedChannelScope(channel=channel, scope=scope)
            for channel, scope in zip(SensorChannel, scopes)
        ),
        created_at_utc=datetime(2026, 10, 27, 12, 0, tzinfo=timezone.utc),
    )


def test_plan_codec_is_canonical_and_write_once(tmp_path) -> None:
    plan = _plan()
    payload = encode_production_distributed_capture_plan(plan)

    assert decode_production_distributed_capture_plan(payload) == plan
    assert production_distributed_capture_sha256(plan) == __import__(
        "hashlib"
    ).sha256(payload).hexdigest()

    destination = tmp_path / "distributed-capture-plan.json"
    write_production_distributed_capture_plan(destination, plan)
    assert destination.read_bytes() == payload
    assert destination.stat().st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError):
        write_production_distributed_capture_plan(destination, plan)


def test_plan_decoder_rejects_noncanonical_or_unknown_fields() -> None:
    payload = encode_production_distributed_capture_plan(_plan())
    with pytest.raises(ProductionDistributedCaptureDecodeError):
        decode_production_distributed_capture_plan(payload.replace(b'\n', b' \n'))
    with pytest.raises(ProductionDistributedCaptureDecodeError):
        decode_production_distributed_capture_plan(
            payload.replace(b'"record_type":', b'"unknown":1,"record_type":')
        )


def test_every_lifecycle_record_round_trips_canonically(tmp_path) -> None:
    plan = _plan()
    ready = ProductionNodeCaptureReady(
        run_id=plan.run_id,
        nonce=plan.nonce,
        cluster_name=plan.cluster_name,
        job_id=plan.job_id,
        node_name="white-lion-node1",
        boot_id="11111111-1111-4111-8111-111111111111",
        job_cgroup_path="/sys/fs/cgroup/system.slice/slurm/job_14230",
        job_cgroup_id=101,
        activation_implementation_sha256="e" * 64,
        channel_precondition_sha256=tuple(
            (channel, str(index + 1) * 64)
            for index, channel in enumerate(SensorChannel)
        ),
        ready_at_utc=plan.created_at_utc,
    )
    failure = ProductionNodeCaptureFailure(
        run_id=plan.run_id,
        nonce=plan.nonce,
        cluster_name=plan.cluster_name,
        job_id=plan.job_id,
        node_name="white-lion-node3",
        boot_id="22222222-2222-4222-8222-222222222222",
        reason_code="collector-start-failed",
        evidence_sha256="f" * 64,
        failed_at_utc=plan.created_at_utc,
    )
    failed_readiness = assess_production_distributed_readiness(
        plan=plan,
        plan_sha256="a" * 64,
        registrations=(ready,),
        failures=(failure,),
        assessed_at_utc=plan.created_at_utc,
    )
    second = ProductionNodeCaptureReady(
        run_id=plan.run_id,
        nonce=plan.nonce,
        cluster_name=plan.cluster_name,
        job_id=plan.job_id,
        node_name="white-lion-node3",
        boot_id=failure.boot_id,
        job_cgroup_path="/sys/fs/cgroup/system.slice/slurm/job_14230-node3",
        job_cgroup_id=303,
        activation_implementation_sha256="e" * 64,
        channel_precondition_sha256=ready.channel_precondition_sha256,
        ready_at_utc=plan.created_at_utc,
    )
    readiness = assess_production_distributed_readiness(
        plan=plan,
        plan_sha256="a" * 64,
        registrations=(ready, second),
        failures=(),
        assessed_at_utc=plan.created_at_utc,
    )
    authorization = authorize_production_distributed_launch(plan, readiness)
    terminal = ProductionNodeCaptureTerminal(
        run_id=plan.run_id,
        job_id=plan.job_id,
        node_name="white-lion-node1",
        boot_id=ready.boot_id,
        evidence_manifest_sha256="b" * 64,
        sensor_bundle_outcome_sha256="c" * 64,
        qualified=True,
        failure_codes=(),
        finished_at_utc=plan.created_at_utc,
    )
    outcome = assemble_production_distributed_capture_outcome(
        plan=plan,
        authorization=authorization,
        authorization_sha256="d" * 64,
        terminals=(terminal,),
        finished_at_utc=plan.created_at_utc,
    )
    records = (ready, failure, failed_readiness, readiness, authorization, terminal, outcome)
    for index, record in enumerate(records):
        payload = encode_production_distributed_capture_record(record)
        assert decode_production_distributed_capture_record(payload) == record
        path = tmp_path / f"record-{index}.json"
        write_production_distributed_capture_record(path, record)
        assert path.read_bytes() == payload
