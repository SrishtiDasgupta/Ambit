"""Release identity binds storage policy without changing legacy recipes."""
import copy
import hashlib
import json
import os

import pytest

from src.ambit.slurm_observer_release import build_release, stage_release, verify_release
from tests.ambit.test_slurm_observer_release import inputs


def policy(tmp_path):
    return dict(spool=str(tmp_path / 'spool'), archive=str(tmp_path / 'archive'), workers=2,
        segment_bytes=16777216, segment_seconds=30, minimum_free_bytes=1073741824,
        delivery_grace_seconds=30, worker_stop_seconds=5)


def test_storage_policy_is_part_of_immutable_release_identity(tmp_path):
    incoming, parent, pins = inputs(tmp_path)
    selected = policy(tmp_path)
    legacy = build_release(pins)
    release = stage_release(incoming, parent, pins, storage_policy=selected, trusted_uid=os.geteuid())
    assert release['schema_version'] == 'ambit.slurm-observer-release/v0.2'
    assert release['capture_profile']['schema_version'].endswith('/v0.4')
    assert 'maximum_output_bytes' not in release['capture_profile']
    assert release['capture_profile']['storage'] == selected
    assert release['release_id'] != legacy['release_id']
    assert verify_release(parent / release['release_id'], trusted_uid=os.geteuid()) == release
    changed = dict(selected, workers=3)
    assert build_release(pins, storage_policy=changed)['release_id'] != release['release_id']
    assert build_release(pins) == legacy


def test_resealed_storage_substitution_is_not_accepted(tmp_path):
    incoming, parent, pins = inputs(tmp_path)
    release = stage_release(incoming, parent, pins, storage_policy=policy(tmp_path), trusted_uid=os.geteuid())
    root = parent / release['release_id']
    path = root / 'release.json'
    altered = copy.deepcopy(release)
    altered['capture_profile']['storage']['archive'] += '-different'
    path.chmod(0o600)
    path.write_text(json.dumps(altered, sort_keys=True, separators=(',', ':')) + '\n')
    path.chmod(0o444)
    with pytest.raises(ValueError, match='identity'):
        verify_release(root, trusted_uid=os.geteuid())


def test_unix_path_wire_selection_is_bound_to_the_release(tmp_path):
    from src.ambit.slurm_observer_capture import network_configuration

    incoming, parent, pins = inputs(tmp_path)
    selected = policy(tmp_path)
    legacy = build_release(pins, storage_policy=selected)
    candidate = stage_release(incoming, parent, pins, storage_policy=selected,
                             unix_socket_path_context=True, trusted_uid=os.geteuid())
    assert candidate['release_id'] != legacy['release_id']
    root = parent / candidate['release_id']
    assert verify_release(root, trusted_uid=os.geteuid()) == candidate
    assert network_configuration(candidate['capture_profile'], {'target_cgroup_id': 123})['unix_socket_path_context'] is True
    assert 'unix_socket_path_context' not in network_configuration(legacy['capture_profile'], {'target_cgroup_id': 123})
    with pytest.raises(ValueError, match='continuous'):
        build_release(pins, unix_socket_path_context=True)


def test_filesystem_scope_overrides_only_its_own_collector(tmp_path):
    from src.ambit.slurm_observer_capture import collector_commands

    incoming, parent, pins = inputs(tmp_path)
    selected = policy(tmp_path)
    path = '/sys/fs/cgroup/system.slice/slurmstepd.scope'
    legacy = build_release(pins, storage_policy=selected)
    candidate = stage_release(incoming, parent, pins, storage_policy=selected,
        filesystem_capture_cgroup=path, trusted_uid=os.geteuid())
    assert candidate['release_id'] != legacy['release_id']
    root = parent / candidate['release_id']
    assert verify_release(root, trusted_uid=os.geteuid()) == candidate
    profile = candidate['capture_profile']
    assert profile['capture_cgroup'] == '/sys/fs/cgroup'
    binding = dict(session_id='test', source_host='node', boot_id='boot', producer_instance_id='source',
                   target_cgroup_id=1, filesystem_target_cgroup_id=42)
    baseline_profile = {k: v for k, v in profile.items() if k != 'filesystem_capture_cgroup'}
    previous = collector_commands(baseline_profile, binding, tmp_path, 3)
    current = collector_commands(profile, binding, tmp_path, 3)
    assert current['filesystem'][2:5] == [path, '42', 'target-and-descendants']
    assert {k: v for k, v in current.items() if k != 'filesystem'} == {
        k: v for k, v in previous.items() if k != 'filesystem'}
    with pytest.raises(ValueError, match='filesystem.*cgroup'):
        collector_commands(profile, {k: v for k, v in binding.items() if k != 'filesystem_target_cgroup_id'}, tmp_path, 3)


