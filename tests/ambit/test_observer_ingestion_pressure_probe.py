"""Pressure-probe contracts and actual portable diagnostic load execution."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


SOURCE = Path(__file__).resolve().parents[2] / 'deploy/ansible/files/observer_ingestion_pressure_v01.py'
spec = importlib.util.spec_from_file_location('ingestion_pressure_probe', SOURCE)
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


@pytest.mark.parametrize('parents', [('/', '/archive'), ('/local', '/local/archive'),
    ('/archive/local', '/archive'), ('/local/../elsewhere', '/archive')])
def test_probe_refuses_ambiguous_or_overlapping_storage_before_native_work(parents):
    with pytest.raises(ValueError):
        probe.validate_request(dict(probe_id='obs-pressure-fixture',
            output_parent=parents[0], archive_parent=parents[1], profile={}))


def test_probe_preserves_loss_and_never_promotes_diagnostic_to_measurement():
    cases = [dict(case=name, native_terminal={'ring_reservation_failures': index})
        for index, name in enumerate(probe.CASES)]
    result = probe.summarize(cases)
    assert [case['native_terminal']['ring_reservation_failures'] for case in result['cases']] == [0, 1, 2]
    assert result['scientific_measurement'] is False
    assert result['full_workflow_qualified'] is False
    assert result['original_capture_loss_cause_established'] is False
    assert result['workflow_jobs_submitted'] == 0
    with pytest.raises(ValueError, match='incomplete or reordered'):
        probe.summarize(cases[::-1])


def test_real_load_attempts_only_its_declared_file_after_own_scope_registration(tmp_path):
    # A regular-file stand-in checks worker bootstrap, not real cgroup isolation.
    (tmp_path / 'cgroup.procs').write_text('')
    target = tmp_path / 'fixture'
    target.write_bytes(b'fixed bytes')
    result = subprocess.run([sys.executable, '-I', '-S', '-c', probe.WORKER,
        str(tmp_path), str(target), '64'], capture_output=True, timeout=5)
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report['opens'] == 64 and report['elapsed_nanoseconds'] > 0
    assert (tmp_path / 'cgroup.procs').read_text() == str(report['pid'])
    assert target.read_bytes() == b'fixed bytes'


def test_load_fails_before_opening_if_scope_registration_is_unavailable(tmp_path):
    target = tmp_path / 'fixture'
    target.write_bytes(b'fixed bytes')
    result = subprocess.run([sys.executable, '-I', '-S', '-c', probe.WORKER,
        str(tmp_path / 'absent-cgroup'), str(target), '64'], capture_output=True, timeout=5)
    assert result.returncode != 0 and not result.stdout
    assert target.read_bytes() == b'fixed bytes'


def test_closed_case_manifest_binds_original_raw_bytes_and_refuses_reseal(tmp_path):
    import hashlib
    (tmp_path / 'raw').write_bytes(b'\x00\xff\x00')
    (tmp_path / 'metadata').write_text('retained diagnostic\n')
    pin = probe.seal_case(tmp_path)
    manifest = (tmp_path / 'SHA256SUMS').read_bytes()
    assert hashlib.sha256(manifest).hexdigest() == pin
    for line in manifest.decode().splitlines():
        digest, name = line.split('  ', 1)
        assert hashlib.sha256((tmp_path / name).read_bytes()).hexdigest() == digest
        assert (tmp_path / name).stat().st_mode & 0o777 == 0o400
    with pytest.raises(FileExistsError):
        probe.seal_case(tmp_path)


@pytest.mark.parametrize('response,expected_error', [
    ('printf "ambit-cgroup-id-v0.1 7341\\n"', False),
    ('printf "7341\\n"', True),
    ('printf "ambit-cgroup-id-v0.1 7341\\n"; printf "warning\\n" >&2', True),
    ('exit 2', True),
])
def test_pressure_owner_uses_real_cgroup_probe_cli_and_refuses_bad_identity(tmp_path, response, expected_error):
    import shlex
    from src.ambit.filesystem_channel_runtime import FilesystemChannelRuntimeError
    target = tmp_path / 'private group'
    executable = tmp_path / 'probe'
    executable.write_text('#!/bin/sh\n'
        '[ "$#" -eq 2 ] || exit 2\n'
        '[ "$1" = "--cgroup" ] || exit 2\n'
        '[ "$2" = ' + shlex.quote(str(target)) + ' ] || exit 2\n' + response + '\n')
    executable.chmod(0o500)
    if expected_error:
        with pytest.raises(FilesystemChannelRuntimeError):
            probe.read_cgroup_identity(executable, target)
    else:
        assert probe.read_cgroup_identity(executable, target) == 7341
