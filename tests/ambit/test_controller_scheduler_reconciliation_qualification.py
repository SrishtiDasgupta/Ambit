from __future__ import annotations

from dataclasses import replace
import hashlib
import json
from pathlib import Path

import pytest
import yaml

from src.ambit import controller_scheduler_reconciliation_qualification as module
from src.ambit.storage.json_slurm_normalization import read_slurm_normalization_report
from tests.ambit.test_controller_capture_qualification import configuration
from tests.ambit.test_slurm_snapshot_reconciliation import live_job, live_step, accounting, final_job


def config():
    return {**configuration(), 'schema_version': module.CONFIG_SCHEMA,
        'scheduler_commands': {role: {'path': '/opt/ambit/qualification/' + role, 'sha256': '5' * 64}
            for role in ('sbatch', 'scontrol', 'scancel', 'sacct')}, 'partition': 'batch', 'wait_seconds': 90}


def test_configuration_is_closed_and_preserves_the_isolated_capture_epoch():
    assert module.validate_configuration(config()) == config()
    assert module.base_configuration(config()) == configuration()


@pytest.mark.parametrize('changes', [{'wait_seconds': True}, {'wait_seconds': 91}, {'wait_seconds': 0},
    {'partition': 'batch --nodes=20'}, {'scheduler_commands': {}}, {'extra': 1},
    {'schema_version': 'ambit.controller-scheduler-inventory-qualification-configuration/v0.1'}])
def test_configuration_refuses_unbounded_or_unpinned_selection(changes):
    with pytest.raises(ValueError):
        module.validate_configuration({**config(), **changes})


def test_submission_is_one_bounded_ordinary_slurm_job_without_node_name_selection():
    argv = module.command_argv(config(), 'submit', None)
    for argument in ('--parsable', '--nodes=1', '--ntasks=1', '--cpus-per-task=1', '--mem=128M',
                     '--time=00:04:00', '--export=NIL', '--chdir=/tmp', '--output=/dev/null', '--error=/dev/null'):
        assert argument in argv
    assert not any('nodelist' in value or 'white-lion-node' in value for value in argv)
    assert argv[-1] == '--wrap=/usr/bin/srun --nodes=1 --ntasks=1 /usr/bin/sleep 240'
    assert module.command_argv(config(), 'query', 123) == (config()['scheduler_commands']['scontrol']['path'], 'show', 'job', '123')
    assert module.command_argv(config(), 'cancel', 123) == (config()['scheduler_commands']['scancel']['path'], '123')


@pytest.mark.parametrize('kind,job', [('submit', 123), ('query', None), ('cancel', 0), ('cancel', True), ('other', 123)])
def test_commands_cannot_select_an_unbound_or_extra_job(kind, job):
    with pytest.raises(ValueError):
        module.command_argv(config(), kind, job)


def test_snapshot_acceptance_requires_running_step_and_actual_cancelled_accounting():
    assert module.accept_snapshot('live-job', live_job())
    assert module.accept_snapshot('live-step', live_step())
    assert not module.accept_snapshot('final-accounting', accounting())
    final = accounting()
    cancelled = replace(final, job=replace(final.job, native_states=('CANCELLED',)))
    assert module.accept_snapshot('final-accounting', cancelled)
    assert not module.accept_snapshot('final-accounting', replace(cancelled, steps=()))
    assert not module.accept_snapshot('final-job', final_job())
    final = final_job()
    assert module.accept_snapshot('final-job', replace(final, job=replace(final.job, native_states=('CANCELLED',))))


def test_acceptance_keeps_full_workflow_and_outside_gateway_scope_open():
    adapter = {'registered_attempt_count': 3, 'pending_registered_attempt_count': 0,
        'registered_inventory_closed': True, 'registered_attempts_reconciled': True,
        'omitted_registered_sequences': []}
    coverage = {'schema_version': 'ambit.scheduler-evidence-coverage/v0.2',
        'gateway_required': False, 'gateway_adapter': adapter,
        'scheduler_coverage_admitted': False, 'confirmed_operation_count': 3,
        'selected_operation_count': 3, 'unresolved_operation_count': 0,
        'operation_inventory_complete': False, 'full_workflow_qualified': False,
        'operations': [{'source_sequence': i, 'operation': kind, 'outcome': 'succeeded',
                        'status': 'confirmed', 'slurm_job_identity': 'slurm-job:white-lion:123'}
                       for i, kind in enumerate(('submit', 'query', 'cancel'), 1)]}
    module.require_operations(coverage, cluster='white-lion', job_id=123)
    for change in ({'registered_attempts_reconciled': False}, {'pending_registered_attempt_count': 1},
                   {'omitted_registered_sequences': [3]}):
        with pytest.raises(ValueError):
            module.require_operations({**coverage, 'gateway_adapter': {**adapter, **change}},
                                      cluster='white-lion', job_id=123)
    for change in ({'operation_inventory_complete': True}, {'gateway_required': True},
                   {'gateway_adapter': None}, {'scheduler_coverage_admitted': True}):
        with pytest.raises(ValueError):
            module.require_operations({**coverage, **change}, cluster='white-lion', job_id=123)
    coverage['operations'][1]['outcome'] = 'unknown'
    with pytest.raises(ValueError):
        module.require_operations(coverage, cluster='white-lion', job_id=123)


