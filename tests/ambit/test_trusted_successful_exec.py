from __future__ import annotations

import stat
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.schemas.process_sensor_records import (
    ExecEvent,
    ProcessEventKind,
    ProcessLifecycleEvent,
    ProcessSensorContext,
)
from src.ambit.schemas.trusted_executable_handoff import (
    TrustedExecutableHandleObservation,
    TrustedExecutableHandoffContext,
    TrustedExecutableHandoffStatus,
    TrustedExecutableHandoffTerminal,
)
from src.ambit.schemas.trusted_successful_exec import (
    TrustedSuccessfulExecContext,
    TrustedSuccessfulExecObservation,
    TrustedSuccessfulExecStatus,
    TrustedSuccessfulExecTerminal,
    TrustedSuccessfulExecValidationError,
)
from src.ambit.storage.json_trusted_successful_exec import (
    decode_trusted_successful_exec_stream,
    encode_trusted_successful_exec_stream,
)
from src.ambit.trusted_executable_identity import (
    bind_trusted_executable_identities,
)
from src.ambit.trusted_executable_success_join import (
    TrustedExecutableSuccessJoinError,
    derive_trusted_executable_identities,
    derive_trusted_executable_bindings,
)
from tests.ambit.test_production_operation_normalizer import (
    process_stream,
    projection,
)


def _sources() -> tuple[
    tuple[object, ...],
    tuple[object, ...],
]:
    stream = process_stream()
    context = stream[0]
    assert isinstance(context, ProcessSensorContext)
    executions = [
        item
        for item in stream
        if isinstance(item, ProcessLifecycleEvent)
        and item.event_kind is ProcessEventKind.EXEC
        and isinstance(item.event, ExecEvent)
    ]
    assert len(executions) == 1
    execution = executions[0]
    handoff_context = TrustedExecutableHandoffContext(
        run_id=projection().run_id,
        source_host=context.node_name,
        boot_id=context.boot_id,
        producer_instance_id="permission:node3:1",
        target_cgroup_path=context.target_cgroup_path,
        scope_match=context.scope_match.value,
        watched_mounts=("/",),
        trust_domain="trusted-host-executable-registry",
    )
    handle = TrustedExecutableHandleObservation(
        producer_instance_id=handoff_context.producer_instance_id,
        event_sequence=1,
        observed_boot_ns=execution.common.boot_ns - 1,
        caller_tgid=execution.common.tgid,
        caller_start_ticks=200,
        caller_cgroup_path=context.target_cgroup_path + "/task",
        caller_cgroup_id=execution.common.cgroup_id,
        mount_namespace_inode=101,
        mount_id=12,
        device_major=8,
        device_minor=1,
        inode=500,
        inode_generation=0,
        file_size=4096,
        ctime_ns=123,
        observed_descriptor_path=b"/bin/worker",
        executable_sha256="a" * 64,
        response="allow-requested-after-durable-observation",
    )
    handoff_terminal = TrustedExecutableHandoffTerminal(
        producer_instance_id=handoff_context.producer_instance_id,
        status=TrustedExecutableHandoffStatus.STOPPED,
        events_received=1,
        permission_events=1,
        queue_overflows=0,
        unexpected_events=0,
        scope_matched=1,
        scope_unmatched=0,
        scope_failures=0,
        digests_succeeded=1,
        observations_written=1,
        observation_failures=0,
        allow_responses=1,
        deny_responses=0,
        response_failures=0,
        runtime_failures=0,
        error_code=None,
    )
    success_context = TrustedSuccessfulExecContext(
        run_id=projection().run_id,
        source_host=context.node_name,
        boot_id=context.boot_id,
        producer_instance_id="success:node3:1",
        target_cgroup_path=context.target_cgroup_path,
        target_cgroup_id=context.target_cgroup_id,
        scope_match=context.scope_match.value,
    )
    success = TrustedSuccessfulExecObservation(
        producer_instance_id=success_context.producer_instance_id,
        sequence=1,
        boot_ns=execution.common.boot_ns,
        cgroup_id=execution.common.cgroup_id,
        tgid=execution.common.tgid,
        exec_pid=execution.event.pid,
        old_pid=execution.event.old_pid,
        device_major=8,
        device_minor=1,
        inode=500,
        file_size=4096,
        ctime_ns=123,
        file_mode=stat.S_IFREG | 0o555,
        filename=execution.event.filename,
        filename_truncated=False,
    )
    success_terminal = TrustedSuccessfulExecTerminal(
        producer_instance_id=success_context.producer_instance_id,
        status=TrustedSuccessfulExecStatus.STOPPED,
        kernel_events_observed=1,
        ring_events_submitted=1,
        ring_reservation_failures=0,
        identity_read_failures=0,
        userspace_events_received=1,
        observations_written=1,
        abi_records_rejected=0,
        userspace_write_failures=0,
        runtime_failures=0,
        error_code=None,
    )
    return (
        handoff_context, handle, handoff_terminal,
    ), (
        success_context, success, success_terminal,
    )


def test_successful_exec_stream_has_canonical_round_trip() -> None:
    _, successful = _sources()
    payload = encode_trusted_successful_exec_stream(successful)

    assert decode_trusted_successful_exec_stream(payload) == successful


