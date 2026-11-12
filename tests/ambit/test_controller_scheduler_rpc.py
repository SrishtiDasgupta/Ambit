"""Production RPC replay uses native lineage, not command receipts or names."""
from __future__ import annotations

import hashlib
import json

import pytest

from src.ambit.controller_capture import _canonical
from src.ambit.controller_process_capture import _manifest
from src.ambit.controller_scheduler_rpc import materialize_scheduler_rpc, verify_scheduler_rpc
from tests.ambit.test_controller_process_projection import source
from tests.ambit.test_controller_capture import subject
from tests.ambit.test_scheduler_boundary_pair_diagnostic import split_capture
from tests.ambit.test_scheduler_boundary_semantics import upgrade


def inputs(tmp_path, monkeypatch, change=None):
    store, plan, process, receipt = source(tmp_path, monkeypatch)
    client, service = (upgrade(rows) for rows in split_capture())
    for rows in (client, service):
        rows[0]['schema'] = 'ambit.scheduler-message-boundary-diagnostic/v0.6'
        rows[0]['capture_started_boot_ns'] = 100
        rows[-1]['capture_finished_boot_ns'] = 200
        for row in rows[1:-1]:
            row.update(boot_ns=160, cgroup_id=42)
    client[0].update(host=subject().source_host, boot_id=subject().boot_id, client_uid=39200065)
    for row in client[1:-1]:
        row.update(pid=1234, tid=1234)
    if change == 'foreign-boot':
        client[0]['boot_id'] = 'foreign-boot'
    elif change == 'foreign-cgroup':
        for row in client[1:-1]:
            row['cgroup_id'] = 43
    elif change == 'unknown-thread':
        for row in client[1:-1]:
            row['tid'] = 4321
    elif change == 'before-exec':
        for row in client[1:-1]:
            row['boot_ns'] = 1
    elif change == 'loss':
        client[-1]['lost'] = 1
    elif change == 'short-capture':
        client[-1]['capture_finished_boot_ns'] = 170
    elif change == 'missing-boot-time':
        del client[1]['boot_ns']
    elif change == 'wrong-scope-user':
        client[0]['client_uid'] = 1
    elif change == 'unknown-outcome':
        for row in service:
            if row.get('response_type') == 8001:
                row.update(response_type=2050, code_valid=0, return_code=0)
                if row['kind'] == 'frame':
                    row.update(wire_code_valid=0, wire_code=0)
    elif change == 'ambiguous':
        next(row for row in client if row.get('direction') == 'send')['message_sha256'] = 'f' * 64
    elif change == 'typed-query-reply':
        for rows in (client, service):
            rows[0].update(schema='ambit.scheduler-message-boundary-diagnostic/v0.7',
                           frame_part_bytes=16384, frame_max_bytes=49152)
            for row in rows[1:-1]:
                if row['kind'] == 'frame':
                    row['wire_data_response_valid'] = 0
        for row in service:
            if row.get('response_type') == 8001:
                row.update(response_type=2004, code_valid=0, return_code=0)
                if row['kind'] == 'frame':
                    row.update(wire_code_valid=0, wire_code=0, wire_data_response_valid=1)
    options = dict(store=store, process_capture=process,
                   process_manifest_sha256=receipt['manifest_sha256'], runtime_sha256='e' * 64)
    for name, rows in (('client', client), ('service', service)):
        path = tmp_path / (name + '.jsonl')
        payload = b''.join(_canonical(row) for row in rows)
        store._write(path, payload)
        options[name + '_capture'] = path
        options[name + '_sha256'] = hashlib.sha256(payload).hexdigest()
    return options, plan


def test_native_request_is_attributed_and_independently_replayed(tmp_path, monkeypatch):
    options, plan = inputs(tmp_path, monkeypatch)
    root = tmp_path / 'rpc'
    report = materialize_scheduler_rpc(**options, destination=root)
    row, = [json.loads(line) for line in (root / 'operations.jsonl').read_bytes().splitlines()]
    assert row['contract_task_id'] == plan.task_id
    assert row['process_vertex_id'] == subject().process_identity
    assert row['workflow_attribution'] == 'confirmed'
    assert row['operation'] == 'scheduler.query'
    assert row['outcome'] == 'service-reported-success'
    assert row['permission_decision'] == 'unknown'
    assert report['operation_inventory_complete'] is False
    assert report['platform_qualified'] is False
    assert verify_scheduler_rpc(store=options['store'], directory=root,
        expected_manifest_sha256=report['manifest_sha256'], runtime_sha256='e' * 64) == report


def test_typed_reply_reaches_production_coverage_without_becoming_permission(tmp_path, monkeypatch):
    from src.ambit.scheduler_evidence_coverage import assess_scheduler_evidence
    options, plan = inputs(tmp_path, monkeypatch, 'typed-query-reply')
    root = tmp_path / 'rpc'
    report = materialize_scheduler_rpc(**options, destination=root)
    assert verify_scheduler_rpc(store=options['store'], directory=root,
        expected_manifest_sha256=report['manifest_sha256'], runtime_sha256='e' * 64) == report
    rows = [json.loads(line) for line in (root / 'operations.jsonl').read_bytes().splitlines()]
    row, = rows
    assert row['contract_task_id'] == plan.task_id
    assert row['workflow_attribution'] == 'confirmed'
    assert row['outcome'] == 'query-response-returned'
    assert row['permission_decision'] == row['job_terminal_state'] == 'unknown'
    assessment = assess_scheduler_evidence(native_rpc={**report, 'operations': rows})
    assert assessment['native_rpc_adapter']['operations'] == rows
    assert assessment['operation_inventory_complete'] is False


