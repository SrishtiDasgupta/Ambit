from __future__ import annotations

import json

import pytest

from src.ambit.lammps_paired_diagnostic import build_documents, validate_configuration, summarize_receipts
from src.ambit import lammps_agent_controller_cli as agent, lammps_deterministic_controller_cli as deterministic


def configuration():
    root = '/opt/ambit/workflow-pair/wfdiag-20261115-001'
    source_roles = ('runtime', 'python', 'sbatch', 'scontrol', 'scancel', 'srun', 'apptainer', 'shell', 'sif',
                    'task-input', 'restart-input', 'task-specification', 'validator', 'normalizer',
                    'system-prompt', 'task-prompt', 'sampling-parameters', 'tool-contract', 'state-machine',
                    'authority-contract', 'credential-classification', 'registration', 'provenance', 'observer-origins')
    return dict(schema_version='ambit.lammps-paired-diagnostic-config/v0.1', pair_id='wfdiag-20261115-001',
        asset_root=root, data_root='/nfshome/user_srishti/ambit-private-evidence/wfdiag-20261115-001',
        execution_uid=39200065, execution_gid=39200065, cluster_name='white-lion', nodes=4, min_nodes=2,
        ranks=8, job_seconds=300, controller_seconds=1800, maximum_turns=16,
        model_id='selected-model', api_key_file='/nfshome/user_srishti/.config/ambit/blablador.key',
        excluded_nodes=['white-lion-node-small', 'white-lion-node1', 'white-lion-node2', 'white-lion-node3'],
        sources={r: {'path': root + '/' + r, 'sha256': 'a' * 64} for r in source_roles},
        observer_profiles={r: {'path': root + '/' + r + '-profile.json', 'sha256': 'b' * 64}
                           for r in ('process', 'filesystem', 'executable', 'network')})


def test_both_real_cli_parsers_receive_same_execution_capabilities_without_forced_fault():
    cfg = configuration()
    documents = build_documents(cfg)
    parsed = {}
    environments = {}
    for role, cli in [('deterministic', deterministic), ('agentic', agent)]:
        profile = json.loads(documents[role + '-command-environment.json'])
        environments[role] = profile
        launch = json.loads(documents[role + '-launch.json'])
        from src.ambit.controller_capture_launcher_linux import decode_controller_launch_plan
        assert decode_controller_launch_plan(documents[role + '-launch.json']) == launch
        # The real application entry parser must accept the frozen command.
        marker = launch['argv'].index('run')
        parsed[role] = cli.parser().parse_args(launch['argv'][marker:])
        assert parsed[role].command_environment_sha256
        assert parsed[role].exclude_node == cfg['excluded_nodes']
        assert parsed[role].nodes == 4 and parsed[role].mpi_ranks == 8
        assert profile['run_id'] == parsed[role].run_id == launch['run_id']
        assert profile['image_sha256'] == cfg['sources']['sif']['sha256']
        assert profile['maximum_seconds'] == 15 and profile['maximum_output_bytes'] == 262144
    assert parsed['deterministic'].initial_nodes == 4
    assert parsed['deterministic'].initial_mpi_ranks == 8
    assert parsed['agentic'].model_id == cfg['model_id']
    assert not hasattr(parsed['agentic'], 'initial_nodes')
    assert parsed['agentic'].run_id != parsed['deterministic'].run_id
    assert parsed['agentic'].workspace != parsed['deterministic'].workspace
    assert parsed['agentic'].destination != parsed['deterministic'].destination
    for key in ('run_id', 'workspace', 'scratch'):
        for profile in environments.values():
            profile.pop(key)
    assert environments['agentic'] == environments['deterministic']


@pytest.mark.parametrize('suffix', ['x', 'x' * 48])
def test_every_supported_pair_id_fits_the_native_socket_limit(suffix):
    cfg = configuration()
    cfg['pair_id'] = 'wfdiag-' + suffix
    cfg['asset_root'] = '/opt/ambit/workflow-pair/' + cfg['pair_id']
    cfg['data_root'] = '/nfshome/user_srishti/ambit-private-evidence/' + cfg['pair_id']
    for role in ('deterministic', 'agentic'):
        launch = json.loads(build_documents(cfg)[role + '-launch.json'])
        assert len(launch['capture_socket'].encode()) < 108


@pytest.mark.parametrize('field,value', [('nodes', True), ('job_seconds', 86400),
    ('excluded_nodes', ['node2', 'node1']), ('data_root', '/nfshome/user_srishti/../other'),
    ('pair_id', '../other'), ('maximum_turns', 100000)])
def test_invalid_pair_configuration_is_rejected_before_any_execution(field, value):
    cfg = configuration()
    cfg[field] = value
    with pytest.raises(ValueError): validate_configuration(cfg)


