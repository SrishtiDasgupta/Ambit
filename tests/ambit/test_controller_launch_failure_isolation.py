from __future__ import annotations

import json
import os
import stat

import pytest

from src.ambit import controller_capture_launcher_linux as module
from tests.ambit.test_controller_process_launch import setup_launch


@pytest.mark.parametrize('source', ['filesystem', 'executable', 'network'])
def test_health_failure_after_release_does_not_terminate_child(tmp_path, monkeypatch, source):
    events, options = setup_launch(tmp_path, monkeypatch, returncode=7)
    original = getattr(module, 'activate_controller_' + source + '_capture')
    def activate(**kwargs):
        session = original(**kwargs)
        health = session.require_live
        checks = 0
        def check():
            nonlocal checks
            checks += 1
            if checks >= 3:
                raise OSError('observer failed after enrollment')
            return health()
        # The first two checks cover readiness and enrollment; only subsequent
        # checks fail, after the release frame has been sent.
        session.require_live = check
        return session
    monkeypatch.setattr(module, 'activate_controller_' + source + '_capture', activate)
    receipt = module.launch_controller(**options)
    report = receipt['launch_result']
    assert report['process_returncode'] == 7
    assert report['observation_complete'] is False
    assert source + '/health' in report['observation_failures']
    assert 'terminate-child' not in events and 'terminate-scope' not in events
    assert 'release' in events and 'reap' in events
    assert json.loads((tmp_path / 'output/task-exit.json').read_text())['process_returncode'] == 7
    assert not (tmp_path / 'output/SHA256SUMS').exists()


@pytest.mark.parametrize('member', ['task-exit.json', 'launch-result.json', 'SHA256SUMS'])
def test_evidence_write_failure_preserves_actual_returned_task_outcome(tmp_path, monkeypatch, member):
    events, options = setup_launch(tmp_path, monkeypatch, returncode=7)
    store = options['store']
    original = store._write
    def failed(path, payload, *args, **kwargs):
        if path == tmp_path / 'output' / member:
            raise OSError('evidence storage unavailable')
        return original(path, payload, *args, **kwargs)
    monkeypatch.setattr(store, '_write', failed)
    receipt = module.launch_controller(**options)
    assert receipt['launch_result']['process_returncode'] == 7
    assert receipt['launch_result']['observation_complete'] is False
    assert 'terminate-child' not in events and 'terminate-scope' not in events
    assert not (tmp_path / 'output/SHA256SUMS').exists()


def test_failed_final_sync_retains_manifest_under_incomplete_name(tmp_path, monkeypatch):
    events, options = setup_launch(tmp_path, monkeypatch, returncode=7)
    original = options['store']._sync_directories
    def failed_sync(*directories):
        if directories == (tmp_path / 'output', tmp_path):
            raise OSError('directory sync failed after manifest write')
        return original(*directories)
    monkeypatch.setattr(options['store'], '_sync_directories', failed_sync)
    receipt = module.launch_controller(**options)
    assert receipt['launch_result']['process_returncode'] == 7
    assert receipt['manifest_sha256'] is None
    assert not (tmp_path / 'output/SHA256SUMS').exists()
    assert (tmp_path / 'output/publication-manifest.incomplete').is_file()
    assert 'publication/seal' in receipt['launch_result']['observation_failures']
    assert 'terminate-child' not in events


def test_failed_source_finalization_does_not_skip_remaining_sources(tmp_path, monkeypatch):
    events, options = setup_launch(tmp_path, monkeypatch, network_finalization_failure=True)
    receipt = module.launch_controller(**options)
    assert receipt['launch_result']['process_returncode'] == 0
    assert 'network/finalize' in receipt['launch_result']['observation_failures']
    assert {'filesystem-drain', 'executable-drain', 'drain'} <= set(events)
    assert 'terminate-child' not in events and 'terminate-scope' not in events


def test_incomplete_credential_prefix_is_retained_without_promoting_capture(tmp_path, monkeypatch):
    events, options = setup_launch(tmp_path, monkeypatch, returncode=7)
    error = module.ControllerCredentialLifecycleIncompleteError({
        'snapshot_count': 2, 'annotation_count': 0,
        'complete': False, 'continuous_coverage': False,
    })
    def incomplete(**_):
        raise error
    monkeypatch.setattr(module, 'finalize_controller_credentials', incomplete)
    report = module.launch_controller(**options)['launch_result']
    assert report['process_returncode'] == 7
    assert report['observation_complete'] is False
    assert report['credential_capture'] is None
    assert report['credential_prefix_capture'] == error.prefix
    assert report['observation_failures']['credentials/finalize']['error_type'] == 'ControllerCredentialLifecycleIncompleteError'
    assert json.loads((tmp_path / 'output/credential-prefix.json').read_text()) == error.prefix
    assert not (tmp_path / 'output/SHA256SUMS').exists()
    assert 'terminate-child' not in events and 'terminate-scope' not in events


def test_cleanup_failure_cannot_hide_earlier_task_outcome(tmp_path, monkeypatch):
    events, options = setup_launch(tmp_path, monkeypatch, network_finalization_failure=True)
    activate = module.activate_controller_network_capture
    def failed_cleanup(**kwargs):
        session = activate(**kwargs)
        def abort(reason):
            raise OSError('collector cleanup unavailable')
        session.abort = abort
        return session
    monkeypatch.setattr(module, 'activate_controller_network_capture', failed_cleanup)
    receipt = module.launch_controller(**options)
    assert receipt['launch_result']['process_returncode'] == 0
    assert 'network/cleanup' in receipt['launch_result']['observation_failures']
    assert {'filesystem-drain', 'executable-drain', 'drain'} <= set(events)


def test_release_write_error_after_delivery_does_not_authorize_workload_kill(tmp_path, monkeypatch):
    events, options = setup_launch(tmp_path, monkeypatch, returncode=7)
    original = os.fdopen
    class Release:
        def __init__(self, stream): self.stream = stream
        def __enter__(self): return self
        def __exit__(self, *args): return self.stream.__exit__(*args)
        def write(self, payload):
            self.stream.write(payload)
            self.stream.flush()
            raise OSError('release write reported failure after delivery')
        def flush(self): self.stream.flush()
    def fdopen(descriptor, mode, *args, **kwargs):
        pipe = stat.S_ISFIFO(os.fstat(descriptor).st_mode)
        stream = original(descriptor, mode, *args, **kwargs)
        return Release(stream) if pipe and mode == 'wb' else stream
    monkeypatch.setattr(module.os, 'fdopen', fdopen)
    receipt = module.launch_controller(**options)
    assert receipt['launch_result']['process_returncode'] == 7
    assert 'launcher/after-release' in receipt['launch_result']['observation_failures']
    assert 'release' in events and 'reap' in events
    assert 'terminate-child' not in events and 'terminate-scope' not in events


def test_pre_release_cleanup_failure_does_not_hide_setup_rejection(tmp_path, monkeypatch):
    events, options = setup_launch(tmp_path, monkeypatch, enrollment_failure=True)
    original = module.activate_controller_network_capture
    def activate(**kwargs):
        session = original(**kwargs)
        def abort(reason):
            raise OSError('cleanup failed')
        session.abort = abort
        return session
    monkeypatch.setattr(module, 'activate_controller_network_capture', activate)
    with pytest.raises(ValueError, match='enrollment failed'):
        module.launch_controller(**options)
    assert 'release' not in events
    assert {'abort-executable', 'abort-filesystem', 'abort-capture'} <= set(events)
