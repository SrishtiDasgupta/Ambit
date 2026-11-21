"""Separate entry points must freeze and check exactly one controller role."""
import json
from pathlib import Path

import pytest
import yaml
from jinja2.nativetypes import NativeEnvironment

ROOT = Path(__file__).resolve().parents[2]
DEPLOY = ROOT / 'deploy/ansible'


@pytest.mark.parametrize('role', ['agentic', 'deterministic'])
def test_separate_entry_points_guard_the_role_and_share_only_execution_machinery(role):
    for action, shared in [('diagnostic', 'lammps_paired_diagnostic_v02.yml'),
                           ('run', 'lammps_paired_run_v02.yml')]:
        wrapper = yaml.safe_load((DEPLOY / f'lammps_{role}_{action}_v01.yml').read_text())
        guard = wrapper[0]['tasks'][0]['ansible.builtin.assert']['that']
        assert f"ambit_workflow_roles == ['{role}']" in guard
        imported = wrapper[1]
        assert imported['import_playbook'] == shared
        assert imported['vars']['ambit_workflow_roles'] == [role]


@pytest.mark.parametrize('role', ['agentic', 'deterministic'])
@pytest.mark.parametrize('prepared', [False, True])
def test_frozen_single_role_configuration_passes_real_decoder_and_has_no_other_documents(role, prepared):
    from src.ambit.lammps_paired_diagnostic import (
        TOOL_ARGUMENT_VALIDATION_SCHEMA, build_documents, validate_configuration,
    )
    from tests.ambit.test_paired_passive_generation import passive_configuration
    cfg = passive_configuration()
    if prepared:
        names = ['starting-checkpoint', 'recent-checkpoint']
        if role == 'deterministic':
            names += ['continue-input', 'recent-input']
        cfg['sources'].update({
            name: {'path': f'/opt/ambit/fixtures/{name}', 'sha256': 'a' * 64} for name in names
        })
    plays = yaml.safe_load((DEPLOY / 'lammps_paired_diagnostic_v02.yml').read_text())
    expression = next(t['ansible.builtin.copy']['content'] for t in plays[1]['tasks']
                      if t.get('name') == 'Freeze the paired launch configuration')
    env = NativeEnvironment()
    env.filters['bool'] = bool  # Inputs in this rendering test are actual booleans.
    env.filters['to_json'] = lambda value, **kw: json.dumps(value, **kw)
    actual = env.from_string(expression).render(
        ambit_pair_id=cfg['pair_id'], pair_assets=cfg['asset_root'], pair_data=cfg['data_root'],
        pair_sources=cfg['sources'], pair_live_observers=cfg['observer_profiles'],
        pair_excluded=cfg['excluded_nodes'], ambit_pair_model_id=cfg['model_id'],
        ambit_pair_api_key_file=cfg['api_key_file'], ambit_workflow_roles=[role],
        pair_prepared_application=prepared, pair_restart_recovery=prepared,
        ambit_pair_time_bounded_testing=prepared)
    actual = actual if isinstance(actual, dict) else json.loads(actual)
    validate_configuration(actual)
    assert actual['workflow_roles'] == [role]
    assert actual['min_nodes'] == (4 if prepared else 2)
    documents = build_documents(actual)
    assert role + '-launch.json' in documents
    if prepared:
        assert actual['schema_version'] == TOOL_ARGUMENT_VALIDATION_SCHEMA
        assert json.loads(documents[role + '-tool-contract.json'])['contract_version'] == 'lammps-workflow-tools:0.19'
        fixture = next(item for item in plays[0]['vars']['pair_fixtures'] if item['name'] == 'task-prompt')
        prompt = env.from_string(fixture['source']).render(
            playbook_dir=str(DEPLOY), pair_prepared_application=True)
        assert Path(prompt).name == 'lammps_task_prompt_prepared_v04.txt'
        assert 'Use [] if nothing needs copying' in Path(prompt).read_text()
    other = 'deterministic' if role == 'agentic' else 'agentic'
    assert not any(name.startswith(other + '-') for name in documents)


def test_run_checks_selected_roles_against_already_pinned_configuration_before_release():
    plays = yaml.safe_load((DEPLOY / 'lammps_paired_run_v02.yml').read_text())
    tasks = plays[1]['tasks']
    check = next(i for i,t in enumerate(tasks) if t.get('name') == 'Require selected policies to match the pinned configuration')
    release = next(i for i,t in enumerate(tasks) if t.get('name') == 'Release once and retain evidence even if an outcome is unknown')
    assert check < release
    assertions = tasks[check]['ansible.builtin.assert']['that']
    assert any('workflow_roles' in clause and 'ambit_workflow_roles' in clause for clause in assertions)


def test_shared_checkpoint_pair_selects_the_neutral_task_prompt():
    plays = yaml.safe_load((DEPLOY / 'lammps_paired_diagnostic_v02.yml').read_text())
    fixture = next(entry for entry in plays[0]['vars']['pair_fixtures'] if entry['name'] == 'task-prompt')
    env = NativeEnvironment()
    env.filters['bool'] = bool
    prompt = Path(env.from_string(fixture['source']).render(
        playbook_dir=str(DEPLOY), pair_shared_checkpoint_template=True, pair_prepared_application=True,
    )).read_text()
    assert all(text in prompt for text in ('/inputs/continue-template.in', '/inputs/recompute.in',
                                           '-in /job/<staged-input> -log /work/log.lammps'))
    assert all(text not in prompt.lower() for text in ('corrupt', 'truncated', 'newest first', 'fallback'))


def test_sampling_override_is_limited_to_reviewed_files():
    plays = yaml.safe_load((DEPLOY / 'lammps_paired_diagnostic_v02.yml').read_text())
    requirements = plays[0]['tasks'][0]['ansible.builtin.assert']['that']
    assert any('ambit_pair_sampling_file' in item and
               'blablador_sampling_structured_v01.json' in item for item in requirements)
    fixtures = plays[0]['vars']['pair_fixtures']
    selected = next(item for item in fixtures if item['name'] == 'sampling-parameters')
    assert 'ambit_pair_sampling_file' in selected['source']
