from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import os
import stat
import subprocess
from pathlib import Path

import pytest
import yaml

from src.ambit import controller_scheduler_execution_qualification as module
from tests.ambit.test_controller_capture_qualification import configuration
from tests.ambit.test_controller_scheduler_execution_audit_package import inputs
from src.ambit.controller_scheduler_execution_audit import materialize_execution_audit


def config():
    return {**configuration(), 'schema_version': module.CONFIG_SCHEMA,
        'scheduler_command': '/opt/ambit/qualification/scontrol', 'scheduler_command_sha256': '5' * 64,
        'query_job_id': 14515}


def test_closed_configuration_reuses_existing_capture_and_selects_only_read_only_query():
    assert module.validate_configuration(config()) == config()
    assert module.base_configuration(config()) == configuration()
    assert module.command_argv(config(), 'direct-query') == ('/opt/ambit/qualification/scontrol', 'show', 'job', '14515')
    renamed = module.command_argv(config(), 'renamed-query')
    assert Path(renamed[0]).name == 'client-copy'
    assert renamed[1:] == ('show', 'job', '14515')
    assert module.command_argv(config(), 'no-client') == ()


@pytest.mark.parametrize('change', [{'query_job_id': 0}, {'query_job_id': True}, {'scheduler_command_sha256': 'bad'},
    {'scheduler_command': '/tmp/../scontrol'}, {'extra': 1}, {'schema_version': 'old'}])
def test_unsafe_or_unbounded_configuration_is_rejected(change):
    with pytest.raises(ValueError):
        module.validate_configuration({**config(), **change})


def test_contract_requires_native_bypass_evidence_without_claiming_scheduler_success():
    for case, count in (('direct-query', 1), ('renamed-query', 1), ('no-client', 0)):
        contract = module.case_contract(case)
        assert contract['unaccounted_executions'] == count
        assert contract['registered_attempts'] == contract['slurm_submissions'] == 0
        assert contract['scientific_measurement'] is False
    with pytest.raises(ValueError):
        module.case_contract('submit')


def test_acceptance_reads_real_audit_and_refuses_erased_uncertainty_or_promoted_outcome(tmp_path, monkeypatch):
    options = inputs(tmp_path, monkeypatch, registered=True)
    # The client remains observable even with no selected reconciliations, but
    # its nonempty inventory prevents calling it unaccounted. Never promote it.
    report = materialize_execution_audit(**{**options, 'scheduler_sources': ()}, destination=tmp_path / 'audit')
    with pytest.raises(ValueError, match='execution qualification'):
        module.require_audit('direct-query', report, registered_attempts=1)


def candidate(case='direct-query'):
    count = 0 if case == 'no-client' else 1
    return {'native_execution_count': 1 + count, 'selected_execution_count': count,
        'matched_execution_count': 0, 'unaccounted_execution_count': count, 'unresolved_execution_count': 0,
        'registered_coverage_complete': True, 'registrations_without_unique_exec': [],
        'all_scheduler_access_covered': False, 'not_applicable_established': False,
        'full_workflow_qualified': False, 'platform_qualified': False,
        'controller_process_identity': 'root', 'executions': [] if not count else [{
            'status': 'unaccounted', 'reason': 'no-matching-registered-command', 'uncertain': False,
            'successful_exec_observed': True, 'scheduler_outcome': 'unknown', 'scheduler_outcome_uncertain': True,
            'registered_sequence': None, 'candidate_registered_sequences': [],
            'parent_process_vertex_id': 'root', 'process_vertex_id': 'child'}]}


@pytest.mark.parametrize('case', module.CASES)
def test_acceptance_requires_exact_counts_and_never_promotes_complete_coverage(case):
    module.require_audit(case, candidate(case), registered_attempts=0)
    for key, value in [('unresolved_execution_count', 1), ('matched_execution_count', 1),
                       ('registered_coverage_complete', False), ('all_scheduler_access_covered', True),
                       ('not_applicable_established', True)]:
        changed = {**candidate(case), key: value}
        with pytest.raises(ValueError):
            module.require_audit(case, changed, registered_attempts=0)


@pytest.mark.parametrize('change', [{'scheduler_outcome': 'failed'}, {'scheduler_outcome_uncertain': False},
    {'uncertain': True}, {'parent_process_vertex_id': 'unrelated'}, {'candidate_registered_sequences': [1]},
    {'registered_sequence': 1}, {'successful_exec_observed': False}])
def test_native_join_or_outcome_substitution_cannot_pass(change):
    report = deepcopy(candidate())
    report['executions'][0].update(change)
    with pytest.raises(ValueError):
        module.require_audit('direct-query', report, registered_attempts=0)


