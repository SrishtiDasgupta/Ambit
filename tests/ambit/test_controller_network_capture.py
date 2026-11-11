import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.ambit.controller_capture import _canonical
from tests.ambit.test_controller_capture_launcher import profile as launch_profile
from tests.ambit.test_network_dynamic_runtime import System, configuration


def fixture(tmp_path, monkeypatch):
    from src.ambit import controller_network_capture as module
    config = configuration()
    config['target_cgroup'] = '/sys/fs/cgroup/ambit/controller-neutral'
    profile = {key: config[key] for key in ('producers', 'dns_server_port', 'readiness_timeout_seconds', 'stop_timeout_seconds')}
    profile['schema_version'] = 'ambit.controller-network-capture-profile/v0.1'
    path = tmp_path / 'profile.json'
    path.write_bytes(_canonical(profile))
    launch = {**launch_profile(), 'schema_version': 'ambit.controller-launch-plan/v0.5',
        'run_id': config['run_id'], 'cgroup_directory': config['target_cgroup'],
        'output_directory': str(tmp_path),
        **{key: '/var/lib/' + key for key in ('filesystem_capture_profile', 'executable_capture_profile')},
        'filesystem_capture_profile_sha256': 'a' * 64, 'executable_capture_profile_sha256': 'b' * 64,
        'network_capture_profile': str(path), 'network_capture_profile_sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
    launch_path = tmp_path / 'launch.json'
    launch_path.write_bytes(_canonical(launch))
    store = SimpleNamespace(runtime_sha256='d' * 64, trusted_uid=os.getuid(),
        _read=lambda p: p.read_bytes(), _directory=lambda p: None,
        registry=SimpleNamespace(load=lambda run: SimpleNamespace(cluster_name=config['cluster_name'])))
    binding = dict(run_id=config['run_id'], source_host='node-a', boot_id='boot-a',
                   enrolled_boottime_ns=50, last_phase_boottime_ns=150)
    def enrolled(actual_store, run_id, **kwargs):
        assert actual_store is store and run_id == config['run_id']
        assert kwargs['target_cgroup'] == Path(config['target_cgroup'])
        assert kwargs['target_cgroup_id'] == 42
        assert kwargs['profile_sha256'] == launch['network_capture_profile_sha256']
        assert kwargs['launch_plan_sha256'] == hashlib.sha256(launch_path.read_bytes()).hexdigest()
        return dict(binding)
    monkeypatch.setattr(module, '_binding', enrolled)
    monkeypatch.setattr('src.ambit.network_dynamic_runtime._artifacts', lambda c: None)
    class Backend(System):
        def context(self, handle, config, started):
            original = super().context(handle, config, started)
            # Keep valid fixture boot identity; the binding below uses it too.
            binding['boot_id'] = original.boot_id
            binding['source_host'] = original.node_name
            return original
    options = dict(store=store, run_id=config['run_id'], profile_path=path,
        profile_sha256=launch['network_capture_profile_sha256'], launch_plan_path=launch_path,
        launch_plan_sha256=hashlib.sha256(launch_path.read_bytes()).hexdigest(),
        target_cgroup=Path(config['target_cgroup']), target_cgroup_id=42,
        output_directory=tmp_path / 'network-capture')
    return module, options, Backend(), binding


@pytest.mark.parametrize('loss', [False, True])
def test_network_capture_replays_actual_sources_and_enrollment(tmp_path, monkeypatch, loss):
    module, options, backend, binding = fixture(tmp_path, monkeypatch)
    backend.failed_dns = loss
    session = module.activate_controller_network_capture(**options, system=backend)
    session.require_enrollment()
    backend.clock = 300
    report = session.stop(controller_finished_boottime_ns=250)
    assert report['network_channel_clean'] is (not loss)
    assert not report['full_workflow_qualified']
    assert module.verify_controller_network_capture(store=options['store'], directory=session.root,
        expected_manifest_sha256=report['manifest_sha256']) == report
    binding['enrolled_boottime_ns'] = 0
    with pytest.raises(ValueError, match='binding|interval'):
        module.verify_controller_network_capture(store=options['store'], directory=session.root,
            expected_manifest_sha256=report['manifest_sha256'])


def test_enrollment_before_readiness_prevents_release(tmp_path, monkeypatch):
    module, options, backend, binding = fixture(tmp_path, monkeypatch)
    session = module.activate_controller_network_capture(**options, system=backend)
    binding['enrolled_boottime_ns'] = 0
    with pytest.raises(ValueError, match='readiness'):
        session.require_enrollment()
    session.abort('unreleased controller')
    assert not (session.root / 'SHA256SUMS').exists()
    assert len([a for a in backend.actions if a.startswith('wait:')]) == 3


def test_profile_substitution_fails_before_any_collector_starts(tmp_path, monkeypatch):
    module, options, backend, binding = fixture(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match='digest'):
        module.activate_controller_network_capture(**{**options, 'profile_sha256': '0' * 64}, system=backend)
    assert not backend.actions


def test_wrong_host_binding_cannot_seal_capture(tmp_path, monkeypatch):
    module, options, backend, binding = fixture(tmp_path, monkeypatch)
    session = module.activate_controller_network_capture(**options, system=backend)
    binding['source_host'] = 'another-host'
    backend.clock = 300
    with pytest.raises(ValueError, match='host'):
        session.stop(controller_finished_boottime_ns=250)
    assert not (session.root / 'SHA256SUMS').exists()