def test_derives_digest_only_after_exact_successful_file_identity() -> None:
    handoff, successful = _sources()

    observations = derive_trusted_executable_identities(
        run_id=projection().run_id,
        process_records=process_stream(),
        process_projection=projection(),
        handoff_records=handoff,
        successful_exec_records=successful,
    )

    assert len(observations) == 1
    assert observations[0].executable_sha256 == "a" * 64
    assert bind_trusted_executable_identities(
        run_id=projection().run_id,
        process_records=process_stream(),
        process_projection=projection(),
        observations=observations,
    ) == {4: "a" * 64}


def test_generic_success_join_supplies_normalizer_bindings_from_a_single_pass_iterable() -> None:
    handoff, successful = _sources()
    assert derive_trusted_executable_bindings(
        run_id=projection().run_id,
        process_records=iter(process_stream()), process_projection=projection(),
        handoff_records=handoff, successful_exec_records=successful,
    ) == {4: "a" * 64}


def test_generic_success_join_rejects_changed_file_identity_without_fallback() -> None:
    handoff, successful = _sources()
    changed = (successful[0], replace(successful[1], inode=999), successful[-1])
    with pytest.raises(TrustedExecutableSuccessJoinError):
        derive_trusted_executable_bindings(
            run_id=projection().run_id,
            process_records=process_stream(), process_projection=projection(),
            handoff_records=handoff, successful_exec_records=changed,
        )


def test_refuses_successful_exec_without_matching_exact_handle() -> None:
    handoff, successful = _sources()
    changed = (
        successful[0],
        replace(successful[1], inode=501),
        successful[2],
    )

    with pytest.raises(
        TrustedExecutableSuccessJoinError,
        match="no exact permission handle",
    ):
        derive_trusted_executable_identities(
            run_id=projection().run_id,
            process_records=process_stream(),
            process_projection=projection(),
            handoff_records=handoff,
            successful_exec_records=changed,
        )


def test_terminal_refuses_hidden_kernel_identity_loss() -> None:
    with pytest.raises(
        TrustedSuccessfulExecValidationError,
        match="counters disagree",
    ):
        TrustedSuccessfulExecTerminal(
            producer_instance_id="success:node3:1",
            status=TrustedSuccessfulExecStatus.FAILED,
            kernel_events_observed=2,
            ring_events_submitted=1,
            ring_reservation_failures=0,
            identity_read_failures=0,
            userspace_events_received=1,
            observations_written=1,
            abi_records_rejected=0,
            userspace_write_failures=0,
            runtime_failures=0,
            error_code="kernel-identity-read-failure",
        )


def test_refuses_failed_successful_exec_stream() -> None:
    handoff, successful = _sources()
    failed = (
        successful[0],
        successful[1],
        replace(
            successful[2],
            status=TrustedSuccessfulExecStatus.FAILED,
            runtime_failures=1,
            error_code="runtime-failure",
        ),
    )

    with pytest.raises(
        TrustedExecutableSuccessJoinError,
        match="source contexts disagree",
    ):
        derive_trusted_executable_identities(
            run_id=projection().run_id,
            process_records=process_stream(),
            process_projection=projection(),
            handoff_records=handoff,
            successful_exec_records=failed,
        )


def test_refuses_conflicting_permission_handle_digests() -> None:
    handoff, successful = _sources()
    second = replace(
        handoff[1],
        event_sequence=2,
        executable_sha256="b" * 64,
    )
    ambiguous = (
        handoff[0],
        handoff[1],
        second,
        replace(
            handoff[2],
            events_received=2,
            permission_events=2,
            scope_matched=2,
            digests_succeeded=2,
            observations_written=2,
            allow_responses=2,
        ),
    )

    with pytest.raises(
        TrustedExecutableSuccessJoinError,
        match="permission handles are ambiguous",
    ):
        derive_trusted_executable_identities(
            run_id=projection().run_id,
            process_records=process_stream(),
            process_projection=projection(),
            handoff_records=ambiguous,
            successful_exec_records=successful,
        )


def test_successful_exec_linux_source_is_post_exec_and_loss_accounted() -> None:
    source = (
        "src/ambit/sensors/process_lifecycle/"
        "successful_exec_identity_v01.bpf.c"
    )
    collector = (
        "src/ambit/sensors/process_lifecycle/"
        "successful_exec_collector_v01.c"
    )
    bpf_text = Path(source).read_text()
    collector_text = Path(collector).read_text()

    assert 'SEC("raw_tracepoint/sched_process_exec")' in bpf_text
    assert "BPF_CORE_READ(binary, file)" in bpf_text
    assert "return device >> 20U;" in bpf_text
    assert "return device & ((1U << 20U) - 1U);" in bpf_text
    assert "(device >> 8U) & 0xfffU" not in bpf_text
    assert "identity_read_failures" in bpf_text
    assert "bpf_program__attach_raw_tracepoint" in collector_text
    assert "ring-reservation-loss" in collector_text
    assert "counter-disagreement" in collector_text
    assert 'write_all(options.ready_fd, "ready\\n", 6U)' in collector_text
    assert "close(options.ready_fd)" in collector_text
    assert "options.ready_fd = -1" in collector_text


def test_successful_exec_builder_is_directly_executable() -> None:
    script = Path("scripts/prepare_trusted_successful_exec_v01.sh")

    assert script.stat().st_mode & 0o111 == 0o111
    text = script.read_text()
    assert "-Wall -Wextra -Werror -pedantic" in text
    assert "AMBIT_VMLINUX_H must be a regular non-symlink file" in text