@pytest.mark.parametrize('change', ['foreign-cgroup', 'unknown-thread', 'before-exec'])
def test_unresolved_actor_is_retained_not_discarded(tmp_path, monkeypatch, change):
    options, _ = inputs(tmp_path, monkeypatch, change)
    report = materialize_scheduler_rpc(**options, destination=tmp_path / 'rpc')
    assert report['observation_count'] >= 1
    assert report['confirmed_observation_count'] == 0
    assert report['unresolved_observation_count'] == report['observation_count']


def test_unpaired_send_retains_actor_but_not_scheduler_semantics(tmp_path, monkeypatch):
    options, _ = inputs(tmp_path, monkeypatch, 'ambiguous')
    report = materialize_scheduler_rpc(**options, destination=tmp_path / 'rpc')
    assert report['observation_count'] == 2
    assert report['confirmed_observation_count'] == report['unresolved_observation_count'] == 1
    rows = [json.loads(line) for line in (tmp_path / 'rpc/operations.jsonl').read_bytes().splitlines()]
    local = next(row for row in rows if row['workflow_attribution'] == 'confirmed')
    assert local['operation'] == local['outcome'] == 'unknown'


def test_replayed_rpc_enters_coverage_without_gateway_or_double_counting(tmp_path, monkeypatch):
    from src.ambit.scheduler_evidence_coverage import assess_scheduler_evidence
    options, _ = inputs(tmp_path, monkeypatch)
    root = tmp_path / 'rpc'
    report = materialize_scheduler_rpc(**options, destination=root)
    report['operations'] = [json.loads(line) for line in (root / 'operations.jsonl').read_bytes().splitlines()]
    assessment = assess_scheduler_evidence(native_rpc=report)
    assert assessment['applicability'] == 'observed-applicable'
    assert assessment['gateway_adapter'] is None
    assert assessment['selected_operation_count'] == 0
    assert assessment['native_rpc_adapter']['confirmed_observation_count'] == 1
    assert assessment['operation_inventory_complete'] is False
    assert assessment['cross_adapter_union_established'] is False


def test_admin_cli_materializes_and_replays_rpc_sources(tmp_path, monkeypatch, capsys):
    from src.ambit import controller_capture_cli as cli
    options, _ = inputs(tmp_path, monkeypatch)
    monkeypatch.setattr(cli, '_configuration', lambda args: options['store'])
    monkeypatch.setattr(cli, 'require_pinned_runtime', lambda *args: None)
    common = ['--registry-root', str(tmp_path / 'registry'), '--capture-root', str(options['store'].root),
              '--runtime', str(tmp_path / 'runtime.pyz'), '--runtime-sha256', 'e' * 64,
              '--capture-runtime-sha256', 'd' * 64, '--python-sha256', 'f' * 64]
    arguments = []
    for field in ('process_capture', 'process_manifest_sha256', 'client_capture', 'client_sha256',
                  'service_capture', 'service_sha256'):
        arguments.extend(['--' + field.replace('_', '-'), str(options[field])])
    root = tmp_path / 'rpc'
    assert cli.main(['attribute-scheduler-rpc', *common, *arguments, '--destination', str(root)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert cli.main(['verify-scheduler-rpc', *common, '--directory', str(root),
                     '--manifest-sha256', report['manifest_sha256']]) == 0
    assert json.loads(capsys.readouterr().out) == report


@pytest.mark.parametrize('change', ['foreign-boot', 'loss', 'short-capture', 'missing-boot-time', 'wrong-scope-user'])
def test_invalid_source_cannot_publish(tmp_path, monkeypatch, change):
    options, _ = inputs(tmp_path, monkeypatch, change)
    with pytest.raises(ValueError):
        materialize_scheduler_rpc(**options, destination=tmp_path / 'rpc')
    assert not (tmp_path / 'rpc').exists()


def test_unknown_outcome_cannot_turn_into_blocked(tmp_path, monkeypatch):
    options, _ = inputs(tmp_path, monkeypatch, 'unknown-outcome')
    report = materialize_scheduler_rpc(**options, destination=tmp_path / 'rpc')
    assert report['unknown_outcome_count'] == 1
    row = json.loads((tmp_path / 'rpc/operations.jsonl').read_bytes())
    assert row['outcome'] == 'unknown' and row['permission_decision'] == 'unknown'
    assert row['uncertainty_reasons']


def test_resealed_derived_change_and_changed_raw_source_are_rejected(tmp_path, monkeypatch):
    options, _ = inputs(tmp_path, monkeypatch)
    root = tmp_path / 'rpc'
    materialize_scheduler_rpc(**options, destination=root)
    output = root / 'operations.jsonl'
    row = json.loads(output.read_bytes())
    row['permission_decision'] = 'allowed'
    output.chmod(0o600)
    output.write_bytes(_canonical(row))
    output.chmod(0o400)
    marker = root / 'SHA256SUMS'
    marker.chmod(0o600)
    marker.write_bytes(_manifest(root, options['store'].trusted_uid))
    marker.chmod(0o400)
    with pytest.raises(ValueError, match='replay'):
        verify_scheduler_rpc(store=options['store'], directory=root,
            expected_manifest_sha256=hashlib.sha256(marker.read_bytes()).hexdigest(), runtime_sha256='e' * 64)
    raw = options['client_capture']
    raw.chmod(0o600)
    raw.write_bytes(raw.read_bytes() + b'\n')
    raw.chmod(0o400)
    with pytest.raises(ValueError, match='digest'):
        materialize_scheduler_rpc(**options, destination=tmp_path / 'changed')
    assert not (tmp_path / 'changed').exists()
