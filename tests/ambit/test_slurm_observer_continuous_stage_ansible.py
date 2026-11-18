"""Render actual staging expressions for legacy and continuous candidates."""
from pathlib import Path
import hashlib
import re

import pytest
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


def test_capacity_uses_both_observed_copies_and_keeps_one_gib_headroom():
    play = yaml.safe_load(SOURCE.read_text())[0]
    task = next(t for t in play['tasks'] if t['name'] ==
        'Reserve two actual artifact copies plus one GiB of local staging headroom')
    expression = task['ansible.builtin.assert']['that'][0]
    evaluate = NativeEnvironment(undefined=StrictUndefined).compile_expression(expression)
    sizes = [12 * 1024 * 1024, 1048576, 262144]
    needed = 2 * sum(sizes) + 1073741824
    for available in (needed - 1, needed, needed + 1):
        assert bool(evaluate(observer_release_source_bytes=sum(sizes),
            observer_release_capacity={'stdout_lines': [str(available)]})) is (available > needed)
    assert needed < 2 * 1024**3


@pytest.mark.parametrize('duration', [None, 7200, 21600])
def test_recording_duration_default_and_override_reach_one_exact_cli_argument(duration):
    play=yaml.safe_load(SOURCE.read_text())[0]
    task=next(t for t in play['tasks'] if t['name']==
              'Stage and independently reread the immutable candidate without activation')
    context={'observer_release_incoming':'/var/lib/ambit/deployment/slurm-observer/fresh'}
    if duration is not None:
        context['observer_release_maximum_seconds']=duration
    argv=render(task['ansible.builtin.command']['argv'],context)
    assert argv.count('--maximum-seconds')==1
    assert argv[argv.index('--maximum-seconds')+1]==str(7200 if duration is None else duration)
    assert all(isinstance(argument,str) for argument in argv)


@pytest.mark.parametrize('duration', [True, False, 0, -1, 86401, '21600'])
def test_recording_duration_validation_does_not_silently_replace_invalid_explicit_values(duration):
    play=yaml.safe_load(SOURCE.read_text())[0]
    task=next(t for t in play['tasks'] if t['name']=='Require exact staging scope and closed explicit artifact overrides')
    conditions=[v for v in task['ansible.builtin.assert']['that']
                if 'observer_release_maximum_seconds' in v]
    assert len(conditions)==3
    environment=NativeEnvironment(undefined=StrictUndefined)
    assert not all(bool(environment.compile_expression(v)(observer_release_maximum_seconds=duration))
                   for v in conditions)


@pytest.mark.parametrize('size', [0, -1, 67108865])
def test_measured_size_does_not_weaken_the_existing_per_file_bound(size):
    play = yaml.safe_load(SOURCE.read_text())[0]
    task = next(t for t in play['tasks'] if t['name'] == 'Require nonempty bounded source artifacts before copying')
    environment = NativeEnvironment(undefined=StrictUndefined)
    context = {'item': {'stdout': str(size)}}
    assert not all(bool(environment.compile_expression(condition)(**context))
                   for condition in task['ansible.builtin.assert']['that'])


def test_stage_upgrade_requires_exact_prior_optional_stack_not_a_legacy_flag_override():
    play = yaml.safe_load(SOURCE.read_text())[0]
    task = next(t for t in play['tasks'] if t['name'] ==
        'Require a successful inventory of the reviewed existing AMBIT slot')
    environment = NativeEnvironment(undefined=StrictUndefined)
    environment.filters['hash'] = lambda value, algorithm: hashlib.new(algorithm, value.encode()).hexdigest()
    condition = next(value for value in task['ansible.builtin.assert']['that'] if 'reviewed_legacy_slot' in value)
    accept = environment.compile_expression(condition)
    stack = 'optional /opt/ambit/slurm-observer/' + 'a' * 64 + '/observer.so notice-socket=/run/ambit-slurm-observer/s\n'
    prior = {'plugstack': stack}
    inventory = {'plugstack': {'reviewed_legacy_slot': False,
                              'sha256': hashlib.sha256(stack.encode()).hexdigest(), 'uid': 0, 'mode': '0444'}}
    context = dict(observer_release_preflight=inventory, observer_release_previous_release=prior,
                   observer_release_previous_stage_id='obs-stage-known')
    assert accept(**context) is True
    assert accept(**dict(context, observer_release_previous_stage_id='')) is False
    changed = {'plugstack': dict(inventory['plugstack'], sha256='f' * 64)}
    assert accept(**dict(context, observer_release_preflight=changed)) is False
    changed_mode = {'plugstack': dict(inventory['plugstack'], mode='0644')}
    assert accept(**dict(context, observer_release_preflight=changed_mode)) is False
    legacy = {'plugstack': {'reviewed_legacy_slot': True}}
    assert accept(observer_release_preflight=legacy, observer_release_previous_stage_id='') is True


def test_previous_release_check_rejects_required_or_foreign_plugin_lines():
    play = yaml.safe_load(SOURCE.read_text())[0]
    task = next(t for t in play['tasks'] if t['name'] == 'Require the exact previous passive release recipe')
    evaluate = NativeEnvironment(undefined=StrictUndefined)
    evaluate.tests['match'] = lambda value, pattern: re.fullmatch(pattern, value) is not None
    release_id = 'a' * 64
    line = 'optional /opt/ambit/slurm-observer/' + release_id + '/observer.so notice-socket=/run/ambit-slurm-observer/s\n'
    prior = dict(schema_version='ambit.slurm-observer-release/v0.2', release_id=release_id,
                 activation='disabled', plugstack=line)
    for candidate, valid in ((prior, True), (dict(prior, plugstack=line.replace('optional ', 'required ')), False),
                              (dict(prior, plugstack=line + 'optional /tmp/foreign.so\n'), False)):
        assert all(bool(evaluate.compile_expression(condition)(observer_release_previous_release=candidate))
                   for condition in task['ansible.builtin.assert']['that']) is valid