def test_playbook_has_explicit_submission_budget_and_reconciliation_acceptance():
    play = yaml.safe_load(Path('deploy/ansible/controller_capture_qualification_v01.yml').read_text())[0]
    assert play['vars']['ambit_controller_qualifier_cell_counts']['scheduler'] == 1
    assert play['vars']['ambit_controller_qualifier_modules']['scheduler'] == module.MODULE
    tasks = {task['name']: task for task in play['tasks']}
    checks = tasks['Require demonstrated scheduler reconciliation']['ansible.builtin.assert']['that']
    assert 'ambit_controller_qualifier_verified.slurm_submissions == 1' in checks
    assert 'ambit_controller_qualifier_verified.scheduler_cross_source_qualified == true' in checks
    assert 'ambit_controller_qualifier_verified.all_scheduler_access_covered == false' in checks


def polling_sources(tmp_path, *, metadata_cluster=None):
    from src.ambit.schemas.slurm_snapshot import SlurmSnapshotKind, SlurmSnapshotRequest
    from src.ambit.slurm_snapshot_collector import SlurmCommandResult, SlurmSnapshotCollectorConfiguration, collect_slurm_snapshot
    from src.ambit.slurm_snapshot_normalization_run import run_slurm_snapshot_normalization
    from tests.ambit.test_slurm_snapshot_normalizer import Clock, encode, scontrol_job_payload

    configuration = config()
    for role in ('raw', 'normalized'):
        (tmp_path / role).mkdir(mode=0o700)
    (tmp_path / 'version.txt').write_bytes(b'slurm 25.05.3\n')
    collector = SlurmSnapshotCollectorConfiguration(
        scontrol_path=Path(configuration['scheduler_commands']['scontrol']['path']),
        sacct_path=Path(configuration['scheduler_commands']['sacct']['path']),
        slurm_version='slurm 25.05.3', collector_host='login-a', timeout_seconds=10)
    payload = scontrol_job_payload()
    payload['jobs'][0]['cluster'] = configuration['cluster_name']
    payload['meta']['slurm']['cluster'] = configuration['cluster_name'] if metadata_cluster is None else metadata_cluster
    job_id = payload['jobs'][0]['job_id']
    for index in (1, 2):
        name = f'live-job-{index:06d}'
        raw = collect_slurm_snapshot(root=tmp_path / 'raw', request=SlurmSnapshotRequest(
            snapshot_id=name, run_id='qualification-test', kind=SlurmSnapshotKind.LIVE_JOB,
            cluster_name=configuration['cluster_name'], job_id=job_id, step_id=None), configuration=collector,
            runner=lambda argv, timeout, index=index: SlurmCommandResult(
                1 if index == 1 else 0, encode(payload), b''), clock=Clock())
        normalized = run_slurm_snapshot_normalization(root=tmp_path / 'normalized', normalization_id=name,
            source_snapshot_directory=raw, clock=Clock())
        report = read_slurm_normalization_report(normalized / 'normalization-report.json')
        if index == 1:
            assert report.disposition.value == 'rejected'
            assert report.failure_code == 'snapshot-not-matched'
        elif metadata_cluster is None:
            assert report.disposition.value == 'normalized', report.failure_description
            observation = module.read_slurm_normalized_snapshot(normalized / 'observation.json')
            assert observation.job.identity.locator.cluster_name == configuration['cluster_name']
            assert observation.job.native_states == ('RUNNING',)
    document = {'run_id': 'qualification-test', 'snapshots': [{'kind': 'live-job',
        'raw': str(tmp_path / 'raw/live-job-000002'), 'normalized': str(tmp_path / 'normalized/live-job-000002')}]}
    return configuration, document, job_id


def test_polling_replay_retains_failed_attempt_and_accepts_first_observed_running_job(tmp_path):
    config, document, job_id = polling_sources(tmp_path)
    before = {p: p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()}
    module._check_snapshot_inventory(tmp_path, document, job_id, config)
    assert before == {p: p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()}


def test_polling_replay_rejects_a_different_configured_cluster(tmp_path):
    config, document, job_id = polling_sources(tmp_path)
    module._check_snapshot_inventory(tmp_path, document, job_id, config)
    with pytest.raises(ValueError, match='scheduler snapshot polling identity disagrees'):
        module._check_snapshot_inventory(tmp_path, document, job_id,
            {**config, 'cluster_name': 'foreign-cluster'})


