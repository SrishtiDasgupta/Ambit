"""Render actual staging expressions for legacy and continuous candidates."""
from pathlib import Path

from jinja2 import StrictUndefined
from jinja2.nativetypes import NativeEnvironment
import yaml

from src.ambit.slurm_observer_release import ARTIFACTS


SOURCE = Path(__file__).resolve().parents[2] / 'deploy/ansible/slurm_observer_release_stage_v01.yml'


def render(expression, context):
    return NativeEnvironment(undefined=StrictUndefined).from_string(expression).render(**context)


def test_staging_requires_new_pipe_collectors_only_for_explicit_continuous_policy():
    play = yaml.safe_load(SOURCE.read_text())[0]
    for context in ({}, {'observer_release_storage_policy': {}}):
        retained = render(play['vars']['observer_release_retained_roles'], context)
        override = render(play['vars']['observer_release_override_roles'], context)
        assert len(set(retained + override)) == len(ARTIFACTS)
        assert set(retained + override) == set(ARTIFACTS)
        assert set(retained).isdisjoint(override)
        for role in ('process_collector', 'successful_exec_collector'):
            assert (role in override) == ('observer_release_storage_policy' in context)


def test_optional_policy_argv_is_one_pinned_argument_pair_without_legacy_fallback():
    play = yaml.safe_load(SOURCE.read_text())[0]
    task = next(t for t in play['tasks'] if t['name'] ==
        'Stage and independently reread the immutable candidate without activation')
    expression = task['ansible.builtin.command']['argv']
    base = {'observer_release_incoming': '/var/lib/ambit/deployment/slurm-observer/fresh'}
    legacy = render(expression, base)
    continuous = render(expression, dict(base, observer_release_storage_policy={},
        observer_release_policy_stat={'stat': {'checksum': 'a' * 64}}))
    assert continuous[:len(legacy)] == legacy
    assert '--storage-policy' not in legacy
    assert continuous[len(legacy):] == ['--storage-policy', base['observer_release_incoming'] + '/storage-policy.json',
        '--storage-policy-sha256', 'a' * 64]
    assert legacy[3] == '-c' and 'runpy.run_module' in legacy[4]
    assert all(isinstance(argument, str) for argument in continuous)
    candidate = render(expression, dict(base, observer_release_storage_policy={},
        observer_release_policy_stat={'stat': {'checksum': 'a' * 64}},
        observer_release_filesystem_ring_capacity_bytes=4194304))
    assert candidate == continuous + ['--filesystem-ring-capacity-bytes', '4194304']
    recording = render(expression, dict(base, observer_release_storage_policy={},
        observer_release_policy_stat={'stat': {'checksum': 'a' * 64}},
        observer_release_filesystem_ring_capacity_bytes=4194304,
        observer_release_recording_policy={},
        observer_release_recording_policy_stat={'stat': {'checksum': 'b' * 64}}))
    assert recording == candidate + ['--recording-policy',
        base['observer_release_incoming'] + '/recording-policy.json',
        '--recording-policy-sha256', 'b' * 64]