@pytest.mark.parametrize('path', ['/tmp/session', '/sys/fs/cgroup', '/sys/fs/cgroup/../cgroup/run'])
def test_release_refuses_non_descendant_filesystem_scope(tmp_path, path):
    _, _, pins = inputs(tmp_path)
    with pytest.raises(ValueError, match='filesystem.*cgroup'):
        build_release(pins, storage_policy=policy(tmp_path), filesystem_capture_cgroup=path)


def test_filesystem_attribution_selection_is_immutable_and_launches_no_network_sources(tmp_path):
    from src.ambit.slurm_observer_capture import capture_channels, collector_commands

    incoming, parent, pins = inputs(tmp_path)
    storage = policy(tmp_path)
    selection = 'filesystem-attribution-v1'
    candidate = stage_release(incoming, parent, pins, storage_policy=storage,
        source_selection=selection, trusted_uid=os.geteuid())
    assert verify_release(parent / candidate['release_id'], trusted_uid=os.geteuid()) == candidate
    default = build_release(pins, storage_policy=storage)
    assert candidate['release_id'] != default['release_id']
    assert len(capture_channels(default['capture_profile'])) == 6
    binding = dict(session_id='test', source_host='node', boot_id='boot', producer_instance_id='source', target_cgroup_id=1)
    assert set(collector_commands(candidate['capture_profile'], binding, tmp_path, 3)) == {'process', 'success', 'filesystem'}
    with pytest.raises(ValueError, match='source selection'):
        build_release(pins, source_selection=selection)
    with pytest.raises(ValueError, match='source selection'):
        build_release(pins, storage_policy=storage, source_selection='unreviewed')


def test_explicit_buffer_changes_release_identity_and_survives_read_only_verification(tmp_path):
    incoming, parent, pins = inputs(tmp_path)
    selected = policy(tmp_path)
    old = build_release(pins, storage_policy=selected)
    candidate = stage_release(incoming, parent, pins, storage_policy=selected,
        filesystem_ring_capacity_bytes=4194304, trusted_uid=os.geteuid())
    assert candidate['release_id'] != old['release_id']
    assert candidate['capture_profile']['filesystem_ring_capacity_bytes'] == 4194304
    root = parent / candidate['release_id']
    before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in root.iterdir()}
    assert verify_release(root, trusted_uid=os.geteuid()) == candidate
    assert before == {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in root.iterdir()}
    assert build_release(pins, storage_policy=selected) == old
    assert 'filesystem_ring_capacity_bytes' not in old['capture_profile']
    altered = copy.deepcopy(candidate)
    altered['capture_profile']['filesystem_ring_capacity_bytes'] = 262144
    manifest = root / 'release.json'
    manifest.chmod(0o600)
    manifest.write_text(json.dumps(altered, sort_keys=True, separators=(',', ':'))+'\n')
    manifest.chmod(0o444)
    with pytest.raises(ValueError, match='identity'):
        verify_release(root, trusted_uid=os.geteuid())


@pytest.mark.parametrize('capacity', [True, 4194304.0, '4194304', 0, 8388608])
def test_release_refuses_unsupported_buffer_before_publication(tmp_path, capacity):
    incoming, parent, pins = inputs(tmp_path)
    with pytest.raises(ValueError, match='filesystem ring'):
        stage_release(incoming, parent, pins, storage_policy=policy(tmp_path),
            filesystem_ring_capacity_bytes=capacity, trusted_uid=os.geteuid())
    assert list(parent.iterdir()) == []


def test_legacy_release_cannot_select_continuous_buffer(tmp_path):
    _, _, pins = inputs(tmp_path)
    with pytest.raises(ValueError, match='continuous'):
        build_release(pins, filesystem_ring_capacity_bytes=4194304)


def test_burst_capacity_is_explicit_and_bound_to_the_release(tmp_path):
    incoming, parent, pins = inputs(tmp_path)
    candidate = stage_release(incoming, parent, pins, storage_policy=policy(tmp_path),
        filesystem_ring_capacity_bytes=16_777_216, trusted_uid=os.geteuid())
    assert verify_release(parent / candidate['release_id'], trusted_uid=os.geteuid()) == candidate
    assert candidate['capture_profile']['filesystem_ring_capacity_bytes'] == 16_777_216


def test_nfs_handle_profile_has_independent_release_identity(tmp_path):
    incoming,parent,pins=inputs(tmp_path)
    storage=policy(tmp_path)
    plain=build_release(pins,storage_policy=storage)
    release=stage_release(incoming,parent,pins,storage_policy=storage,nfs_handle_mount="/nfshome",
                          trusted_uid=os.geteuid())
    assert release["release_id"]!=plain["release_id"]
    assert verify_release(parent/release["release_id"],trusted_uid=os.geteuid())==release
    with pytest.raises(ValueError):
        build_release(pins,nfs_handle_mount="/nfshome")
