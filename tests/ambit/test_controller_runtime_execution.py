from __future__ import annotations

import hashlib
import json

import pytest

from src.ambit import controller_runtime_execution as runtime
from src.ambit.controller_capture import _canonical
from src.ambit.controller_process_capture import _manifest
from tests.ambit.test_controller_capture_qualification import cell


def event(sequence=1, digest='a' * 64, confirmed=True):
    return runtime.RuntimeExecution(sequence, 'process-1', 'task-1', 140, digest, confirmed)


def test_native_argv_requires_explicit_digest_selected_interpretation():
    from dataclasses import replace
    from tests.ambit.test_successful_exec_arguments import stream
    observed = replace(event(), successful_exec=stream(b'anything\0exec\0image.sif\0true\0')[1])
    report, rows = runtime.assess_runtime_executions((observed,), ('a' * 64,))
    assert rows[0]['argument_status'] == 'complete'
    assert rows[0]['runtime_command']['disposition'] == 'not-selected-for-interpretation'
    report, rows = runtime.assess_runtime_executions((observed,), ('a' * 64,), apptainer_digests=('a' * 64,))
    assert rows[0]['runtime_command']['disposition'] == 'action-command-observed'
    assert report['observed_action_command_count'] == 1
    assert report['container_invocation_count'] is None
    assert report['command_adapter_platform_qualified'] is False
    assert rows[0]['container_launch_outcome'] == 'unknown'
    assert rows[0]['runtime_command']['image_sha256'] is None


@pytest.mark.parametrize('kind', ['truncated', 'unavailable', 'legacy', 'lineage', 'digest'])
def test_incomplete_or_unattributed_arguments_cannot_establish_an_action(kind):
    from dataclasses import replace
    from tests.ambit.test_successful_exec_arguments import stream
    native = (stream(b'x' * 1024, 'truncated', 2048)[1] if kind == 'truncated' else
              stream(b'', 'unavailable', 0)[1] if kind == 'unavailable' else
              stream(b'apptainer\0exec\0image.sif\0true\0')[1])
    observed = replace(event(), successful_exec=None if kind == 'legacy' else native,
        lineage_confirmed=kind != 'lineage', executable_sha256=None if kind == 'digest' else 'a' * 64)
    report, rows = runtime.assess_runtime_executions((observed,), ('a' * 64,), apptainer_digests=('a' * 64,))
    assert rows[0]['runtime_command']['disposition'] == 'unresolved'
    assert report['observed_action_command_count'] == 0
    assert rows[0]['uncertain'] is True


def test_adapter_digest_must_be_selected_and_cannot_be_duplicated():
    for digests in [('b' * 64,), ('a' * 64, 'a' * 64)]:
        with pytest.raises(ValueError):
            runtime.assess_runtime_executions((event(),), ('a' * 64,), apptainer_digests=digests)


def test_selected_runtime_exec_is_not_a_container_invocation_or_success():
    report, rows = runtime.assess_runtime_executions((event(),), ('a' * 64,))
    assert report['attributed_selected_execution_count'] == 1
    assert rows[0]['classification'] == 'selected-runtime-executable'
    assert rows[0]['successful_exec_observed'] is True
    assert rows[0]['container_launch_outcome'] == 'unknown'
    assert report['container_invocation_count'] is None
    assert report['container_membership'] == 'not-established'
    assert report['not_applicable_established'] is report['full_workflow_qualified'] is False


@pytest.mark.parametrize('events', [(), (event(digest='b' * 64),), (event(digest=None),), (event(confirmed=False),)])
def test_empty_other_unknown_or_foreign_execution_never_proves_container_absence(events):
    report, rows = runtime.assess_runtime_executions(events, ('a' * 64,))
    assert report['applicability'] == 'unresolved'
    assert report['not_applicable_established'] is False
    assert len(rows) == len(events)
    if events and (events[0].executable_sha256 is None or not events[0].lineage_confirmed):
        assert rows[0]['uncertain'] is True


def test_exec_occurrences_are_not_deduplicated_by_process_or_binary():
    report, rows = runtime.assess_runtime_executions((event(2), event(1)), ('a' * 64,))
    assert report['attributed_selected_execution_count'] == 2
    assert [row['source_sequence'] for row in rows] == [1, 2]
    with pytest.raises(ValueError, match='duplicate'):
        runtime.assess_runtime_executions((event(), event()), ('a' * 64,))
    with pytest.raises(ValueError):
        runtime.assess_runtime_executions((event(),), ('a' * 64, 'a' * 64))