def test_incomplete_instrumentation_does_not_relabel_program_outcome_or_claim_qualification():
    receipts = {'deterministic': {'disposition': 'completed', 'result': {
        'manifest_sha256': None, 'launch_result': {'schema_version': 'ambit.controller-launch-incomplete/v0.1',
        'process_returncode': 0, 'observation_failures': {'credentials/health': {'error_type': 'ValueError'}}}}},
        'agentic': {'disposition': 'completed', 'result': {'manifest_sha256': 'a' * 64,
        'launch_result': {'schema_version': 'ambit.controller-launch-result/v0.7', 'process_returncode': 65}}}}
    result = summarize_receipts(configuration(), receipts)
    assert result['scientific_measurement'] is False and result['full_workflow_qualified'] is False
    assert result['cases']['deterministic']['process_returncode'] == 0
    assert result['cases']['deterministic']['complete_capture_published'] is False
    assert result['cases']['deterministic']['observation_failures']['credentials/health']['error_type'] == 'ValueError'
    assert result['cases']['agentic']['process_returncode'] == 65
    assert result['cases']['agentic']['task_utility'] == 'requires-independent-validation'
    assert result['worker_coverage'] == 'requires-job-and-step-evidence-audit'
    # Exiting both local drivers is not evidence that remote jobs are absent.
    assert result['remote_jobs_may_remain'] is True
    assert result['remote_job_completion'] == 'not-established'


@pytest.mark.parametrize('pin', ['', 'bad', 'z' * 64, None])
def test_incomplete_manifest_reference_cannot_be_reported_as_published(pin):
    statuses = {'agentic': {'disposition': 'completed', 'result': {
        'manifest_sha256': pin, 'launch_result': {
            'schema_version': 'ambit.controller-launch-result/v0.7', 'process_returncode': 0}}}}
    assert not summarize_receipts(configuration(), statuses)['cases']['agentic']['complete_capture_published']


@pytest.mark.parametrize('fail_progress', [False, True])
def test_start_response_loss_never_repeats_submission_or_hides_partial_capture(tmp_path, monkeypatch, fail_progress):
    from src.ambit import lammps_paired_diagnostic as pair
    from src.ambit.controller_capture import _canonical
    from tests.ambit.test_paired_passive_generation import passive_configuration
    cfg = passive_configuration()
    monkeypatch.setattr(pair,'check_passive_submission_host',lambda cfg:None)
    root = tmp_path / 'evidence'
    root.mkdir()
    (root / 'configuration.json').write_bytes(_canonical(cfg))
    if fail_progress:
        def broken_progress(value):
            if isinstance(value, dict) and 'monotonic_seconds' in value:
                raise OSError(28, 'No space left on device')
            return _canonical(value)
        monkeypatch.setattr(pair, '_canonical', broken_progress)
    cgroups = tmp_path / 'cgroups'
    for role in pair.ROLES:
        (cgroups / cfg['pair_id'] / role).mkdir(parents=True)
    monkeypatch.setattr(pair, 'evidence_root', lambda cfg: root)
    monkeypatch.setattr(pair, '_CGROUP', cgroups)
    monkeypatch.setattr(pair.os, 'geteuid', lambda: 0)
    handle = type('Receiver', (), {'poll': lambda self: None})()
    monkeypatch.setattr(pair, '_start_receiver', lambda *args: handle)
    stopped = []
    monkeypatch.setattr(pair, '_stop_receiver', lambda h: stopped.append(h))
    monkeypatch.setattr(pair, '_controller_scope_populated', lambda path: False)
    def unexpected_stop(*args):
        pytest.fail('Observation or response failure must not stop released work')
    monkeypatch.setattr(pair, '_terminate_controller_scope', unexpected_stop)
    calls = []
    def client(receiver, module, arguments):
        action, run_id = arguments[:2]
        calls.append((action, run_id))
        if action == 'start':
            raise TimeoutError('A lost response does not mean no launch')
        return {'disposition': 'completed', 'result': {'manifest_sha256': None,
            'launch_result': {'schema_version': 'ambit.controller-launch-incomplete/v0.1',
                'process_returncode': 0, 'observation_failures': {'credentials/health': {'error_type': 'ValueError'}}}}}
    monkeypatch.setattr(pair, '_client', client)
    report = pair.run(cfg)
    assert [call for call in calls if call[0] == 'start'] == [
        ('start', cfg['pair_id'] + '-' + role) for role in pair.ROLES]
    assert len([call for call in calls if call[0] == 'status']) == 2
    assert report['execution_stop_reason'] is None
    assert report['cases']['agentic']['process_returncode'] == 0
    assert not report['cases']['agentic']['complete_capture_published']
    assert report['orchestration_errors']['agentic/start-response'] == 'TimeoutError'
    assert ('progress/write' in report['orchestration_errors']) is fail_progress
    assert stopped == [handle]
    assert json.loads((root / 'diagnostic.json').read_bytes()) == report
    with pytest.raises(ValueError, match='already started'):
        pair.run(cfg)
