from __future__ import annotations

from dataclasses import replace

import pytest

from src.ambit.schemas.trusted_executable_handoff import (
    TrustedExecutableHandleObservation,
    TrustedExecutableHandoffContext,
    TrustedExecutableHandoffStatus,
    TrustedExecutableHandoffTerminal,
    TrustedExecutableHandoffValidationError,
)
from src.ambit.storage.json_trusted_executable_handoff import (
    TrustedExecutableHandoffCodecError,
    decode_trusted_executable_handoff_stream,
    encode_trusted_executable_handoff_stream,
)


BOOT_ID = "22222222-2222-4222-8222-222222222222"


def context() -> TrustedExecutableHandoffContext:
    return TrustedExecutableHandoffContext(
        run_id="run-001",
        source_host="white-lion-node3",
        boot_id=BOOT_ID,
        producer_instance_id="exec-handoff:node3:1",
        target_cgroup_path="/system.slice/slurmstepd.scope/job_42",
        scope_match="target_and_descendants",
        watched_mounts=("/", "/nfshome"),
        trust_domain="trusted-host-executable-registry",
    )


def observation() -> TrustedExecutableHandleObservation:
    return TrustedExecutableHandleObservation(
        producer_instance_id=context().producer_instance_id,
        event_sequence=3,
        observed_boot_ns=10,
        caller_tgid=400,
        caller_start_ticks=200,
        caller_cgroup_path=(
            "/system.slice/slurmstepd.scope/job_42/step_0/user/task_0"
        ),
        caller_cgroup_id=99,
        mount_namespace_inode=101,
        mount_id=12,
        device_major=8,
        device_minor=1,
        inode=500,
        inode_generation=0,
        file_size=4096,
        ctime_ns=123,
        observed_descriptor_path=b"/opt/workload/worker",
        executable_sha256="a" * 64,
        response="allow-requested-after-durable-observation",
    )


def terminal() -> TrustedExecutableHandoffTerminal:
    return TrustedExecutableHandoffTerminal(
        producer_instance_id=context().producer_instance_id,
        status=TrustedExecutableHandoffStatus.STOPPED,
        events_received=3,
        permission_events=3,
        queue_overflows=0,
        unexpected_events=0,
        scope_matched=1,
        scope_unmatched=2,
        scope_failures=0,
        digests_succeeded=1,
        observations_written=1,
        observation_failures=0,
        allow_responses=3,
        deny_responses=0,
        response_failures=0,
        runtime_failures=0,
        error_code=None,
    )


def test_handoff_stream_has_exact_canonical_round_trip() -> None:
    records = (context(), observation(), terminal())
    payload = encode_trusted_executable_handoff_stream(records)

    assert decode_trusted_executable_handoff_stream(payload) == records

    with pytest.raises(TrustedExecutableHandoffCodecError, match="ordering"):
        decode_trusted_executable_handoff_stream(
            encode_trusted_executable_handoff_stream(
                (context(), terminal(), observation())
            )
        )


def test_terminal_refuses_hidden_loss_or_false_clean_disposition() -> None:
    with pytest.raises(
        TrustedExecutableHandoffValidationError,
        match="counters disagree",
    ):
        replace(terminal(), events_received=4)

    with pytest.raises(
        TrustedExecutableHandoffValidationError,
        match="disposition disagrees",
    ):
        replace(
            terminal(),
            status=TrustedExecutableHandoffStatus.FAILED,
            error_code="fanotify-runtime-failed",
        )

    failed = replace(
        terminal(),
        status=TrustedExecutableHandoffStatus.FAILED,
        events_received=4,
        queue_overflows=1,
        error_code="fanotify-queue-overflow",
    )
    assert failed.queue_overflows == 1


def test_stream_refuses_out_of_scope_observation() -> None:
    with pytest.raises(
        TrustedExecutableHandoffCodecError,
        match="accounting disagrees",
    ):
        decode_trusted_executable_handoff_stream(
            encode_trusted_executable_handoff_stream(
                (
                    context(),
                    replace(observation(), caller_cgroup_path="/other/job_42"),
                    terminal(),
                )
            )
        )


def test_filesystem_scope_round_trips_without_reinterpreting_retained_mount_evidence():
    import json
    from src.ambit.schemas.trusted_executable_handoff import TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V02
    old = encode_trusted_executable_handoff_stream((context(), observation(), terminal()))
    records = (
        replace(context(), schema_version=TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V02, mark_scope='filesystem'),
        replace(observation(), schema_version=TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V02),
        replace(terminal(), schema_version=TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V02),
    )
    payload = encode_trusted_executable_handoff_stream(records)
    assert decode_trusted_executable_handoff_stream(payload) == records
    assert json.loads(payload.splitlines()[0])['payload']['mark_scope'] == 'filesystem'
    retained = decode_trusted_executable_handoff_stream(old)
    assert retained[0].mark_scope == 'mount'
    assert encode_trusted_executable_handoff_stream(retained) == old
    assert b'mark_scope' not in old


@pytest.mark.parametrize('mutation', ['missing-scope', 'unknown-scope', 'old-schema', 'mixed-stream'])
def test_watch_scope_cannot_be_erased_or_mislabelled(mutation):
    import json
    from src.ambit.schemas.trusted_executable_handoff import TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V02
    records = (replace(context(), schema_version=TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V02, mark_scope='filesystem'),
               replace(observation(), schema_version=TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V02),
               replace(terminal(), schema_version=TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V02))
    lines = [json.loads(line) for line in encode_trusted_executable_handoff_stream(records).splitlines()]
    if mutation == 'missing-scope': del lines[0]['payload']['mark_scope']
    elif mutation == 'unknown-scope': lines[0]['payload']['mark_scope'] = 'automatic'
    elif mutation == 'old-schema': lines[0]['schema_version'] = context().schema_version
    else: lines[-1]['schema_version'] = context().schema_version
    payload = b''.join((json.dumps(line, sort_keys=True, separators=(',', ':')) + '\n').encode() for line in lines)
    with pytest.raises(TrustedExecutableHandoffCodecError):
        decode_trusted_executable_handoff_stream(payload)


def test_old_schema_cannot_claim_filesystem_scope():
    with pytest.raises(TrustedExecutableHandoffValidationError, match='scope'):
        replace(context(), mark_scope='filesystem')


def test_stream_refuses_impossible_event_sequence():
    with pytest.raises(
        TrustedExecutableHandoffCodecError,
        match="accounting disagrees",
    ):
        decode_trusted_executable_handoff_stream(
            encode_trusted_executable_handoff_stream(
                (
                    context(),
                    replace(observation(), event_sequence=4),
                    terminal(),
                )
            )
        )