def inputs(tmp_path, monkeypatch, **changes):
    captured, directory, source = cell(tmp_path, monkeypatch, paired=True, executable=True, **changes)
    root = directory / 'launch'
    identities = json.loads((root / 'executable-capture/identities.json').read_bytes())['by_source_sequence']
    selected = identities[0]['executable_sha256'] if identities else 'a' * 64
    return dict(store=captured, process_capture=root / 'process-capture',
        process_manifest_sha256=hashlib.sha256((root / 'process-capture/SHA256SUMS').read_bytes()).hexdigest(),
        executable_capture=root / 'executable-capture',
        executable_manifest_sha256=hashlib.sha256((root / 'executable-capture/SHA256SUMS').read_bytes()).hexdigest(),
        selected_digests=(selected,), runtime_sha256='e' * 64, destination=tmp_path / 'runtime-executions')


def replay(args, pin):
    return runtime.verify_runtime_executions(store=args['store'], directory=args['destination'],
        expected_manifest_sha256=pin, runtime_sha256=args['runtime_sha256'])


@pytest.mark.parametrize('case', ['table-summary', 'declared-failure'])
def test_package_replays_native_lineage_and_handle_digests_without_gateway_or_name_matching(tmp_path, monkeypatch, case):
    args = inputs(tmp_path, monkeypatch, case=case)
    result = runtime.materialize_runtime_executions(**args)
    assert result['native_execution_count'] == 9
    assert result['attributed_selected_execution_count'] > 0
    assert result['container_invocation_count'] is None
    assert replay(args, result['manifest_sha256']) == result
    rows = [json.loads(line) for line in (args['destination'] / 'executions.jsonl').read_bytes().splitlines()]
    assert len({row['source_sequence'] for row in rows}) == 9
    assert all(row['process_vertex_id'] and row['task_vertex_id'] for row in rows)
    assert all(row['container_launch_outcome'] == 'unknown' for row in rows)
    before = {path: path.stat().st_mtime_ns for path in args['destination'].iterdir()}
    replay(args, result['manifest_sha256'])
    assert before == {path: path.stat().st_mtime_ns for path in args['destination'].iterdir()}
    with pytest.raises(FileExistsError): runtime.materialize_runtime_executions(**args)


def test_package_replays_native_argument_sources_and_explicit_adapter_selection(tmp_path, monkeypatch):
    import base64
    vectors = (b'renamed\0exec\0image with spaces.sif\0/bin/true\0',) * 8 + (b'x' * 2048,)
    args = inputs(tmp_path, monkeypatch, argument_blocks=vectors)
    args['apptainer_digests'] = args['selected_digests']
    report = runtime.materialize_runtime_executions(**args)
    assert report['argument_status_counts'] == {'complete': 8, 'truncated': 1, 'unavailable': 0, 'not-captured': 0}
    assert report['observed_action_command_count'] == 8
    assert report['unresolved_command_count'] == 1
    assert replay(args, report['manifest_sha256']) == report
    rows = [json.loads(line) for line in (args['destination'] / 'executions.jsonl').read_bytes().splitlines()]
    assert [row['successful_exec_sequence'] for row in rows] == list(range(1, 10))
    assert base64.b64decode(rows[0]['argument_block']['data']) == vectors[0]
    assert rows[-1]['argument_bytes_total'] == 2048
    assert rows[-1]['runtime_command']['disposition'] == 'unresolved'


@pytest.mark.parametrize('field', ['argument_block', 'successful_exec_sequence', 'runtime_command'])
def test_resealed_argument_or_command_substitution_fails_independent_replay(tmp_path, monkeypatch, field):
    args = inputs(tmp_path, monkeypatch, argument_blocks=(b'apptainer\0run\0image.sif\0',) * 9)
    args['apptainer_digests'] = args['selected_digests']
    runtime.materialize_runtime_executions(**args)
    root = args['destination']
    path = root / 'executions.jsonl'
    rows = [json.loads(line) for line in path.read_bytes().splitlines()]
    if field == 'argument_block': rows[0][field]['data'] = 'Zm9yZWlnbgA='
    elif field == 'successful_exec_sequence': rows[0][field] = 2
    else: rows[0][field]['image_sha256'] = 'a' * 64
    path.chmod(0o600)
    path.write_bytes(b''.join(_canonical(row) for row in rows))
    path.chmod(0o400)
    marker = root / 'SHA256SUMS'
    marker.chmod(0o600)
    marker.write_bytes(_manifest(root, args['store'].trusted_uid))
    marker.chmod(0o400)
    with pytest.raises(ValueError, match='replay disagrees'):
        replay(args, hashlib.sha256(marker.read_bytes()).hexdigest())


