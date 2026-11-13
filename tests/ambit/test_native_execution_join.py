from dataclasses import replace

import pytest

from src.ambit.native_execution_join import join_native_executions
from src.ambit.schemas.process_sensor_records import ProcessSensorStatus
from src.ambit.schemas.trusted_successful_exec import TrustedSuccessfulExecStatus
from tests.ambit.test_production_operation_normalizer import process_stream, projection
from tests.ambit.test_successful_exec_arguments import stream


def join(process=None, native=None):
    return join_native_executions(run_id=projection().run_id,
        process_records=process_stream() if process is None else process,
        successful_exec_records=stream() if native is None else native)


def test_execution_and_arguments_survive_without_any_permission_or_hash_input():
    result = join()
    assert result.matches == ((4, stream()[1]),)
    assert result.unmatched_successes == ()
    assert result.unresolved_lifecycle == ()
    assert not hasattr(result.matches[0][1], 'executable_sha256')


@pytest.mark.parametrize('status,data,total', [
    ('truncated', b'x' * 1024, 2048), ('unavailable', b'', 0)])
def test_argument_uncertainty_does_not_remove_a_successful_execution(status, data, total):
    result = join(native=stream(data, status, total))
    assert result.matches[0][1].argv_status == status
    assert len(result.matches) == 1


def test_nonleader_old_tid_is_part_of_the_join():
    p = list(process_stream()); n = list(stream())
    p[2] = replace(p[2], event=replace(p[2].event, old_pid=201))
    n[1] = replace(n[1], old_pid=201)
    assert len(join(tuple(p), tuple(n)).matches) == 1
    result = join(tuple(p))
    assert result.matches == ()
    assert result.unresolved_lifecycle == ((4, 'native-match-missing'),)
    assert len(result.unmatched_successes) == 1


def test_duplicate_candidate_does_not_get_picked_by_timestamp_proximity():
    n = stream()
    terminal = replace(n[-1], kernel_events_observed=2, ring_events_submitted=2,
        userspace_events_received=2, observations_written=2)
    result = join(native=(*n[:-1], replace(n[1], sequence=2, boot_ns=n[1].boot_ns + 1), terminal))
    assert result.matches == ()
    assert result.unresolved_lifecycle == ((4, 'native-match-ambiguous'),)
    assert len(result.unmatched_successes) == 2


def test_repeated_exec_or_pid_reuse_is_retained_without_positional_pairing():
    p = process_stream(); n = stream()
    repeat = replace(p[2], common=replace(p[2].common, sequence=5, boot_ns=2001))
    end = replace(p[-1], boot_ns=2002, kernel_events_observed=2,
        ring_events_submitted=2, userspace_events_received=2, events_written=2)
    native_end = replace(n[-1], kernel_events_observed=2, ring_events_submitted=2,
        userspace_events_received=2, observations_written=2)
    result = join((*p[:-1], repeat, end), (*n[:-1], replace(n[1], sequence=2, boot_ns=2001), native_end))
    assert result.matches == ()
    assert result.unresolved_lifecycle == ((4, 'native-match-ambiguous'), (5, 'native-match-ambiguous'))
    assert len(result.unmatched_successes) == 2


def test_empty_native_inventory_keeps_lifecycle_execution_unresolved():
    n = stream()
    end = replace(n[-1], kernel_events_observed=0, ring_events_submitted=0,
        userspace_events_received=0, observations_written=0)
    assert join(native=(n[0], end)).unresolved_lifecycle == ((4, 'native-match-missing'),)


@pytest.mark.parametrize('field,value', [('run_id', 'foreign'), ('source_host', 'foreign'),
    ('boot_id', '33333333-3333-4333-8333-333333333333'), ('target_cgroup_id', 999)])
def test_foreign_source_is_rejected_even_with_identical_event_text(field, value):
    n = stream()
    with pytest.raises(ValueError, match='contexts'):
        join(native=(replace(n[0], **{field: value}), *n[1:]))


@pytest.mark.parametrize('channel', ['process', 'successful'])
def test_recorded_loss_cannot_publish_clean_join(channel):
    p = list(process_stream()); n = list(stream())
    if channel == 'process':
        p[-1] = replace(p[-1], status=ProcessSensorStatus.FAILED, error_code='ring-loss',
            kernel_events_observed=2, ring_reservation_failures=1)
    else:
        n[-1] = replace(n[-1], status=TrustedSuccessfulExecStatus.FAILED, error_code='ring-loss',
            kernel_events_observed=2, ring_reservation_failures=1)
    with pytest.raises(ValueError, match='clean'):
        join(tuple(p), tuple(n))


def test_truncated_filename_is_not_a_confirmed_match():
    n = stream()
    result = join(native=(n[0], replace(n[1], filename_truncated=True), n[-1]))
    assert result.matches == ()
    assert len(result.unmatched_successes) == 1
