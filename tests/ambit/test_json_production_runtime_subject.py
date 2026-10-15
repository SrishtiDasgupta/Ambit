from __future__ import annotations

from dataclasses import replace

import pytest

from src.ambit.schemas.production_runtime_subject import (
    ProductionRuntimeSubject,
    ProductionRuntimeSubjectValidationError,
    derive_process_lifetime_identity,
)
from src.ambit.storage.json_production_runtime_subject import (
    ProductionRuntimeSubjectAlreadyExistsError,
    ProductionRuntimeSubjectDecodeError,
    decode_production_runtime_subject,
    encode_production_runtime_subject,
    production_runtime_subject_sha256,
    read_production_runtime_subject,
    write_production_runtime_subject,
)


BOOT_ID = "292742ba-1227-4ef5-972e-12856c2032cd"
EXECUTABLE_SHA256 = "a" * 64


def subject() -> ProductionRuntimeSubject:
    return ProductionRuntimeSubject(
        run_id="production-lifecycle-20261015-001",
        cluster_name="white-lion",
        job_id=14156,
        step_id="14156.0",
        node_name="white-lion-node3",
        boot_id=BOOT_ID,
        pid=340001,
        tgid=340001,
        process_start_ticks=112600000,
        cgroup_path=(
            "/system.slice/slurmstepd.scope/job_14156/step_0/user/task_0/"
            "ambit-production-subject"
        ),
        cgroup_id=115300,
        executable_sha256=EXECUTABLE_SHA256,
        process_lifetime_identity=derive_process_lifetime_identity(
            boot_id=BOOT_ID,
            tgid=340001,
            process_start_ticks=112600000,
        ),
    )


def test_production_runtime_subject_round_trip_is_canonical() -> None:
    value = subject()
    payload = encode_production_runtime_subject(value)

    assert decode_production_runtime_subject(payload) == value
    assert payload.endswith(b"\n")
    assert production_runtime_subject_sha256(value) == (
        "7891b4fa0362cee2c7a523386fd80edc550ff24c7dc4826402b757f648b3826e"
    )


def test_production_runtime_subject_rejects_wrong_step_job() -> None:
    with pytest.raises(
        ProductionRuntimeSubjectValidationError,
        match="step_id must belong to job_id",
    ):
        replace(subject(), step_id="14157.0")


def test_production_runtime_subject_rejects_weak_or_inconsistent_identity() -> None:
    with pytest.raises(
        ProductionRuntimeSubjectValidationError,
        match="process_lifetime_identity disagrees",
    ):
        replace(
            subject(),
            process_lifetime_identity="process-lifetime-sha256:" + "0" * 64,
        )


@pytest.mark.parametrize(
    "path",
    ("relative/cgroup", "/", "/system.slice/../task", "/system.slice//task"),
)
def test_production_runtime_subject_rejects_unsafe_cgroup_path(path: str) -> None:
    with pytest.raises(
        ProductionRuntimeSubjectValidationError,
        match="cgroup_path must be canonical",
    ):
        replace(subject(), cgroup_path=path)


def test_production_runtime_subject_decoder_rejects_noncanonical_json() -> None:
    payload = encode_production_runtime_subject(subject()).replace(
        b'"boot_id"', b'"boot_id" ', 1
    )

    with pytest.raises(
        ProductionRuntimeSubjectDecodeError,
        match="noncanonical",
    ):
        decode_production_runtime_subject(payload)


def test_production_runtime_subject_store_is_write_once(tmp_path) -> None:
    path = tmp_path / "runtime-subject.json"
    write_production_runtime_subject(path, subject())

    assert read_production_runtime_subject(path) == subject()
    with pytest.raises(ProductionRuntimeSubjectAlreadyExistsError):
        write_production_runtime_subject(path, subject())
