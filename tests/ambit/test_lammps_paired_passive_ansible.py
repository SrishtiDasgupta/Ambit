"""Check the deployable passive pair, including its real configuration expression."""
from pathlib import Path

import yaml
from jinja2.nativetypes import NativeEnvironment

PLAY = Path(__file__).resolve().parents[2] / 'deploy/ansible/lammps_paired_diagnostic_v02.yml'


def plays():
    return yaml.safe_load(PLAY.read_text())


def test_passive_deployment_has_no_retired_execution_authorization():
    text = PLAY.read_text()
    assert 'register-run' not in text
    assert 'pair_registration' not in text
    assert 'ambit_pair_registration' not in text
    assert 'ambit.lammps-paired-diagnostic-config/v0.2' in text
    assert 'verify_release' in text and 'require_optional_stack' in text
    assert 'controller_profiles_from_release' in text
    # Setup is an operator choice. The play must not activate/stop host recorders.
    assert 'slurm_observer_session_v01' not in text
    assert 'systemctl' not in text


def test_configuration_reaches_real_passive_decoder_with_no_legacy_fallback():
    import json
    from src.ambit import lammps_paired_diagnostic as pair
    from tests.ambit.test_paired_passive_generation import passive_configuration
    cfg = passive_configuration()
    tasks = plays()[1]['tasks']
    expression = next(t['ansible.builtin.copy']['content'] for t in tasks
                      if t['name'] == 'Freeze the paired launch configuration')
    env = NativeEnvironment()
    env.filters['bool'] = bool  # Inputs in this rendering test are actual booleans.
    env.filters['to_json'] = lambda value, **kwargs: json.dumps(value, **kwargs)
    rendered = env.from_string(expression).render(
        ambit_pair_id=cfg['pair_id'], pair_assets=cfg['asset_root'], pair_data=cfg['data_root'],
        pair_sources=cfg['sources'], pair_live_observers=cfg['observer_profiles'],
        pair_excluded=cfg['excluded_nodes'], ambit_pair_model_id=cfg['model_id'],
        ambit_pair_api_key_file=cfg['api_key_file'])
    actual = rendered if isinstance(rendered, dict) else json.loads(rendered)
    pair.validate_configuration(actual)
    assert actual == {**cfg, 'agent_interface': 'command-capable',
                      'development_provider_recovery': False}


def test_prepare_only_is_default_and_uncertain_launch_is_never_retried():
    _, second = plays()
    block = next(t for t in second['tasks'] if 'block' in t)
    commands = [t['ansible.builtin.command']['argv'] for t in block['block']
                if 'ansible.builtin.command' in t]
    pair_calls = [args for args in commands if 'src.ambit.lammps_paired_diagnostic' in args]
    assert len(pair_calls) == 1 and 'prepare' in pair_calls[0] and 'run' not in pair_calls[0]
    run_play = yaml.safe_load(PLAY.with_name('lammps_paired_run_v02.yml').read_text())[1]
    run_block = next(t for t in run_play['tasks'] if 'block' in t)
    launch = run_block['block'][0]
    assert 'until' not in launch and 'retries' not in launch
    assert launch['failed_when'] is False  # Preserve outcomes before assertions.
    assert block['always'] and run_block['always']
    assert any('hostvars[item].pair_observer_stop_argv' in str(t) for t in run_block['always'])


def test_nfs_staging_uses_root_runuser_stream_without_ansible_unprivileged_become():
    tasks = plays()[0]['tasks']
    assert all(t.get('become_user', 'root') != 'user_srishti' for t in tasks)
    stream = next(t for t in tasks if t['name'] == 'Stream exact source bytes into protected files')
    assert '/usr/sbin/runuser -u user_srishti -- /usr/bin/cat' in stream['ansible.builtin.shell']['cmd']
    identity = next(t for t in tasks if t['name'] == 'Require exact regular source bytes')
    assert 'item.checksum == item.pin' in identity['ansible.builtin.assert']['that']


def test_embedded_python_compiles_and_observer_stop_has_no_workload_controls():
    documents = plays() + yaml.safe_load(PLAY.with_name('lammps_paired_run_v02.yml').read_text())
    def visit(tasks):
        for task in tasks:
            for key in ('block', 'always', 'rescue'):
                yield from visit(task.get(key, []))
            yield task
    for play in documents:
        for task in visit(play['tasks']):
            args = task.get('ansible.builtin.command', {}).get('argv', [])
            if isinstance(args, list) and '-c' in args:
                code = args[args.index('-c')+1]
                if '{{' not in code:
                    compile(code, task['name'], 'exec')
    run = documents[-1]
    block = next(t for t in run['tasks'] if 'block' in t)
    assert block['always'][0]['name'] == 'Stop only owned observers after workflow orchestration ends'
    first = documents[-2]
    intent = next(t for t in first['tasks'] if 'pair_observer_stop_argv' in t.get('ansible.builtin.set_fact', {}))
    text = str(intent['ansible.builtin.set_fact']['pair_observer_stop_argv'])
    assert '"stop"' in text and 'scancel' not in text and 'kill' not in text
    binding = next(t for t in run['tasks'] if t['name'].startswith('Retain operator observation references'))
    assert 'not-established' in binding['ansible.builtin.copy']['content']
