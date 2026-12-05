"""Candidate buffer selection must agree across launch, metadata and replay."""
import json
import os
from pathlib import Path

import pytest

from src.ambit.filesystem_channel_runtime import FilesystemChannelRuntimeConfiguration, FilesystemChannelRuntimeError
from src.ambit.slurm_observer_capture import collector_commands
from tests.ambit.test_slurm_observer_continuous_capture import continuous_profile, decode, executable_sources
from tests.ambit.test_slurm_observer_capture import profile, run_fixture_capture


def test_candidate_ring_is_explicit_and_legacy_profiles_are_unchanged(tmp_path):
    value = continuous_profile(tmp_path)
    assert 'filesystem_ring_capacity_bytes' not in decode(value)
    assert collector_commands(value, {'session_id': 'buffer-test', 'source_host': 'host',
        'boot_id': 'boot', 'producer_instance_id': 'producer', 'target_cgroup_id': 123}, tmp_path, 3)['filesystem'][5] == '262144'
    value['filesystem_ring_capacity_bytes'] = 4194304
    assert decode(value) == value
    assert collector_commands(value, {'session_id': 'buffer-test', 'source_host': 'host',
        'boot_id': 'boot', 'producer_instance_id': 'producer', 'target_cgroup_id': 123}, tmp_path, 3)['filesystem'][5] == '4194304'
    legacy = dict(value, schema_version='ambit.slurm-observer-capture-profile/v0.3', maximum_output_bytes=1024)
    del legacy['storage']
    with pytest.raises(ValueError):
        decode(legacy)


@pytest.mark.parametrize('capacity', [True, 4194304.0, '4194304', 0, 262145, 8388608])
def test_candidate_ring_refuses_unreviewed_or_ambiguous_settings(tmp_path, capacity):
    value = continuous_profile(tmp_path)
    value['filesystem_ring_capacity_bytes'] = capacity
    with pytest.raises(ValueError, match='filesystem.*ring'):
        decode(value)


def test_standalone_runtime_does_not_promote_candidate_to_qualified(tmp_path):
    value = profile(tmp_path)
    config = FilesystemChannelRuntimeConfiguration(run_id='buffer-test', output_directory=tmp_path,
        cluster_name=value['cluster_name'], target_cgroup=Path(value['capture_cgroup']),
        target_cgroup_id=123, collector=Path(value['filesystem_collector']),
        bpf_object=Path(value['filesystem_bpf']), ring_capacity_bytes=4194304)
    with pytest.raises(FilesystemChannelRuntimeError, match='qualified production setting'):
        config.validate()
    config.validate_observer_candidate()


def test_candidate_capture_records_actual_ring_in_context_and_provenance(tmp_path):
    value = executable_sources(tmp_path)
    value['filesystem_ring_capacity_bytes'] = 4194304
    value = decode(value)
    ready = []
    output = tmp_path / 'capture'
    result = run_fixture_capture(value, output, session_id='buffer-candidate', trusted_uid=os.geteuid(),
        on_ready=ready.append, stop_requested=lambda: bool(ready))
    assert result['setup_ready'] is True, result
    assert result['capture_lifecycle_complete'] is True, result
    context = json.loads((output / 'filesystem/context.jsonl').read_bytes())['payload']
    provenance = json.loads((output / 'filesystem/runtime-provenance.json').read_bytes())
    assert context['ring_buffer_capacity_bytes'] == 4194304
    assert provenance['configuration']['ring_capacity_bytes'] == 4194304
    assert json.loads((output / 'profile.json').read_bytes()) == value


def test_replay_refuses_context_ring_different_from_selected_candidate(tmp_path):
    from dataclasses import replace
    from src.ambit.observer_source_health import audit_native_sources
    from src.ambit.storage.jsonl_filesystem_sensor_records import decode_filesystem_sensor_record, encode_filesystem_sensor_record
    from tests.ambit.test_observer_source_health import sources
    selected, binding, terminal, payloads = sources(tmp_path)
    selected['filesystem_ring_capacity_bytes'] = 4194304
    result = audit_native_sources(selected, binding, terminal, payloads)
    assert result['sources']['filesystem']['status'] == 'invalid'
    context = decode_filesystem_sensor_record(payloads['filesystem/context.jsonl'])
    payloads['filesystem/context.jsonl'] = encode_filesystem_sensor_record(replace(context, ring_buffer_capacity_bytes=4194304))
    result = audit_native_sources(selected, binding, terminal, payloads)
    assert result['sources']['filesystem']['status'] == 'clean', result
    # More capacity never licenses a completeness claim when the kernel reports loss.
    native_terminal = json.loads(payloads['filesystem/collector-terminal.json'])
    native_terminal.update(kernel_operations_observed=2, syscall_entries_observed=2,
        syscall_exits_observed=2, ring_reservation_failures=1, disposition='detected-incomplete')
    payloads['filesystem/collector-terminal.json'] = (
        json.dumps(native_terminal, sort_keys=True, separators=(',', ':')) + '\n').encode()
    terminal['collector_exit_codes']['filesystem'] = 1
    result = audit_native_sources(selected, binding, terminal, payloads)
    assert result['sources']['filesystem']['status'] == 'incomplete', result
    assert result['all_sources_clean'] is False


@pytest.mark.parametrize('capacity', [64 << 20, 128 << 20])
def test_p3b_continuous_launch_preserves_large_ring(tmp_path, capacity):
    value = continuous_profile(tmp_path)
    value['filesystem_ring_capacity_bytes'] = capacity
    assert decode(value) == value
    binding = dict(session_id='p3b', source_host='host', boot_id='boot',
                   producer_instance_id='producer', target_cgroup_id=123)
    assert collector_commands(value, binding, tmp_path, 3)['filesystem'][5] == str(capacity)
