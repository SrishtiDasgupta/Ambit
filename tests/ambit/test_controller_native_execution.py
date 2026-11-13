import hashlib
import json
import shutil
from dataclasses import replace

import pytest

from src.ambit import controller_native_execution as native
from src.ambit.controller_capture import _canonical
from src.ambit.controller_process_capture import _manifest
from src.ambit.storage.json_trusted_successful_exec import (
    decode_trusted_successful_exec_stream, encode_trusted_successful_exec_stream)
from tests.ambit.test_controller_runtime_execution import inputs


def source(tmp_path, monkeypatch, **changes):
    args = inputs(tmp_path, monkeypatch, argument_blocks=(b'apptainer\0exec\0image.sif\0true\0',) * 9, **changes)
    path = tmp_path / 'native-source' / 'success.jsonl'
    path.parent.mkdir(mode=0o700)
    path.write_bytes((args['executable_capture'] / 'native/successful-exec.jsonl').read_bytes())
    path.chmod(0o400)
    # The analysis must work with no permission capture or derived digest package.
    shutil.rmtree(args['executable_capture'])
    return dict(store=args['store'], process_capture=args['process_capture'],
        process_manifest_sha256=args['process_manifest_sha256'], successful_exec_stream=path,
        successful_exec_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        runtime_sha256=args['runtime_sha256'], destination=tmp_path / 'native-analysis')


def replay(args, pin):
    return native.verify_native_executions(store=args['store'], directory=args['destination'],
        expected_manifest_sha256=pin, runtime_sha256=args['runtime_sha256'])