@pytest.mark.parametrize('case,returncode', [('direct-query', 0), ('direct-query', 1), ('renamed-query', 1), ('no-client', None)])
def test_worker_keeps_query_exit_separate_and_control_launches_no_client(monkeypatch, case, returncode):
    cfg = config()
    payload = b'pinned query executable'
    cfg['scheduler_command_sha256'] = hashlib.sha256(payload).hexdigest()
    worker = module._worker_document(cfg, case)
    writes, commands = [], []
    class Controller:
        def __init__(self, client): pass
        def execute(self, *, stage, request, action, encode_result): return action()
        def finish(self, *, stage, declaration): pass
    def run(argv, **kwargs):
        assert case != 'no-client'
        assert kwargs['timeout'] == 20 and kwargs['check'] is False
        commands.append(argv)
        return subprocess.CompletedProcess(argv, returncode, b'raw response', b'query error' if returncode else b'')
    monkeypatch.setattr(module, 'CapturedController', Controller)
    monkeypatch.setattr(module, '_worker_wait', lambda path: None)
    monkeypatch.setattr(module.base, 'trusted_file', lambda path, mode: payload)
    monkeypatch.setattr(module.subprocess, 'run', run)
    monkeypatch.setattr(module.os, 'geteuid', lambda: cfg['execution_uid'])
    monkeypatch.setattr(module.os, 'getegid', lambda: cfg['execution_gid'])
    monkeypatch.setattr(module.os, 'write', lambda fd, raw: writes.append(raw))
    monkeypatch.setenv('AMBIT_RUN_ID', worker['run_id'])
    monkeypatch.setenv('AMBIT_CONTROLLER_CAPTURE_SOCKET', worker['socket'])
    assert module._worker(worker) == 0
    report = json.loads(writes[0])
    assert report['returncode'] == returncode
    assert commands == ([] if case == 'no-client' else [list(module.command_argv(cfg, case))])
    assert bytes.fromhex(report['stderr_hex']) == (b'query error' if returncode else b'')


@pytest.mark.parametrize('suffix', ['x', 'x' * 70])
def test_every_case_reuses_bounded_socket_and_frozen_worker_command(suffix):
    cfg = {**config(), 'qualification_id': 'controller-capture-qualification-' + suffix}
    module.validate_configuration(cfg)
    for case in module.CASES:
        worker = module._worker_document(cfg, case)
        launch = module._launch(cfg, case)
        assert len(worker['socket'].encode()) < 108
        assert launch['capture_socket'] == worker['socket']
        assert launch['argv'][-1] == module.base._sha(module._canonical(worker))


def test_renamed_copy_is_executable_under_private_umask_and_cannot_be_replaced(tmp_path):
    from tests.ambit.test_controller_capture import store
    captured, _ = store(tmp_path)
    path = tmp_path / 'client-copy'
    previous = os.umask(0o077)
    try:
        module._install_copy(captured, path, b'exact pinned executable')
    finally:
        os.umask(previous)
    assert path.read_bytes() == b'exact pinned executable'
    assert stat.S_IMODE(path.stat().st_mode) == 0o555
    with pytest.raises(FileExistsError):
        module._install_copy(captured, path, b'replacement')
    assert path.read_bytes() == b'exact pinned executable'


def test_playbook_and_report_agree_on_bounded_negative_scope():
    play = yaml.safe_load(Path('deploy/ansible/controller_capture_qualification_v01.yml').read_text())[0]
    assert play['vars']['ambit_controller_qualifier_modules']['scheduler-execs'] == module.MODULE
    assert play['vars']['ambit_controller_qualifier_cell_counts']['scheduler-execs'] == len(module.CASES)
    task = next(t for t in play['tasks'] if t.get('name') == 'Require demonstrated outside-gateway client execution detection')
    assert 'ambit_controller_qualifier_verified.all_scheduler_access_covered == false' in task['ansible.builtin.assert']['that']
    report = module.qualification_report(config(), [])
    assert report['isolated_receiver'] is True
    assert report['slurm_submissions'] == 0
    assert report['scientific_measurement'] is report['full_workflow_qualified'] is False


def native_coverage():
    from src.ambit.scheduler_evidence_coverage import NativeSchedulerEvidence, assess_scheduler_evidence
    return {'represented_capture_qualified': True, 'process_returncode': 0,
        'controller_coverage_admitted': False, 'scheduler_coverage': assess_scheduler_evidence(
            native_sources=(NativeSchedulerEvidence('native-executable-capture', 'a' * 64, 2, True, 0),
                            NativeSchedulerEvidence('native-network-capture', 'b' * 64, 0, True, None)))}


def test_native_coverage_gate_needs_no_gateway_and_cannot_promote_transport_to_scheduler():
    module.require_native_scheduler_coverage(native_coverage())
    for key, value in [('gateway_required', True), ('gateway_adapter', {}),
                       ('operation_inventory_complete', True), ('not_applicable_established', True),
                       ('applicability', 'observed-applicable'), ('scheduler_coverage_admitted', True),
                       ('selected_operation_count', 1), ('sources', [])]:
        report = native_coverage()
        report['scheduler_coverage'][key] = value
        with pytest.raises(ValueError, match='native scheduler coverage'):
            module.require_native_scheduler_coverage(report)
