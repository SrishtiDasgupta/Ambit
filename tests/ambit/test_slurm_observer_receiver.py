"""Untrusted notice decoding and real Linux credential-bearing datagram tests."""
import json
import os
from pathlib import Path
import socket
import tempfile

import pytest

from src.ambit.slurm_observer_notice import (
    SlurmObserverNoticeError, decode_slurm_observer_notice, receive_slurm_observer_notice,
)
from tests.ambit.test_slurm_observer_hook import hook_caller, call_hooks


def payload(**changes):
    value = dict(schema_version='ambit.slurm-observer-notice/v0.1', action='rank-entry',
        job_id=42, step_id=0, global_task_id=0, local_task_id=0, task_pid=os.getpid(),
        emitter_pid=os.getpid(), notice_sequence=1, callback_ns=1234, clock_kind='boottime',
        argv_status='complete', argv_hex=[b'/bin/sh'.hex(), b'-c'.hex(), b'printf native'.hex()],
        locally_queued_before=0, dropped_or_uncertain_before=0)
    value.update(changes)
    return (json.dumps(value, separators=(',', ':')) + '\n').encode()


def test_shell_entry_is_a_callback_fact_not_container_or_execution_success():
    value = decode_slurm_observer_notice(payload())
    assert value['action'] == 'rank-entry'
    assert bytes.fromhex(value['argv_hex'][0]) == b'/bin/sh'
    assert 'container' not in value and 'authorized' not in value and 'exit_code' not in value


@pytest.mark.parametrize('changes', [dict(job_id=True), dict(job_id=0), dict(step_id=-1),
    dict(task_pid=None), dict(argv_hex=['gg']), dict(argv_status='complete', argv_hex=[]),
    dict(argv_status='unavailable'), dict(schema_version='foreign'),
    dict(locally_queued_before=1), dict(extra_field='substitute')])
def test_malformed_or_ambiguous_metadata_cannot_become_evidence(changes):
    with pytest.raises(SlurmObserverNoticeError):
        decode_slurm_observer_notice(payload(**changes))


def test_duplicate_json_keys_are_rejected():
    forged = payload().replace(b'"job_id":42', b'"job_id":999,"job_id":42')
    with pytest.raises(SlurmObserverNoticeError):
        decode_slurm_observer_notice(forged)


def test_incomplete_argv_stays_explicit_without_claiming_absence():
    notice = decode_slurm_observer_notice(payload(argv_status='over-limit', argv_hex=[]))
    assert notice['argv_status'] == 'over-limit'


LINUX_CREDENTIALS = hasattr(socket, 'SO_PASSCRED') and hasattr(socket, 'SCM_CREDENTIALS')


@pytest.fixture
def credential_socket():
    if not LINUX_CREDENTIALS:
        pytest.skip('requires real Linux SCM_CREDENTIALS; portable decoding is tested separately')
    with tempfile.TemporaryDirectory(prefix='aor-') as directory:
        endpoint = str(Path(directory) / 's')
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as receiver:
            receiver.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
            receiver.bind(endpoint)
            receiver.setblocking(False)
            yield receiver, endpoint


def deliver(endpoint, data):
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sender:
        sender.sendto(data, endpoint)


def test_real_peer_credentials_and_raw_bytes_are_retained_without_reply(credential_socket):
    receiver, endpoint = credential_socket
    raw = payload()
    deliver(endpoint, raw)
    records = []
    receipt = receive_slurm_observer_notice(receiver, records.append, trusted_peer_uid=os.getuid())
    assert receipt.disposition == 'retained'
    assert len(records) == 1 and records[0]['peer']['pid'] == os.getpid()
    assert records[0]['peer']['uid'] == os.getuid()
    assert records[0]['raw_notice_hex'] == raw.hex()
    assert records[0]['delivery_completeness'] == 'not-established'
    assert receive_slurm_observer_notice(receiver, records.append,
                                        trusted_peer_uid=os.getuid()).disposition == 'no-data'


def test_claimed_emitter_cannot_override_actual_peer(credential_socket):
    receiver, endpoint = credential_socket
    deliver(endpoint, payload(emitter_pid=os.getpid() + 1))
    records = []
    receipt = receive_slurm_observer_notice(receiver, records.append, trusted_peer_uid=os.getuid())
    assert receipt.disposition == 'rejected' and records == []


def test_scoped_receiver_discards_unrelated_authenticated_records(credential_socket):
    receiver, endpoint = credential_socket
    records = []
    for job_id in (51, 52):
        deliver(endpoint, payload(job_id=job_id))
        receipt = receive_slurm_observer_notice(receiver, records.append, trusted_peer_uid=os.getuid(),
                                                observed_job_id=52)
        assert receipt.disposition == ('retained' if job_id == 52 else 'out-of-scope')
    assert [row['notice']['job_id'] for row in records] == [52]


def test_untrusted_sender_is_not_accepted_as_root(credential_socket):
    if os.getuid() == 0:
        pytest.skip('this cell requires an actual nonroot sender')
    receiver, endpoint = credential_socket
    deliver(endpoint, payload())
    records = []
    assert receive_slurm_observer_notice(receiver, records.append).disposition == 'rejected'
    assert records == []


def test_observer_storage_failure_preserves_actual_work(credential_socket, tmp_path):
    receiver, endpoint = credential_socket
    deliver(endpoint, payload())
    work = tmp_path / 'actual-work'
    work.write_bytes(b'completed')

    def failed_storage(_record):
        raise OSError('injected unavailable evidence storage')

    receipt = receive_slurm_observer_notice(receiver, failed_storage, trusted_peer_uid=os.getuid())
    assert receipt.disposition == 'storage-failed'
    assert work.read_bytes() == b'completed'


def test_real_c_callbacks_join_kernel_peer_after_sender_has_finished(credential_socket, hook_caller, tmp_path):
    receiver, endpoint = credential_socket
    work = tmp_path / 'work'
    call_hooks(hook_caller, endpoint, work)
    records = []
    for _ in range(5):
        receipt = receive_slurm_observer_notice(receiver, records.append, trusted_peer_uid=os.getuid())
        assert receipt.disposition == 'retained'
    assert [record['notice']['action'] for record in records] == [
        'step-open', 'rank-fork', 'rank-entry', 'step-close', 'allocation-end']
    assert all(record['notice']['emitter_pid'] == record['peer']['pid'] for record in records)
    assert all(record['peer']['pid'] != os.getpid() for record in records)
    assert work.read_bytes() == b'actual-work-result\n'
    assert records[2]['notice']['argv_hex'][0] == b'/bin/sh'.hex()
    assert all(record['successful_execution_established'] is False for record in records)


def test_truncated_native_datagram_is_not_retained(credential_socket):
    receiver, endpoint = credential_socket
    deliver(endpoint, b'x' * 61441)
    records = []
    receipt = receive_slurm_observer_notice(receiver, records.append, trusted_peer_uid=os.getuid())
    assert receipt.disposition == 'rejected'
    assert receipt.reason == 'truncated-datagram-or-credentials' and records == []


def test_receiver_without_kernel_credential_delivery_fails_closed():
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as receiver:
        with pytest.raises(SlurmObserverNoticeError):
            receive_slurm_observer_notice(receiver, lambda _record: None)