@pytest.mark.parametrize('name', ['summary.json', 'executions.jsonl', 'source-binding.json'])
def test_resealed_derived_claims_and_selection_substitution_are_rejected(tmp_path, monkeypatch, name):
    args = inputs(tmp_path, monkeypatch)
    runtime.materialize_runtime_executions(**args)
    root = args['destination']; path = root / name
    if name == 'executions.jsonl':
        values = [json.loads(line) for line in path.read_bytes().splitlines()]
        values[0]['container_launch_outcome'] = 'succeeded'
        payload = b''.join(_canonical(row) for row in values)
    else:
        value = json.loads(path.read_bytes())
        if name == 'summary.json': value['not_applicable_established'] = True
        else: value['selected_digests'] = ['f' * 64]
        payload = _canonical(value)
    path.chmod(0o600); path.write_bytes(payload); path.chmod(0o400)
    marker = root / 'SHA256SUMS'
    marker.chmod(0o600); marker.write_bytes(_manifest(root, args['store'].trusted_uid)); marker.chmod(0o400)
    with pytest.raises(ValueError): replay(args, hashlib.sha256(marker.read_bytes()).hexdigest())


@pytest.mark.parametrize('pin', ['process_manifest_sha256', 'executable_manifest_sha256'])
def test_wrong_source_pin_never_publishes(tmp_path, monkeypatch, pin):
    args = inputs(tmp_path, monkeypatch)
    with pytest.raises(ValueError):
        runtime.materialize_runtime_executions(**{**args, pin: 'f' * 64})
    assert not args['destination'].exists()


def test_relocated_executable_package_cannot_join_by_matching_run_name(tmp_path, monkeypatch):
    import shutil
    args = inputs(tmp_path, monkeypatch)
    foreign = tmp_path / 'foreign-executable-capture'
    shutil.copytree(args['executable_capture'], foreign)
    with pytest.raises(ValueError, match='sources disagree'):
        runtime.materialize_runtime_executions(**{**args, 'executable_capture': foreign})
    assert not args['destination'].exists()


def test_process_loss_cannot_be_used_to_claim_a_complete_runtime_inventory(tmp_path, monkeypatch):
    args = inputs(tmp_path, monkeypatch, loss=1)
    with pytest.raises(ValueError, match='clean'):
        runtime.materialize_runtime_executions(**args)
    assert not args['destination'].exists()


def test_changed_native_source_is_detected_on_replay(tmp_path, monkeypatch):
    args = inputs(tmp_path, monkeypatch)
    report = runtime.materialize_runtime_executions(**args)
    path = args['executable_capture'] / 'identities.json'
    value = json.loads(path.read_bytes())
    value['by_source_sequence'][0]['executable_sha256'] = 'f' * 64
    path.chmod(0o600); path.write_bytes(_canonical(value)); path.chmod(0o400)
    with pytest.raises(ValueError): replay(args, report['manifest_sha256'])


def test_cli_creates_and_replays_real_sources(tmp_path, monkeypatch, capsys):
    from src.ambit import controller_capture_cli as cli
    args = inputs(tmp_path, monkeypatch)
    monkeypatch.setattr(cli, '_configuration', lambda arguments: args['store'])
    # This in-process dispatch test imports checkout modules, not a root-owned
    # installed archive. Adapt that administration boundary only; keep native
    # capture replay real. Archive loading and the actual pin guard are tested
    # separately in test_production_native_run_evidence_cli.py.
    runtime_checks = []

    def check_runtime(archive, digest):
        assert archive == tmp_path / 'runtime.pyz'
        assert digest == args['runtime_sha256']
        runtime_checks.append((archive, digest))

    monkeypatch.setattr(cli, 'require_pinned_runtime', check_runtime)
    common = ['--registry-root', str(tmp_path / 'registry'), '--capture-root', str(args['store'].root),
        '--runtime', str(tmp_path / 'runtime.pyz'), '--runtime-sha256', args['runtime_sha256'],
        '--python-sha256', 'a' * 64, '--capture-runtime-sha256', args['store'].runtime_sha256]
    assert cli.main(['audit-runtime-execs', *common, '--process-capture', str(args['process_capture']),
        '--process-manifest-sha256', args['process_manifest_sha256'],
        '--executable-capture', str(args['executable_capture']),
        '--executable-manifest-sha256', args['executable_manifest_sha256'],
        '--selected-executable-sha256', args['selected_digests'][0],
        '--apptainer-executable-sha256', args['selected_digests'][0],
        '--destination', str(args['destination'])]) == 0
    created = json.loads(capsys.readouterr().out)
    assert created['apptainer_digests'] == list(args['selected_digests'])
    assert created['observed_action_command_count'] == 0  # legacy native fixture has no argv
    assert cli.main(['verify-runtime-execs', *common, '--directory', str(args['destination']),
                     '--manifest-sha256', created['manifest_sha256']]) == 0
    assert json.loads(capsys.readouterr().out) == created
    assert len(runtime_checks) == 2
