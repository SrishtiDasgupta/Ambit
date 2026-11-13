import copy
import json

import pytest

from src.ambit import controller_apptainer_command_qualification as qualification
from src.ambit import controller_runtime_execution as runtime
from src.ambit.apptainer_command_observation import byte_document, observe_apptainer_command
from tests.ambit.test_controller_runtime_execution import inputs


def config():
    return {'qualification_id': 'controller-capture-qualification-test',
            'apptainer': '/usr/bin/apptainer', 'apptainer_sha256': 'a' * 64,
            'image': '/fixture/image.sif', 'image_sha256': 'b' * 64}


def evidence(case='exec-image'):
    value = config()
    argv = tuple(s.encode() for s in qualification.command_argv(value, case))
    row = dict(source_sequence=3, executable_sha256=value['apptainer_sha256'],
               workflow_attribution='confirmed', argument_status='complete',
               argument_block=byte_document(b'\0'.join(argv) + b'\0'),
               argument_bytes_total=sum(len(s) + 1 for s in argv),
               successful_exec_observed=True, container_launch_outcome='unknown',
               runtime_command=observe_apptainer_command(argv))
    summary = dict(selected_digests=[value['apptainer_sha256']],
                   apptainer_digests=[value['apptainer_sha256']],
                   native_execution_count=1, container_invocation_count=None,
                   full_workflow_qualified=False, scientific_measurement=False)
    worker = dict(case=case, argv=list(qualification.command_argv(value, case)),
                  returncode=1 if case == 'missing-image' else 0,
                  stdout_hex=b'apptainer version 1.5.1\n'.hex() if case == 'version' else '',
                  stderr_hex='')
    return value, summary, [row], worker


@pytest.mark.parametrize('case', qualification.CASES)
def test_acceptance_keeps_command_observation_separate_from_worker_outcome(case):
    value, summary, rows, worker = evidence(case)
    result = qualification.assess_cell(value, case, summary, rows, worker)
    assert result['worker_reported_returncode'] == worker['returncode']
    assert result['container_launch_outcome'] == 'unknown'
    assert result['image_identity_established'] is False
    assert result['command_disposition'] == ('unresolved' if case == 'version' else 'action-command-observed')


@pytest.mark.parametrize('change', ['missing', 'duplicate', 'foreign-digest', 'foreign-lineage',
                                  'truncated', 'blocked', 'wrong-selector', 'wrong-argv', 'count'])
def test_acceptance_refuses_unproved_or_changed_native_command(change):
    value, summary, rows, worker = evidence()
    if change == 'missing': rows.clear()
    elif change == 'duplicate': rows.append(copy.deepcopy(rows[0]))
    elif change == 'foreign-digest': rows[0]['executable_sha256'] = 'c' * 64
    elif change == 'foreign-lineage': rows[0]['workflow_attribution'] = 'unresolved'
    elif change == 'truncated': rows[0]['argument_status'] = 'truncated'
    elif change == 'blocked': rows[0]['container_launch_outcome'] = 'blocked'
    elif change == 'wrong-selector': rows[0]['runtime_command']['image_selector'] = byte_document(b'other')
    elif change == 'wrong-argv': worker['argv'][-1] = '/bin/false'
    elif change == 'count': summary['native_execution_count'] = 99
    with pytest.raises(ValueError):
        qualification.assess_cell(value, 'exec-image', summary, rows, worker)


def test_internal_runtime_execs_are_retained_without_assuming_a_fixed_process_count():
    value, summary, rows, worker = evidence()
    extra = copy.deepcopy(rows[0])
    extra['source_sequence'] = 4
    extra['argument_block'] = byte_document(b'apptainer\0internal\0')
    extra['argument_bytes_total'] = len(b'apptainer\0internal\0')
    extra['runtime_command'] = observe_apptainer_command((b'apptainer', b'internal'))
    rows.append(extra)
    summary['native_execution_count'] = 2
    result = qualification.assess_cell(value, 'exec-image', summary, rows, worker)
    assert result['native_execution_count'] == 2
    assert result['matched_command_count'] == 1


@pytest.mark.parametrize('case,rc', [('exec-image', 1), ('missing-image', 0), ('missing-image', -9), ('version', 1)])
def test_wrong_worker_result_does_not_pass_the_declared_control(case, rc):
    value, summary, rows, worker = evidence(case)
    worker['returncode'] = rc
    with pytest.raises(ValueError):
        qualification.assess_cell(value, case, summary, rows, worker)


def test_acceptance_uses_independently_replayed_native_argument_package(tmp_path, monkeypatch):
    value = config()
    expected = b'\0'.join(s.encode() for s in qualification.command_argv(value, 'exec-image')) + b'\0'
    args = inputs(tmp_path, monkeypatch, argument_blocks=(expected,) + (b'other\0',) * 8)
    value['apptainer_sha256'] = args['selected_digests'][0]
    args['apptainer_digests'] = args['selected_digests']
    report = runtime.materialize_runtime_executions(**args)
    replayed = runtime.verify_runtime_executions(store=args['store'], directory=args['destination'],
        expected_manifest_sha256=report['manifest_sha256'], runtime_sha256=args['runtime_sha256'])
    rows = [json.loads(line) for line in (args['destination'] / 'executions.jsonl').read_bytes().splitlines()]
    worker = evidence()[3]
    result = qualification.assess_cell(value, 'exec-image', replayed, rows, worker)
    assert result['matched_command_count'] == 1
    assert result['native_execution_count'] == 9


def test_input_pin_rejects_changed_bytes_and_symlinks(tmp_path):
    import hashlib
    path = tmp_path / 'image'
    path.write_bytes(b'image')
    pin = hashlib.sha256(b'image').hexdigest()
    result = qualification.input_identity(path, pin)
    assert result['sha256'] == pin
    link = tmp_path / 'link'
    link.symlink_to(path)
    with pytest.raises((ValueError, OSError)):
        qualification.input_identity(link, pin)
    path.write_bytes(b'changed')
    with pytest.raises(ValueError):
        qualification.input_identity(path, pin)
