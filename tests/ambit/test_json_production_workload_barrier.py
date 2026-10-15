from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone

import pytest

from src.ambit.schemas.production_runtime_subject import (
    ProductionRuntimeSubject,
    derive_process_lifetime_identity,
)
from src.ambit.schemas.production_workload_barrier import (
    ProductionChannelPrecondition,
    ProductionWorkloadBarrierValidationError,
    ProductionWorkloadReady,
    ProductionWorkloadRelease,
    derive_command_argv_sha256,
)
from src.ambit.schemas.sensor_bundle import SensorChannel
from src.ambit.production_workload_barrier import (
    ProductionWorkloadBarrierChainError,
    validate_production_workload_release,
)
from src.ambit.storage.json_production_runtime_subject import (
    production_runtime_subject_sha256,
)
from src.ambit.storage.json_production_workload_barrier import (
    ProductionWorkloadBarrierAlreadyExistsError,
    ProductionWorkloadBarrierDecodeError,
    decode_production_workload_ready,
    decode_production_workload_release,
    encode_production_workload_ready,
    encode_production_workload_release,
    read_production_workload_ready,
    write_production_workload_ready,
)


NOW = datetime(2026, 10, 15, 10, 30, tzinfo=timezone.utc)
RUN_ID = "production-lifecycle-20261015-001"
NONCE = "1" * 64
SIF_SHA256 = "2" * 64
MANIFEST_SHA256 = "3" * 64
EPOCH = "compatibility-sha256:" + "4" * 64
COMMAND = ("/opt/ambit/workload", "--input", "/run/input.csv")


def subject() -> ProductionRuntimeSubject:
    boot_id = "292742ba-1227-4ef5-972e-12856c2032cd"
    return ProductionRuntimeSubject(
        run_id=RUN_ID,
        cluster_name="white-lion",
        job_id=14156,
        step_id="14156.0",
        node_name="white-lion-node3",
        boot_id=boot_id,
        pid=340001,
        tgid=340001,
        process_start_ticks=112600000,
        cgroup_path="/system.slice/slurmstepd.scope/job_14156/step_0/user/task_0",
        cgroup_id=115300,
        executable_sha256="5" * 64,
        process_lifetime_identity=derive_process_lifetime_identity(
            boot_id=boot_id,
            tgid=340001,
            process_start_ticks=112600000,
        ),
    )


def ready() -> ProductionWorkloadReady:
    return ProductionWorkloadReady(
        run_id=RUN_ID,
        nonce=NONCE,
        created_at_utc=NOW,
        subject=subject(),
        sif_sha256=SIF_SHA256,
        command_argv_sha256=derive_command_argv_sha256(COMMAND),
    )


def preconditions() -> tuple[ProductionChannelPrecondition, ...]:
    return tuple(
        ProductionChannelPrecondition(
            channel=channel,
            evidence_sha256=f"{index + 6:x}" * 64,
        )
        for index, channel in enumerate(SensorChannel)
    )


def release() -> ProductionWorkloadRelease:
    return ProductionWorkloadRelease(
        run_id=RUN_ID,
        nonce=NONCE,
        created_at_utc=NOW,
        subject_sha256=production_runtime_subject_sha256(subject()),
        compatibility_epoch_id=EPOCH,
        compatibility_manifest_sha256=MANIFEST_SHA256,
        sif_sha256=SIF_SHA256,
        command_argv=COMMAND,
        command_argv_sha256=derive_command_argv_sha256(COMMAND),
        channel_preconditions=preconditions(),
    )


def test_ready_and_release_round_trip_canonically() -> None:
    ready_payload = encode_production_workload_ready(ready())
    release_payload = encode_production_workload_release(release())

    assert decode_production_workload_ready(ready_payload) == ready()
    assert decode_production_workload_release(release_payload) == release()
    assert ready_payload.endswith(b"\n")
    assert release_payload.endswith(b"\n")


def test_ready_release_chain_binds_subject_sif_command_run_and_nonce() -> None:
    validate_production_workload_release(ready(), release())

    for changed in (
        replace(release(), run_id="another-run"),
        replace(release(), nonce="f" * 64),
        replace(release(), subject_sha256="f" * 64),
        replace(release(), sif_sha256="f" * 64),
        replace(
            release(),
            command_argv=("/opt/ambit/other",),
            command_argv_sha256=derive_command_argv_sha256(
                ("/opt/ambit/other",)
            ),
        ),
    ):
        with pytest.raises(
            ProductionWorkloadBarrierChainError,
            match="does not match workload-ready",
        ):
            validate_production_workload_release(ready(), changed)


def test_release_requires_every_channel_once_in_frozen_order() -> None:
    with pytest.raises(
        ProductionWorkloadBarrierValidationError,
        match="exactly once in frozen order",
    ):
        replace(release(), channel_preconditions=preconditions()[:-1])
    with pytest.raises(
        ProductionWorkloadBarrierValidationError,
        match="exactly once in frozen order",
    ):
        replace(release(), channel_preconditions=tuple(reversed(preconditions())))


def test_release_rejects_command_digest_disagreement() -> None:
    with pytest.raises(
        ProductionWorkloadBarrierValidationError,
        match="command_argv_sha256 disagrees",
    ):
        replace(release(), command_argv_sha256="f" * 64)

    with pytest.raises(
        ProductionWorkloadBarrierValidationError,
        match="command_argv must be a non-empty safe tuple",
    ):
        derive_command_argv_sha256(("/opt/ambit/wörkload",))


def test_ready_rejects_subject_from_another_run() -> None:
    with pytest.raises(
        ProductionWorkloadBarrierValidationError,
        match="subject run_id disagrees",
    ):
        replace(ready(), subject=replace(subject(), run_id="another-run"))


def test_ready_and_release_documents_are_not_interchangeable() -> None:
    with pytest.raises(ProductionWorkloadBarrierDecodeError):
        decode_production_workload_ready(encode_production_workload_release(release()))
    with pytest.raises(ProductionWorkloadBarrierDecodeError):
        decode_production_workload_release(encode_production_workload_ready(ready()))


def test_ready_store_is_write_once(tmp_path) -> None:
    path = tmp_path / "workload-ready.json"
    write_production_workload_ready(path, ready())

    assert read_production_workload_ready(path) == ready()
    with pytest.raises(ProductionWorkloadBarrierAlreadyExistsError):
        write_production_workload_ready(path, ready())