def test_successful_command_with_foreign_metadata_is_not_an_acceptable_poll(tmp_path):
    config, document, job_id = polling_sources(tmp_path, metadata_cluster='foreign-cluster')
    normalized = tmp_path / 'normalized/live-job-000002'
    report = read_slurm_normalization_report(normalized / 'normalization-report.json')
    assert report.disposition.value == 'rejected'
    assert report.failure_code == 'malformed-source'
    assert report.failure_description == 'metadata cluster disagrees with request'
    assert not (normalized / 'observation.json').exists()
    assert not module._selected(tmp_path / 'raw/live-job-000002', normalized, 'live-job')
    with pytest.raises(ValueError, match='scheduler snapshot first acceptable selection disagrees'):
        module._check_snapshot_inventory(tmp_path, document, job_id, config)


@pytest.mark.parametrize('corruption', ['omitted-attempt', 'foreign-job', 'different-command', 'raw-changed'])
def test_polling_replay_refuses_missing_or_substituted_sources(tmp_path, corruption):
    config, document, job_id = polling_sources(tmp_path)
    if corruption == 'omitted-attempt':
        (tmp_path / 'raw/live-job-000001').rename(tmp_path / 'raw/omitted')
    elif corruption == 'foreign-job':
        job_id += 1
    elif corruption == 'different-command':
        config['scheduler_commands']['scontrol']['path'] = '/opt/ambit/substituted/scontrol'
    else:
        (tmp_path / 'raw/live-job-000002/stdout.json').write_bytes(b'{}\n')
    with pytest.raises((ValueError, OSError)):
        module._check_snapshot_inventory(tmp_path, document, job_id, config)


def test_qualification_journal_requires_all_three_actions_and_terminal_declaration():
    results = [{'exit_code': 0, 'submitted_job_id': 123, 'manifest_sha256': 'a' * 64}] * 3
    journal = [{'request': {'stage': stage, 'kind': kind, 'payload_sha256': module.base._sha(payload)}}
               for stage, kind, payload in module.phase_requests(results)]
    module.require_journal(journal, results)
    with pytest.raises(ValueError):
        module.require_journal(journal[:-1], results)
    journal[1]['request']['payload_sha256'] = 'b' * 64
    with pytest.raises(ValueError):
        module.require_journal(journal, results)


def test_submission_barrier_waits_for_enrollment_then_replays_the_empty_inventory(tmp_path):
    from tests.ambit.test_controller_capture import store, subject
    from tests.ambit.test_controller_capture_launcher import profile
    from tests.ambit.test_controller_scheduler_inventory import live_profile, NORMALIZER

    captured, frozen = store(tmp_path)
    captured.runtime_sha256 = 'd' * 64
    launch = tmp_path / 'launch.json'
    payload = module._canonical(live_profile({**profile(), 'run_id': frozen.run_id}))
    captured._write(launch, payload)
    digest = hashlib.sha256(payload).hexdigest()
    parent = tmp_path / 'inventories'
    parent.mkdir(mode=0o700)
    inventory = parent / frozen.run_id
    module.initialize_inventory(store=captured, launch_plan=launch, launch_plan_sha256=digest,
        inventory_root=inventory, normalizer_path=NORMALIZER, clock=lambda: 1, observer=lambda pid: subject())
    before = {p: p.read_bytes() for p in inventory.rglob('*') if p.is_file()}
    # Reproduce the failed lifecycle ordering without a fake launcher or sleeps.
    with pytest.raises(FileNotFoundError):
        module._entries(captured, inventory)
    assert module._enrollment_ready(captured, inventory, frozen.run_id) is False
    captured.enroll(run_id=frozen.run_id, subject=subject(), requester_uid=captured.trusted_uid,
        launch_plan_sha256=digest)
    assert module._enrollment_ready(captured, inventory, frozen.run_id) is True
    assert before == {p: p.read_bytes() for p in inventory.rglob('*') if p.is_file()}
    # Enrollment presence must not conceal corruption in the frozen controls.
    header = json.loads((inventory / 'header.json').read_bytes())
    header['launch_plan_sha256'] = 'f' * 64
    (inventory / 'header.json').unlink()
    captured._write(inventory / 'header.json', module._canonical(header))
    with pytest.raises(ValueError, match='frozen controls disagree'):
        module._enrollment_ready(captured, inventory, frozen.run_id)


def test_submission_barrier_rejects_already_registered_operations(tmp_path):
    from tests.ambit.test_controller_scheduler_inventory import fixture, execute
    from src.ambit.controller_scheduler_inventory import LocalInventoryClient

    captured, frozen, inventory, call = fixture(tmp_path)
    execute(tmp_path, frozen, LocalInventoryClient(frozen.run_id, call))
    with pytest.raises(ValueError, match='before submission release'):
        module._enrollment_ready(captured, inventory, frozen.run_id)
