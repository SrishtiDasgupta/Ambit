from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone

import pytest

from src.ambit.schemas.pilot_barrier import (
    PILOT_BARRIER_SCHEMA_V01,
    PILOT_BARRIER_SCHEMA_V02,
    PILOT_BARRIER_TIMEOUT_SECONDS_V01,
    BarrierCollectorBinding,
    BarrierRecordType,
    BarrierSensorBinding,
    BarrierSubjectIdentity,
    BarrierWorkloadBinding,
    BarrierWriterIdentity,
    BarrierWriterRole,
    PilotBarrierRecord,
    PilotBarrierValidationError,
)
from src.ambit.storage.json_pilot_barrier import (
    PilotBarrierDecodeError,
    decode_pilot_barrier_record,
    encode_pilot_barrier_record,
)


RUN_ID = "pilot-csv-summary-direct-001"
NONCE = "0123456789abcdef" * 4
SIF_SHA256 = "f" * 64
CONTEXT_SHA256 = "c" * 64
CREATED = datetime(2026, 10, 4, 20, 30, 0, 123456, tzinfo=timezone.utc)


def writer(role: BarrierWriterRole) -> BarrierWriterIdentity:
    return BarrierWriterIdentity(
        role=role,
        host_name="white-lion-node3",
        boot_id="292742ba-1227-4ef5-972e-12856c2032cd",
        pid=4242,
        process_start_ticks=112233,
    )


def subject(step_id: str | None = None) -> BarrierSubjectIdentity:
    return BarrierSubjectIdentity(
        cluster_name="white-lion",
        job_id=14125,
        step_id=step_id,
        node_name="white-lion-node3",
        boot_id="292742ba-1227-4ef5-972e-12856c2032cd",
        pid=4242,
        process_start_ticks=112233,
        cgroup_path="/system.slice/slurmstepd.scope/job_14125/step_0/user/task_0"
        if step_id
        else "/system.slice/slurmstepd.scope/job_14125",
        cgroup_id=98765 if step_id else 98700,
    )


def record(record_type: BarrierRecordType) -> PilotBarrierRecord:
    if record_type is BarrierRecordType.JOB_READY:
        return PilotBarrierRecord(
            run_id=RUN_ID,
            nonce=NONCE,
            record_type=record_type,
            created_at_utc=CREATED,
            writer=writer(BarrierWriterRole.BATCH_GATE),
            subject=subject(),
        )
    if record_type is BarrierRecordType.JOB_RELEASE:
        return PilotBarrierRecord(
            run_id=RUN_ID,
            nonce=NONCE,
            record_type=record_type,
            created_at_utc=CREATED,
            writer=writer(BarrierWriterRole.ADMIN_HARNESS),
            subject=subject(),
            collector_binding=BarrierCollectorBinding(
                sensor_instance_id="process-sensor:pilot-001",
                durable_context_sha256=CONTEXT_SHA256,
            ),
        )
    if record_type is BarrierRecordType.STEP_READY:
        return PilotBarrierRecord(
            run_id=RUN_ID,
            nonce=NONCE,
            record_type=record_type,
            created_at_utc=CREATED,
            writer=writer(BarrierWriterRole.STEP_GATE),
            subject=subject("14125.0"),
        )
    return PilotBarrierRecord(
        run_id=RUN_ID,
        nonce=NONCE,
        record_type=record_type,
        created_at_utc=CREATED,
        writer=writer(BarrierWriterRole.ADMIN_HARNESS),
        subject=subject("14125.0"),
        workload_binding=BarrierWorkloadBinding(
            sif_sha256=SIF_SHA256,
            command_argv=(
                "/usr/bin/apptainer",
                "exec",
                "--cleanenv",
                "--containall",
                "/evidence/pilot.sif",
                "/opt/ambit/bin/pilot-csv-summary",
                "/ambit/input/input.csv",
                "/ambit/output/result.json",
            ),
        ),
    )


@pytest.mark.parametrize("record_type", tuple(BarrierRecordType))
def test_all_four_records_round_trip_as_exact_canonical_json(
    record_type: BarrierRecordType,
) -> None:
    value = record(record_type)

    encoded = encode_pilot_barrier_record(value)

    assert encoded.endswith(b"\n")
    assert b" " not in encoded
    assert decode_pilot_barrier_record(encoded) == value
    assert value.schema_version == PILOT_BARRIER_SCHEMA_V01
    assert value.barrier_timeout_seconds == PILOT_BARRIER_TIMEOUT_SECONDS_V01


def test_ready_and_release_roles_and_payloads_are_not_interchangeable() -> None:
    job_ready = record(BarrierRecordType.JOB_READY)
    job_release = record(BarrierRecordType.JOB_RELEASE)
    step_ready = record(BarrierRecordType.STEP_READY)
    workload_release = record(BarrierRecordType.WORKLOAD_RELEASE)

    invalid_changes = (
        (job_ready, {"writer": writer(BarrierWriterRole.ADMIN_HARNESS)}),
        (job_ready, {"collector_binding": job_release.collector_binding}),
        (job_release, {"collector_binding": None}),
        (job_release, {"subject": subject("14125.0")}),
        (step_ready, {"writer": writer(BarrierWriterRole.BATCH_GATE)}),
        (step_ready, {"subject": subject()}),
        (workload_release, {"workload_binding": None}),
        (workload_release, {"subject": subject()}),
    )

    for original, changes in invalid_changes:
        with pytest.raises(PilotBarrierValidationError):
            PilotBarrierRecord(**{**original.__dict__, **changes})


