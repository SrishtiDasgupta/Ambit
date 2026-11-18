"""Pair preparation declares experiments; it never authorizes Slurm launches."""
from datetime import datetime,timezone
from pathlib import Path

import pytest

from src.ambit import lammps_paired_diagnostic as pair
from tests.ambit.test_lammps_paired_diagnostic import configuration


def passive_configuration():
    old=configuration(); sources=dict(old['sources']); sources.pop('registration')
    sources['passive-hook']={'path':'/opt/ambit/slurm-observer/'+ 'a'*64 +'/observer.so','sha256':'b'*64}
    return dict(old,schema_version='ambit.lammps-paired-diagnostic-config/v0.2',sources=sources)


def test_new_pair_uses_identical_capabilities_without_installed_registration_binary():
    cfg=passive_configuration(); pair.validate_configuration(cfg)
    documents=pair.build_documents(cfg)
    assert set(documents)=={'deterministic-launch.json','agentic-launch.json',
        'deterministic-command-environment.json','agentic-command-environment.json'}
    assert 'registration' not in cfg['sources']
    for value in documents.values():
        assert b'register-run' not in value and b'--ambit-' not in value
        assert cfg['sources']['passive-hook']['path'].encode() not in value


def test_metadata_plans_are_intent_only_without_workload_executable_allowlists():
    cfg=passive_configuration()
    now=datetime(2026,11,17,12,0,tzinfo=timezone.utc)
    plans=pair.observation_run_plans(cfg,now=now)
    assert len(plans)==2 and plans[0].run_id!=plans[1].run_id
    for plan in plans:
        assert plan.created_at_utc==now and (plan.expires_at_utc-now).total_seconds()==7200
        assert plan.execution_uid==cfg['execution_uid']
        assert plan.schema_version=='ambit.production-native-run-plan/v0.3'
        assert plan.workload_image_sha256 is None and plan.workload_command_argv_sha256s is None
        assert plan.apptainer_executable_sha256s is None
        assert len(plan.attempts)==2


def test_legacy_pair_cannot_be_started_or_prepared_with_the_new_live_path(monkeypatch):
    calls=[]
    monkeypatch.setattr(pair.os,'geteuid',lambda:0)
    monkeypatch.setattr(pair,'_trusted_file',lambda *a,**k:calls.append(a))
    with pytest.raises(ValueError,match='passive.*generation'): pair.prepare(configuration())
    with pytest.raises(ValueError,match='passive.*generation'): pair.run(configuration())
    assert calls==[]


def test_new_pair_cannot_silently_reintroduce_registration_source():
    cfg=passive_configuration(); cfg['sources']['registration']={'path':'/old/service','sha256':'a'*64}
    with pytest.raises(ValueError): pair.validate_configuration(cfg)


@pytest.mark.parametrize('continuous,recording_mode', [
    (False, None), (True, None), (True, 'synchronous-v0.1'), (True, 'native-async-v0.1'),
])
def test_controller_profiles_use_exact_reviewed_release_and_real_decoders(continuous, recording_mode):
    import json
    from src.ambit.slurm_observer_release import ARTIFACTS, build_release
    from src.ambit.controller_process_capture import decode_controller_process_profile
    from src.ambit.controller_filesystem_capture import decode_controller_filesystem_profile
    from src.ambit.controller_passive_executable_capture import decode_passive_executable_profile
    from src.ambit.controller_network_capture import _configuration
    from src.ambit.controller_capture import _canonical
    options = {}
    if continuous:
        options = dict(storage_policy=dict(spool='/var/lib/ambit/spool', archive='/nfshome/observer-archive',
            workers=2, segment_bytes=16777216, segment_seconds=30, minimum_free_bytes=1073741824,
            delivery_grace_seconds=30, worker_stop_seconds=5), filesystem_ring_capacity_bytes=4194304)
    if recording_mode is not None:
        options['recording_policy'] = dict(schema_version='ambit.observer-recording-policy/v0.1',
            cpu_affinity=list(range(2, 16)), filesystem_output_mode=recording_mode,
            filesystem_prefetch_bytes=0 if recording_mode == 'native-async-v0.1' else 16777216)
    release = build_release({role: f'{i:064x}' for i, role in enumerate(ARTIFACTS, 1)}, **options)
    profiles = pair.controller_profiles_from_release(release)
    assert set(profiles) == {'process', 'filesystem', 'executable', 'network'}
    for role, decoder in [('process', decode_controller_process_profile),
                          ('filesystem', decode_controller_filesystem_profile),
                          ('executable', decode_passive_executable_profile)]:
        assert decoder(_canonical(profiles[role])) == profiles[role]
    network = _configuration(profiles['network'], run_id='trial-one', cluster='white-lion',
        launch_sha='a'*64, cgroup=Path('/sys/fs/cgroup/test'), cgroup_id=42)
    assert network['target_cgroup_id'] == 42
    native = release['capture_profile']
    assert profiles['process']['collector'] == native['process_collector']
    assert profiles['filesystem']['bpf_object_sha256'] == native['filesystem_bpf_sha256']
    assert profiles['executable']['successful_exec_collector_sha256'] == native['successful_exec_collector_sha256']
    for profile in profiles.values():
        text = json.dumps(profile)
        assert 'handoff' not in text and 'fanotify' not in text and 'register-run' not in text
        assert 'recording_policy' not in profile and 'cpu_affinity' not in profile
    if continuous:
        # These are compatibility inputs for passive launcher validation, not
        # configuration commands for the independently armed whole-host sensor.
        assert profiles['filesystem']['ring_capacity_bytes'] == 262144
        assert native['filesystem_ring_capacity_bytes'] == 4194304
        import copy
        changed = copy.deepcopy(release)
        changed['capture_profile']['filesystem_ring_capacity_bytes'] = 262144
        with pytest.raises(ValueError, match='release'):
            pair.controller_profiles_from_release(changed)
    if recording_mode is not None:
        changed = copy.deepcopy(release)
        changed['capture_profile']['recording_policy']['cpu_affinity'] = [0, 1]
        with pytest.raises(ValueError, match='release'):
            pair.controller_profiles_from_release(changed)


@pytest.mark.parametrize('field', ['release_id', 'plugstack', 'capture_profile'])
def test_controller_profiles_refuse_resealed_inconsistent_release_recipe(field):
    from src.ambit.slurm_observer_release import ARTIFACTS, build_release
    release = build_release(dict.fromkeys(ARTIFACTS, 'a'*64))
    release[field] = {} if field == 'capture_profile' else 'changed'
    with pytest.raises(ValueError, match='release'):
        pair.controller_profiles_from_release(release)
