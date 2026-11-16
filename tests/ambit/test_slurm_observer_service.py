"""Real evidence-file controls and Linux observer-process integration."""
import json
import hashlib
import os
from pathlib import Path
import select
import socket
import subprocess
import sys
import tempfile

import pytest

from src.ambit.slurm_observer_service import ObserverNoticeJournal, ObserverNoticeStorageError
from tests.ambit.test_slurm_observer_hook import hook_caller, call_hooks


def test_journal_retains_exact_records_and_refuses_reuse(tmp_path):
    destination = tmp_path / 'session'
    journal = ObserverNoticeJournal(destination, maximum_bytes=4096, trusted_uid=os.geteuid())
    record = {'fixture': 'first', 'successful_execution_established': False}
    journal.retain(record)
    journal.finish({'stop_reason': 'requested'}, healthy=True)
    raw = (destination / 'notices.jsonl').read_bytes()
    assert json.loads(raw) == record
    assert (destination / 'notices.jsonl').stat().st_mode & 0o777 == 0o400
    assert (destination / 'SHA256SUMS').is_file()
    for line in (destination / 'SHA256SUMS').read_text().splitlines():
        expected, name = line.split('  ', 1)
        assert hashlib.sha256((destination / name).read_bytes()).hexdigest() == expected
    terminal = json.loads((destination / 'terminal.json').read_bytes())
    assert terminal['records_retained'] == 1 and terminal['measurement_complete'] is False
    with pytest.raises(FileExistsError):
        ObserverNoticeJournal(destination, maximum_bytes=4096, trusted_uid=os.geteuid())
    assert (destination / 'notices.jsonl').read_bytes() == raw


def test_budget_failure_preserves_prefix_and_cannot_publish_complete_evidence(tmp_path):
    destination = tmp_path / 'session'
    journal = ObserverNoticeJournal(destination, maximum_bytes=32, trusted_uid=os.geteuid())
    journal.retain({'first': 1})
    with pytest.raises(ObserverNoticeStorageError):
        journal.retain({'oversized': 'x' * 100})
    journal.finish({'stop_reason': 'storage-failed'}, healthy=False)
    assert json.loads((destination / 'notices.jsonl.partial').read_bytes()) == {'first': 1}
    assert not (destination / 'notices.jsonl').exists()
    terminal = json.loads((destination / 'terminal.json').read_bytes())
    assert terminal['measurement_complete'] is False
    assert terminal['raw_journal_finalized'] is False


def test_symlink_evidence_parent_is_rejected_without_touching_target(tmp_path):
    outside = tmp_path / 'outside'
    outside.mkdir()
    alias = tmp_path / 'alias'
    alias.symlink_to(outside, target_is_directory=True)
    with pytest.raises((ObserverNoticeStorageError, OSError)):
        ObserverNoticeJournal(alias / 'session', maximum_bytes=4096, trusted_uid=os.geteuid())
    assert list(outside.iterdir()) == []


def test_changed_journal_is_rejected_instead_of_resealed(tmp_path):
    destination = tmp_path / 'session'
    journal = ObserverNoticeJournal(destination, maximum_bytes=4096, trusted_uid=os.geteuid())
    journal.retain({'first': 1})
    with (destination / 'notices.jsonl.partial').open('ab') as stream:
        stream.write(b'foreign-write\n')
    try:
        with pytest.raises(ObserverNoticeStorageError):
            journal.retain({'second': 2})
    finally:
        journal.close()


LINUX_CREDENTIALS = hasattr(socket, 'SO_PASSCRED') and hasattr(socket, 'SCM_CREDENTIALS')
ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.skipif(not LINUX_CREDENTIALS, reason='real observer service requires Linux credentials')
def test_real_observer_process_collects_hooks_without_controlling_work(hook_caller, tmp_path):
    with tempfile.TemporaryDirectory(prefix='aos-') as directory:
        endpoint = str(Path(directory) / 's')
        destination = tmp_path / 'capture'
        script = '''
import os,sys
from pathlib import Path
from src.ambit.slurm_observer_service import run_slurm_observer_service
run_slurm_observer_service(Path(sys.argv[1]), Path(sys.argv[2]), maximum_bytes=1048576,
    trusted_uid=os.geteuid(), maximum_seconds=2,
    on_ready=lambda: print('ready', flush=True))
'''
        process = subprocess.Popen([sys.executable, '-c', script, endpoint, str(destination)],
                                   cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            assert select.select([process.stdout], [], [], 5)[0], 'observer did not become ready'
            assert process.stdout.readline() == b'ready\n'
            work = tmp_path / 'work'
            call_hooks(hook_caller, endpoint, work)
            stdout, stderr = process.communicate(timeout=8)
            assert process.returncode == 0, (stdout, stderr)
            records = [json.loads(line) for line in (destination / 'notices.jsonl').read_bytes().splitlines()]
            assert len(records) == 5
            assert records[2]['notice']['argv_hex'][0] == b'/bin/sh'.hex()
            assert work.read_bytes() == b'actual-work-result\n'
            assert not Path(endpoint).exists()
            terminal = json.loads((destination / 'terminal.json').read_bytes())
            assert terminal['counts']['retained'] == 5
            assert terminal['measurement_complete'] is False
        finally:
            if process.poll() is None:
                process.kill()  # Own test observer only, never workload cleanup.
                process.communicate(timeout=5)