def test_v02_job_release_binds_both_required_event_streams() -> None:
    process = BarrierSensorBinding(
        "process-lifecycle", "process-sensor:pilot-001", CONTEXT_SHA256
    )
    filesystem = BarrierSensorBinding(
        "filesystem", "filesystem-sensor:pilot-001", "d" * 64
    )
    value = replace(
        record(BarrierRecordType.JOB_RELEASE),
        schema_version=PILOT_BARRIER_SCHEMA_V02,
        sensor_bindings=(filesystem, process),
    )

    payload = encode_pilot_barrier_record(value)

    assert decode_pilot_barrier_record(payload) == value
    assert b'"sensor_bindings"' in payload
    with pytest.raises(PilotBarrierValidationError, match="exact RC1"):
        replace(value, sensor_bindings=(process, filesystem))
    with pytest.raises(PilotBarrierValidationError, match="exact RC1"):
        replace(value, sensor_bindings=(process,))
    with pytest.raises(PilotBarrierValidationError, match="disagrees"):
        replace(
            value,
            sensor_bindings=(filesystem, replace(process, durable_context_sha256="e" * 64)),
        )


def test_v01_bytes_remain_free_of_v02_sensor_bindings() -> None:
    payload = encode_pilot_barrier_record(record(BarrierRecordType.JOB_RELEASE))

    assert b'"sensor_bindings"' not in payload


def test_v02_is_not_a_blanket_upgrade_for_other_barrier_records() -> None:
    for record_type in (
        BarrierRecordType.JOB_READY,
        BarrierRecordType.STEP_READY,
        BarrierRecordType.WORKLOAD_RELEASE,
    ):
        with pytest.raises(PilotBarrierValidationError, match="only"):
            replace(record(record_type), schema_version=PILOT_BARRIER_SCHEMA_V02)


@pytest.mark.parametrize(
    ("field", "value"),
    (
        ("nonce", "A" * 64),
        ("nonce", "0" * 63),
        ("run_id", "../other-run"),
        ("run_id", "contains space"),
        ("barrier_timeout_seconds", 121),
        ("barrier_timeout_seconds", 120.0),
    ),
)
def test_correlation_and_timeout_contract_is_frozen(
    field: str,
    value: object,
) -> None:
    original = record(BarrierRecordType.JOB_READY)

    with pytest.raises(PilotBarrierValidationError):
        PilotBarrierRecord(**{**original.__dict__, field: value})


def test_process_and_cgroup_identity_reject_ambiguous_values() -> None:
    with pytest.raises(PilotBarrierValidationError):
        replace(writer(BarrierWriterRole.BATCH_GATE), pid=True)
    with pytest.raises(PilotBarrierValidationError):
        replace(subject(), process_start_ticks=0)
    with pytest.raises(PilotBarrierValidationError):
        replace(subject(), cgroup_path="relative/job_14125")
    with pytest.raises(PilotBarrierValidationError):
        replace(subject(), cgroup_path="/job_14125/../other")
    with pytest.raises(PilotBarrierValidationError):
        replace(subject("14125.0"), step_id="other.0")


def test_decoder_rejects_unknown_fields_noncanonical_bytes_and_wrong_types() -> None:
    canonical = encode_pilot_barrier_record(record(BarrierRecordType.JOB_READY))
    unknown = canonical[:-2] + b',"unexpected":true}\n'
    noncanonical = canonical.replace(b'":', b'": ', 1)
    boolean_pid = canonical.replace(b'"pid":4242', b'"pid":true', 1)

    for payload in (unknown, noncanonical, boolean_pid, canonical[:-1]):
        with pytest.raises(PilotBarrierDecodeError):
            decode_pilot_barrier_record(payload)


def test_workload_release_binds_nonempty_exact_argv_and_sif_digest() -> None:
    release = record(BarrierRecordType.WORKLOAD_RELEASE)
    assert release.workload_binding is not None

    with pytest.raises(PilotBarrierValidationError):
        replace(release.workload_binding, command_argv=())
    with pytest.raises(PilotBarrierValidationError):
        replace(release.workload_binding, command_argv=("",))
    with pytest.raises(PilotBarrierValidationError):
        replace(release.workload_binding, sif_sha256="F" * 64)


def test_public_packages_export_the_barrier_contract() -> None:
    from src.ambit import schemas, storage

    assert schemas.PilotBarrierRecord is PilotBarrierRecord
    assert schemas.BarrierRecordType is BarrierRecordType
    assert storage.encode_pilot_barrier_record is encode_pilot_barrier_record
    assert storage.decode_pilot_barrier_record is decode_pilot_barrier_record