def change_native(args, transform):
    path = args['successful_exec_stream']
    records = list(decode_trusted_successful_exec_stream(path.read_bytes()))
    transform(records)
    path.chmod(0o600)
    path.write_bytes(encode_trusted_successful_exec_stream(records))
    path.chmod(0o400)
    args['successful_exec_sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()


def test_replays_without_permission_capture_and_preserves_unknown_content(tmp_path, monkeypatch):
    args = source(tmp_path, monkeypatch)
    report = native.materialize_native_executions(**args)
    rows = [json.loads(line) for line in (args['destination'] / 'executions.jsonl').read_bytes().splitlines()]
    assert report['native_execution_count'] == len(rows) == 9
    assert report['successful_exec_observation_count'] == 9
    assert report['matched_successful_exec_count'] == 9
    assert report['argument_status_counts']['complete'] == 9
    assert all(row['observed_file_object'] is not None for row in rows)
    assert any(row['workflow_attribution'] == 'confirmed' for row in rows)
    assert all(row['executable_sha256'] is None and row['uncertain'] for row in rows)
    assert all(row['runtime_command']['disposition'] != 'action-command-observed' for row in rows)
    assert report['permission_stream_required'] is False
    assert report['full_workflow_qualified'] is False
    assert report['live_capture_passivity_established'] is False
    assert replay(args, report['manifest_sha256']) == report
    with pytest.raises(FileExistsError): native.materialize_native_executions(**args)


def test_unmatched_native_record_is_retained_not_assigned_by_path_or_time(tmp_path, monkeypatch):
    args = source(tmp_path, monkeypatch)
    change_native(args, lambda rows: rows.__setitem__(1, replace(rows[1], old_pid=rows[1].old_pid + 999)))
    report = native.materialize_native_executions(**args)
    assert report['native_execution_count'] == 9
    assert report['unmatched_successful_exec_count'] >= 1
    assert report['unresolved_native_join_count'] >= 1
    assert report['occurrence_total_across_sources'] is None
    assert (args['destination'] / 'unmatched-successful-execs.jsonl').read_bytes()
    assert replay(args, report['manifest_sha256']) == report


def test_argument_truncation_keeps_execution_and_uncertainty(tmp_path, monkeypatch):
    args = source(tmp_path, monkeypatch)
    def truncate(rows):
        rows[1] = replace(rows[1], argv=b'x' * 1024, argv_status='truncated', argv_bytes_total=2048)
        rows[-1] = replace(rows[-1], argv_truncations=1)
    change_native(args, truncate)
    report = native.materialize_native_executions(**args)
    assert report['native_execution_count'] == 9
    assert report['argument_status_counts']['truncated'] == 1
    assert replay(args, report['manifest_sha256']) == report


def test_native_loss_does_not_publish_an_analysis(tmp_path, monkeypatch):
    from src.ambit.schemas.trusted_successful_exec import TrustedSuccessfulExecStatus
    args = source(tmp_path, monkeypatch)
    def lose(rows):
        rows[-1] = replace(rows[-1], status=TrustedSuccessfulExecStatus.FAILED, error_code='ring-loss',
            kernel_events_observed=rows[-1].kernel_events_observed + 1, ring_reservation_failures=1)
    change_native(args, lose)
    with pytest.raises(ValueError, match='clean'):
        native.materialize_native_executions(**args)
    assert not args['destination'].exists()


def test_missing_terminal_cannot_be_treated_as_empty_or_clean(tmp_path, monkeypatch):
    args = source(tmp_path, monkeypatch)
    change_native(args, lambda rows: rows.pop())
    with pytest.raises(ValueError):
        native.materialize_native_executions(**args)
    assert not args['destination'].exists()


def test_symlink_source_is_rejected_even_with_matching_bytes(tmp_path, monkeypatch):
    args = source(tmp_path, monkeypatch)
    alias = tmp_path / 'linked.jsonl'
    alias.symlink_to(args['successful_exec_stream'])
    with pytest.raises(ValueError, match='linked'):
        native.materialize_native_executions(**{**args, 'successful_exec_stream': alias})
    assert not args['destination'].exists()


@pytest.mark.parametrize('field', ['run_id', 'source_host'])
def test_foreign_native_source_never_publishes(tmp_path, monkeypatch, field):
    args = source(tmp_path, monkeypatch)
    change_native(args, lambda rows: rows.__setitem__(0, replace(rows[0], **{field: 'foreign'})))
    with pytest.raises(ValueError, match='contexts'):
        native.materialize_native_executions(**args)
    assert not args['destination'].exists()


def test_process_loss_keeps_derived_destination_unpublished(tmp_path, monkeypatch):
    args = source(tmp_path, monkeypatch, loss=1)
    with pytest.raises(ValueError, match='clean'):
        native.materialize_native_executions(**args)
    assert not args['destination'].exists()


def test_wrong_pin_and_changed_source_are_rejected(tmp_path, monkeypatch):
    args = source(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match='digest'):
        native.materialize_native_executions(**{**args, 'successful_exec_sha256': 'f' * 64})
    assert not args['destination'].exists()
    report = native.materialize_native_executions(**args)
    change_native(args, lambda rows: rows.__setitem__(1, replace(rows[1], inode=rows[1].inode + 1)))
    with pytest.raises(ValueError, match='digest'):
        replay(args, report['manifest_sha256'])


@pytest.mark.parametrize('field,value', [('executable_sha256', 'a' * 64), ('uncertain', False),
    ('container_launch_outcome', 'succeeded')])
def test_resealed_invented_identity_or_certainty_is_rejected(tmp_path, monkeypatch, field, value):
    args = source(tmp_path, monkeypatch)
    native.materialize_native_executions(**args)
    path = args['destination'] / 'executions.jsonl'
    rows = [json.loads(line) for line in path.read_bytes().splitlines()]
    rows[0][field] = value
    path.chmod(0o600); path.write_bytes(b''.join(_canonical(row) for row in rows)); path.chmod(0o400)
    marker = args['destination'] / 'SHA256SUMS'
    marker.chmod(0o600); marker.write_bytes(_manifest(args['destination'], args['store'].trusted_uid)); marker.chmod(0o400)
    with pytest.raises(ValueError, match='replay'):
        replay(args, hashlib.sha256(marker.read_bytes()).hexdigest())


def test_cli_materializes_and_replays_without_permission_arguments(tmp_path, monkeypatch, capsys):
    from src.ambit import controller_capture_cli as cli
    args = source(tmp_path, monkeypatch)
    monkeypatch.setattr(cli, '_configuration', lambda arguments: args['store'])
    checked = []

    def runtime_pin(path, digest):
        assert path == tmp_path / 'runtime.pyz'
        assert digest == args['runtime_sha256']
        checked.append(digest)

    # Adapt the installed-archive boundary only; source verification is real.
    monkeypatch.setattr(cli, 'require_pinned_runtime', runtime_pin)
    common = ['--registry-root', str(tmp_path / 'registry'), '--capture-root', str(args['store'].root),
        '--runtime', str(tmp_path / 'runtime.pyz'), '--runtime-sha256', args['runtime_sha256'],
        '--python-sha256', 'a' * 64, '--capture-runtime-sha256', args['store'].runtime_sha256]
    assert cli.main(['audit-native-execs', *common, '--process-capture', str(args['process_capture']),
        '--process-manifest-sha256', args['process_manifest_sha256'],
        '--successful-exec-stream', str(args['successful_exec_stream']),
        '--successful-exec-sha256', args['successful_exec_sha256'], '--destination', str(args['destination'])]) == 0
    report = json.loads(capsys.readouterr().out)
    assert cli.main(['verify-native-execs', *common, '--directory', str(args['destination']),
        '--manifest-sha256', report['manifest_sha256']]) == 0
    assert json.loads(capsys.readouterr().out) == report
    assert len(checked) == 2
